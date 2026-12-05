# Echo Dot 4 (`brownie`) — unlock research log

**Status: ROOTED on one unit as of 2026-12-05** — slot B, SELinux enforcing, stock slot A kept
and recoverable. The entry was the route HuskerMinion published (ported and reproduced here,
see [`docs/13`](docs/13-laser-route-brownie.md)); the device now runs a local Home Assistant
voice satellite with no Amazon daemon alive ([`docs/14`](docs/14-hassmic-on-brownie.md)).
The bootloader itself is still locked, and no *public* unlock exists upstream.

This repository is a public lab notebook for reverse-engineering the Amazon Echo Dot
4th generation. The goal is a bootloader unlock and root, so the device can run a local
voice-assistant stack instead of talking to Amazon.

We publish what we learn, including dead ends. If you are working on the same device,
open an issue — duplicates are cheap, wasted weeks are not.

---

## Device

| | |
|---|---|
| Model | Amazon Echo Dot (4th gen), **B7W64E** / AEOBN |
| Codename | `brownie` |
| SoC | MediaTek **MT8512** (NAND variant), per OTA filename `..._mt8512_nand-...` |
| Firmware analysed | FireOS 6.5.7.5, build **8349**, OTA `13323246980` |
| USB identity | `0E8D:2000` preloader (brief window at power-on) and `1949:02B0` fastboot |
| OTA size / sha256 | 128,681,684 B / `8e928cc7f1897642e2031078fd2ddb02d32b4799f6eb88a58d539360dacd59f5` |

Companion device used for comparison: Echo Dot 5 (`cannoli`, MT8519), same build 8349.

## What we have established

1. **The firmware is fully obtainable.** OTA packages are public records; we extracted
   `payload.bin` and mapped every partition (see `docs/01-device.md`).
2. **The Dot 5's unlock bug exists in the Dot 4 code, but its trigger does not.**
   `CVE-2026-46728` needs a partial `hashed-nodes` list inside the FIT image. The same
   strings and Amazon verification functions (`amzn_verify_unlock`,
   `amzn_verify_onetime_unlock_code`, `fit_config_check_sig`) exist in `brownie`'s
   `uboot.img`, but its configuration uses `hashed-nodes = "/"`: the whole tree is
   hashed, so moving a payload under `archive/` changes what is signed. Measured against
   the actual image, not inferred (`docs/05-cve-2026-46728.md`).
3. **Hardware access works, by USB not UART.** No console was found: the six-pad cluster
   under the rubber base is a manufacturing test/programming face carrying USB, 12 V and
   GND. An ESP32-S3 acting as USB host on those pads enumerates the device and drives a real
   fastboot session (`docs/03-hardware-access.md`).
4. **But the bootloader is locked down.** `fastboot 0.4` answers, `max-download-size`
   is `0x01e00000` (30 MB), yet the command set is restricted: no `flash:` to real
   partitions, no `unlock` without an Amazon-signed token (`docs/04-fastboot.md`).
5. **The preloader download mode exists and is signature-gated.** Across 255 enumerations
   the device exposes only `0E8D:2000` (preloader) and `1949:02B0` (fastboot) — never
   `0E8D:0003` bootrom. The preloader speaks the full MediaTek download protocol and accepts
   an upload, then returns `0x0000` for the genuine OTA payload and `0xFFF3` for a modified
   one, even with the FIT hash recomputed. Signature, not hash
   (`docs/09-preloader-transport.md`).
6. **One flash handler does accept input.** `flash:otucert` takes a base64 payload that
   decodes to exactly 592 bytes and answers `OKAYsuccess` — 592 bytes of random noise
   included. It validates length, not content, and stages the blob in RAM. The signature
   check happens later, in a separate cross-check: the certificate must carry a public key
   signed by a fixed RSA-2048 key embedded in `uboot.img`, so a self-signed certificate does
   not pass (`docs/10-otucert-accepted.md`).

## It runs (2026-12-05)

