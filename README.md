# Echo Dot 4 (`brownie`) — unlock research log

**Status: BLOCKED — no public unlock exists as of 2026-12-04.**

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
| OTA size / sha256 | 128,681,684 B / `8e928cc7f1897642e2031078fd2ddb02d32b4799f6eb88a58d539360dacd59f5` |

Companion device used for comparison: Echo Dot 5 (`cannoli`, MT8519), same build 8349.

## What we have established

1. **The firmware is fully obtainable.** OTA packages are public records; we extracted
   `payload.bin` and mapped every partition (see `docs/01-device.md`).
2. **The Dot 5's unlock bug is present in the Dot 4's U-Boot.** `CVE-2026-46728` relies on
   an unsigned `hashed-nodes` list inside the FIT image. The same strings and the same
   Amazon verification functions (`amzn_verify_unlock`, `amzn_verify_onetime_unlock_code`,
   `fit_config_check_sig`) exist in `brownie`'s `uboot.img` (`docs/02-firmware-diff.md`,
   `docs/05-cve-2026-46728.md`).
3. **Hardware access works.** UART pads located; an ESP32-S3 USB↔TCP bridge gives us a
   real fastboot session with the device (`docs/03-hardware-access.md`).
4. **But the bootloader is locked down.** `fastboot 0.4` answers, `max-download-size`
   is `0x01e00000` (30 MB), yet the command set is restricted: no `flash:`, no `unlock`
   without an Amazon-signed token (`docs/04-fastboot.md`).
5. **The Dot 5 entry point is absent here.** 4th-gen Echos do not ship a preloader in the
   OTA, so the "upload and jump" route used on `cannoli` has no equivalent artefact to
   attack (`docs/05-cve-2026-46728.md`).

## The wall

Every path ends at the same place: **code must execute before signature verification, and
we have no primitive that gets us there.** The three candidate doors are listed in
`docs/06-roadmap.md`:

- preloader / bootrom behaviour of the MT8512 over USB,
- the per-device key material inside `brhgptlk_*` (BL2/LK),
- off-chip eMMC access (BGA rework).

## Prior art and open threads

**Full survey: [`docs/08-prior-art.md`](docs/08-prior-art.md)** — what has been tried on
`biscuit`, `donut`, `crumpet`, `cannoli` and why it does or does not transfer to `brownie`.
Short version: the dividing line is storage type plus whether the OTA ships a preloader.
The closest neighbour (`crumpet`, raw NAND, MT8167/MT8516) is still unrooted after months
of public work, and it has an advantage we do not: on some units the bootrom answers.

- `bboe/firebreak` — issue **#211** (Echo Dot 4 / `brownie`): *"there is no current unlock available."*
- `Gamer92000/echo-dot-assist` — issue **#91** and `devices/MODELS.md`: `brownie` = *"no known exploit yet"*.
- `R0rt1z2` MediaTek exploits (`amonet`, `kamakiri`, `saiyaku`) — the basis of existing Echo unlocks, none ported to `brownie`.

## How to help

The highest-value contributions right now:

1. **A UART/boot log from a Dot 4 that still boots**, captured from the pads described in
   `docs/03-hardware-access.md`. We need to see what the preloader prints before U-Boot.
2. **Photos of a `brownie` mainboard**, both sides, macro, so we can identify the eMMC and
   the test pads.
3. **Any Dot 4 that reaches a MediaTek bootrom mode** (`0E8D:0003` / `0E8D:2000` in `lsusb`)
   — that would flip the whole project.
4. Independent verification of our firmware diff. Reproduce it and tell us where we are wrong.

Open an issue with logs, or a PR against `docs/`.

## Repository layout

```
docs/       findings, one topic per file (08 = prior art on neighbouring models)
tools/      scripts we actually used (UART logger, ESP32 bridge)
capturas/   raw capture logs referenced by the docs
```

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
