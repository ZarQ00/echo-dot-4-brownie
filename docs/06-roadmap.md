# 06 — Roadmap and open questions

Status at 2026-12-05: **first stage done.** The unit is rooted through the preloader window
(the route in [`13-laser-route-brownie.md`](13-laser-route-brownie.md)) and runs a local
Home Assistant satellite ([`14-hassmic-on-brownie.md`](14-hassmic-on-brownie.md)). The
tracks below are kept as written, with their outcomes; what remains open is at the end.

## Track A — information (days, no risk)

- [ ] Collect boot UART logs from other `brownie` units. The pads are documented; the output
      is not. Everything downstream depends on knowing where the console dies.
- [x] Enumerate USB behaviour across boot states: cold boot, holding action button,
      holding both volume keys, USB attached at power-on. **Done, 2026-11-26** — 255
      enumerations, 79 of them in a dedicated combo sweep. Only `0E8D:2000` and `1949:02B0`.
      No `0E8D:0003` at any point. Results in `docs/09-preloader-transport.md`.
- [ ] Diff `brhgptlk_*` (all four copies) between `brownie` and `cannoli` to locate the BL2
      key material that `cannoli` has at `0x353E8`.
- [ ] Confirm whether the four `brhgptlk` copies differ from each other. If they are slots,
      there may be a fallback slot we can influence.

## Track B — bootrom / preloader (closed as far as it can go)

- [x] Determine whether MT8512 retail units expose MediaTek bootrom (`0E8D:0003`). **No.**
      Closed by measurement: 255 enumerations, zero hits.
- [x] If USB download is reachable, test whether it is accepted before verification. **It is
      reachable** (`0E8D:2000`, full MediaTek download protocol, 948 responses / 0 errors)
      and **it verifies an RSA signature**: genuine image `0x0000`, modified image `0xFFF3`
      even with the FIT hash recomputed. See `docs/09-preloader-transport.md`.
- [ ] Identify which key the preloader verifies against and where it lives. We have no copy
      of the preloader (it is not in the OTA and bootrom access is unavailable), so this may
      only be answerable from a physical NAND dump.

## Track B2 — vendor unlock path in U-Boot (closed: anchored)

**Outcome:** the path is reachable and useless. The certificate stages, the handler runs, and
the chain ends at a fixed RSA-2048 key inside `uboot.img`. See `docs/11-unlock-chain.md`.


- [x] Disassemble `amzn_verify_code_internal` in `uboot.img` and answer one question: is the
      unlock certificate **anchored** to an Amazon root, or **supplied by the caller**?
      **Anchored.** The certificate carries its own RSA key at `cert+0x24`, but that key is
      only trusted after a signature over `cert[0x000..0x150)` verifies against a fixed
      RSA-2048 key embedded at `0x44ea7450` (length `0x127`). A self-signed certificate does
      not pass. See `docs/10-otucert-accepted.md`.
- [x] Determine whether `flash:otucert` / `flash:otucode` are dispatched before the `flash:`
      gate. **They are.** `flash:otucert` accepts a 592-byte base64 payload and returns
      `OKAYsuccess` — the handler checks length only and copies to a RAM buffer, with no
      cryptographic validation. See `docs/10-otucert-accepted.md`.
- [x] Place a correctly sized `otucode` (256 bytes) next to the `otucert`. Both are accepted
      (`OKAYsuccess`), and `flash:unlock` is reachable — a wrong length returns `Invalid unlock
      code length`, not `restricted command`. The cross-check then fails at the anchor.
      See `docs/11-unlock-chain.md`.
- [x] Establish whether the unlock path can be satisfied. **It cannot**, not without a
      signature from the key embedded at `0x44ea7450`. Track B2 is closed for anyone without
      Amazon's private key.
- [ ] `getvar:unlock_code` answers while locked. Determine what it is derived from.

## Track C — U-Boot (weeks, low risk to the unit)

- [ ] ~~Port the FIT `archive/` transform to `brownie`'s build~~. **Blocked by the image
      itself:** `uboot.img` uses `hashed-nodes = "/"` and covers the string block, so there
      is no unhashed node to repoint at. Revisit only if a FIT with a partial list appears
      (other image types, another build, `-recovery` configs).
- [ ] Identify every config node in `brownie`'s `boot.img` and confirm the board-revision
      selection path, so a modified image lands on the right config.
- [ ] Malformed-FIT battery against the preloader: unknown `algo`, empty `value`, empty
      `hashed-nodes`, out-of-range `hashed-strings`, external `data-position`. SRAM only,
      a failed upload needs a 12 V cycle. Harness: `tools/brom_fit_upload.py`.

## Track D — hardware (last resort)

- [ ] Identify the NAND package and locate test pads.
- [ ] Read the NAND off-chip with a programmer, on a sacrificial unit.
- [ ] Note: publicly circulated advice for this model is "software older than May 2026 plus
      BGA skills". Treat that as a rumour until someone documents it.

## What we will not do

- Publish Amazon firmware images or extracted partitions.
- Publish device-unique keys, MAC addresses or serial numbers.
- Ship a "brick your Dot" script with no recovery path.

## Definition of done

A Dot 4 boots a locally built image with `adb`/root, and a recovery path back to stock is
documented and tested by someone other than the author.