On one `brownie`: bootloader lock bypassed through the preloader window, `system_b` replaced,
root USB adb, SELinux enforcing, slot A untouched. On top of that,
[`hassmic`](https://github.com/Gamer92000/echo-dot-assist) runs as a permanent Home Assistant
satellite — wake word, microphone, speaker, the light ring exposed as an RGB `light` entity —
with the Amazon client never started at all and an egress lock that only lets the device reach
private addresses.

Everything brownie-specific that a plain `install-system.sh` does not cover — a 64 KiB buffer
against a 119 kB brightness table, where `ring.c` really looks for the stock layer config, a
SIGSEGV hidden behind a `dontaudit`, and 4–6 s of every boot spent starting Amazon's client
only to stop it — is in [`docs/14-hassmic-on-brownie.md`](docs/14-hassmic-on-brownie.md).

## The wall

Every path ends at the same place: **code must execute before signature verification, and
the only pre-signature execution stage on this device is an RSA check that rejects
modifications.** Bootrom is not exposed on retail units, so the usual MediaTek escape hatch
does not exist here. The remaining doors are listed in `docs/06-roadmap.md`:

- the vendor unlock path in U-Boot — answered: anchored, and closed
  (`docs/11-unlock-chain.md`)
- the key material inside `brhgptlk_*` (BL2/LK),
- physical NAND access on a sacrificial unit.

## Prior art, threads and credits

**Full survey: [`docs/08-prior-art.md`](docs/08-prior-art.md)** — what has been tried on
`biscuit`, `donut`, `crumpet`, `cannoli` and why it does or does not transfer to `brownie`.
Short version: the dividing line is storage type plus whether the OTA ships a preloader.
The closest neighbour (`crumpet`, raw NAND, MT8167/MT8516) is still unrooted after months
of public work, and it has an advantage we do not: on some units the bootrom answers.

The route we used, the tools it needed, and most of what made this take one night instead
of another month came from other people:

- **HuskerMinion** — published the route that actually got in, in
  [`bboe/firebreak#211`](https://github.com/bboe/firebreak/issues/211) and
  [`Gamer92000/echo-dot-assist#305`](https://github.com/Gamer92000/echo-dot-assist/discussions/305),
  with the `brownie-laser-port` bundle. Everything in `docs/13` is a verification of their work
  on our own unit and our own copy of the OTA.
- **`bboe/firebreak`** — the tool and the issue tracker where the Dot 4 thread lives. The
  preloader transport work in `docs/09` stands on it; we run
  [@Gamer92000's fork](https://github.com/Gamer92000/firebreak) with `laser-os-builder`.
- **`Gamer92000`** — [`echo-dot-assist`](https://github.com/Gamer92000/echo-dot-assist): the
  hassmic daemon, the install classes, the OTA push design, and the porting notes for `laser`
  and `cannoli` that made a `brownie` port a matter of reading rather than inventing. Also
  issue #91 and `devices/MODELS.md`, which correctly said `brownie` was unrooted when we started.
- **`R0rt1z2`** — `amonet`, `kamakiri`, `saiyaku`: the MediaTek exploit lineage behind every
  Echo unlock so far, none of which transfers here, all of which taught us where to look.
- **`bkerler/mtkclient`** — the download-agent protocol documentation and the DA we used to
  talk to `0E8D:2000` before we had any of our own.
- **XDA thread 4808559** — the Echo Gen 4 pinout research that put us on the right pads,
  even though it covers the full-size Echo and not the Dot.

If you are working a `brownie` and something here is wrong, that is the most useful thing you
can tell us.

## How to help

The highest-value contributions right now:

1. **A UART/boot log from a Dot 4 that still boots.** We have not obtained a single byte
   before U-Boot on our unit, and the six-pad cluster turned out to be a USB/power test face
   rather than a console. If you have found a working console pad, that is the highest-value
   contribution available.
2. **Photos of a `brownie` mainboard**, both sides, macro, and in particular the NAND package
   marking, so we can identify the chip and plan a physical read.
3. **Disassembly help on `amzn_verify_code_internal`** in `uboot.img` — specifically whether
   the unlock certificate is anchored to an Amazon root or supplied by the caller. Offline,
   no hardware needed. See `docs/06-roadmap.md`, Track B2.
4. Independent verification of our firmware diff. Reproduce it and tell us where we are wrong.

Open an issue with logs, or a PR against `docs/`.

## Repository layout

```
docs/       findings, one topic per file (08 = prior art, 09 = preloader transport)
tools/      host-side scripts + ESP32 bridge; see tools/README.md
capturas/   raw capture logs referenced by the docs
```

## Tooling

The transport is reproducible in an afternoon: an ESP32-S3 as USB host on the Dot's pads,
two TCP ports, and [`tools/`](tools/README.md) for the framing, the MediaTek handshake, the
`0xD7`/`0xD5` download sequence and a minimal fastboot client. No firmware images or
third-party binaries are vendored; the FIT is extracted from the public OTA and the DA
comes from `mtkclient`.

## What is *not* in this repository

Amazon firmware images, extracted partitions, device-unique keys, MAC addresses and serial
numbers. See `docs/07-publishing-policy.md`. Everything here is our own analysis, hashes,
logs and code.

## License

Code: MIT (`LICENSE`). Documentation: CC BY-SA 4.0 (`LICENSE-docs`).

## Disclaimer

Research on hardware we own, for interoperability and repair. Flashing modified firmware can
brick the device and may violate Amazon's terms of service. Nothing here is endorsed by or
affiliated with Amazon. Proceed at your own risk.
