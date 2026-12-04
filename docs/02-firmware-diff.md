# 02 — Firmware diff: `brownie` (Dot 4) vs `cannoli` (Dot 5)

Method: download both OTA packages from public firmware records, extract `payload.bin`
with `payload_dumper`, then compare bootloaders and kernels statically. No device was
touched for this phase.

## Bootloader

| | `brownie` | `cannoli` |
|---|---|---|
| `uboot.img` size | 970,752 | 991,232 |
| sha256 | `f36461be…62c78` | `1cb2c2ee…0daa6` |
| Build string | `U-Boot 2019.04-g0a0a16d (Jul 25 2024)` | `U-Boot 2019.04-g71f44a240c (Apr 07 2026)` |
| Build path | `FOS6-mt8512-mt8519-nightly-build-low-level-images` | `fireos-mt8519-build-low-level-images-MULTI` |
| Format | FIT (FDT magic `0xD00DFEED`) | FIT |

Both are U-Boot 2019.04. The `brownie` build tree is named `mt8512-mt8519`, i.e. Amazon builds
both SoCs from one tree — which is why the code-level overlap is so high.

String overlap: **4,189 of ~4,500 unique strings are common (~93%)**.

## Kernel

`boot.img` is a signed FIT (`sha256,rsa2048`, key `fireos-production`) with one configuration
per board revision:

- `brownie`: `amzn,brownie-mt8512-nand-{proto,hvt,hvt-doe,dvt,dvt-no-delay,evt,evt-delay,pvt,mp}`
  plus `mt8512-emmc` / `mt8518-emmc` variants and `-recovery` configs.
- `cannoli`: `cannoli-{hvt,dvt,evt,pvt}-{aluminum,plastic}` plus `-recovery`, `conf-1`.

Multiple board revisions in the same image means the kernel config is chosen at boot from
hardware ID, not baked into a single blob.

## The important finding

The Dot 5 root path abuses the fact that U-Boot verifies the FIT signature over the nodes
listed in `hashed-nodes`, and that property itself is **not** covered by the signature.
By moving `kernel-1` into an `archive/` subnode and repointing `hashed-nodes`, the payload
changes while the signed flow still reports success. That is **CVE-2026-46728**.

The vulnerable code is present in `brownie`'s U-Boot, with identical strings:

```
hashed-nodes
Can't get hashed-nodes property
hashed-nodes property must be null-terminated
Failed to verify required signature '%s'
Unable to verify required signature
amzn_verify_code_internal / amzn_verify_unlock / amzn_verify_onetime_unlock_code
fdt checksign [<addr>] - check FIT signature
```

**Verdict:** the bug is not "similar", it is the same code. But code is not a trigger: the
transform needs a partial `hashed-nodes` list, and `brownie`'s `uboot.img` declares
`hashed-nodes = "/"` with the string block covered as well. Whole tree signed, nothing left
outside to repoint at. Present and inert unless another image type with a partial list turns
up (see `docs/05-cve-2026-46728.md`).

**But** the Dot 5 exploit reaches that code through a preloader that exposes USB serial
`0E8D:2000` and accepts `D7` (upload) / `D5` (jump) without authentication. `brownie`'s
preloader exposes the same mode and accepts the same commands — and then rejects the image:
the genuine OTA payload loads with status `0x0000`, a modified one returns `0xFFF3` even with
the FIT hash recomputed (see `docs/09-preloader-transport.md`). The difference between the
two devices is not the transport, it is that the Dot 4 verifies a signature where the Dot 5
does not.

## Unknowns

1. Does the MT8512 preloader perform signature verification before accepting a download?
   **Yes.** Measured: `0xFFF3` for a modified image with a recomputed hash, `0x0000` for the
   genuine one. See `docs/09-preloader-transport.md`. What is *not* known is which key it
   verifies against and where that key lives.
2. Where is the per-device key material in `brhgptlk_*`? On `cannoli` it sits at `0x353E8`
   in BL2; the equivalent location in `brownie` has not been located.

## Reproducing

```bash
# OTA package -> payload.bin
unzip -o ota.bin payload.bin
python3 payload_dumper.py payload.bin   # writes img/

# bootloader strings
strings -a img/uboot.img | grep -E 'amzn_verify|hashed-nodes|U-Boot'

# FIT structure
dumpimage -l img/uboot.img
```

We do not redistribute the images. Fetch them yourself and compare hashes against the table
above.
