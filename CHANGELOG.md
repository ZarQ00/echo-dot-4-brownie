# Changelog

All dates UTC. Newest first. This file is the short version; details live in `docs/`.

## 2026-12-05 — Rooted unit now runs a local voice satellite

- The unit is rooted (the laser route from `docs/13`), slot B, SELinux enforcing, slot A
  intact. On top of it, `hassmic` runs as a permanent Home Assistant satellite: wake word,
  mic, speaker, and the light ring as an RGB `light` entity. `docs/14`.
- Four brownie-specific findings: the daemon SIGSEGVs in `u:r:hassmic:s0` behind a
  `dontaudit` (runs as `su` instead); `ringlive.c`'s 64 KiB buffer never parses the 119396 B
  HAL brightness table (reduced flat table, 15299 B); `ring.c` looks for the stock layer
  config root-relative in `/system/etc`, not in `led-resources/`; and the 657 animations
  cannot be installed on a full squashfs, so they are baked into `system_b`.
- Boot: the Amazon client was being started at every boot only to be stopped again. The
  stock init triggers now require `property:hassmic.alexa=1`, which is `0` at boot. Daemon up
  4.1 s earlier, self test 6.1 s earlier, and the `micAsr ... status 110` reopen is gone.
- Updates without the cable: `/system/hassmic/update.pub` baked in, so the project's signed
  OTA push on TCP 28929 works. The private key stays off the device.
- README credits every thread and project this stands on.

## 2026-12-04 — Tooling published; CVE-2026-46728 marked inert on `brownie`

- `tools/` now carries the host side of the setup: tunnel client and MediaTek handshake
  (`mtk.py`), enumeration capture (`listen.py`), read-only security probe (`brom_info.py`),
  FIT upload (`brom_fit_upload.py`), DA upload/jump (`brom_jump_da.py`), fastboot client
  (`fb.py`) and FIT dump (`fdt_dump.py`). No firmware images or third-party binaries.
- Bridge host and image paths are configurable through `DOT_BRIDGE`, `DOT_UBOOT_IMG`,
  `DOT_DA_PAYLOAD` and `DOT_CAPTURE`; no private addresses in the code.
- Measured correction: `uboot.img` declares `hashed-nodes = "/"` and hashes the string
  block, so the Dot 5 `archive/` transform has no unhashed node to abuse. The vulnerable
  code is present; the trigger is not. `docs/02` and `docs/05` updated.
- Documented `0xFFF7` as this preloader's own refusal code (not an MTK status), and closed
  the "D5 failed because of leftover bytes" hypothesis: the 612-byte DA is refused at load
  time, the genuine FIT is accepted and jumps.

## 2026-12-04 — Repository published

- Public research log created. No new technical findings; consolidating what exists.
- Confirmed upstream status: `bboe/firebreak` issue #211 open, no unlock;
  `echo-dot-assist` lists `brownie` as "no known exploit yet".

## 2026-11-27 — Community check

- Reviewed `firebreak` device table: Echo Dot 2 / Echo / Echo Dot 3 only. `brownie` absent.
- Confirmed the 4th-gen gap is the missing preloader in the OTA, not a missing patch.

## 2026-11-26 — Hardware access and fastboot

- Unit opened. UART header located **under the rubber base**.
- ESP32-S3 USB↔TCP bridge built (UART 115200, GPIO16 RX / GPIO17 TX, TCP 23 data, 24 control).
- Real fastboot session achieved: `fastboot 0.4`, `max-download-size 0x01e00000`.
- Command set restricted: no `flash:`, no unlock without an Amazon-signed token.
- No MediaTek bootrom/preloader enumeration observed.
- Captures archived in `capturas/`.

## 2026-11-22 — Firmware analysis

- Downloaded `brownie` (build 8349) and `cannoli` (build 8349) OTAs from public records;
  verified sha256 against the published pins.
- Extracted `payload.bin`, mapped partitions.
- Established ~93% string overlap between the two U-Boots and the presence of
  **CVE-2026-46728** (`hashed-nodes` outside the signature) in `brownie`.
- Identified the blocker: no preloader in the Dot 4 OTA, so the Dot 5 entry point does not
  exist here.

## 2026-12-04 — Repository cleanup after first publish

- ESP32 bridge moved to `tools/esp32-dot-bridge/` with a PlatformIO-compatible `src/`
  layout (the flat copy would not build with `pio run`).
- Removed the duplicated bridge directory at the repository root.
- Added the public firmware record URLs to `docs/01-device.md` so the OTA packages can
  actually be fetched by someone reproducing the diff.
