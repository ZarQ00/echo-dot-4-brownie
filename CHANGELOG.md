# Changelog

All dates UTC. Newest first. This file is the short version; details live in `docs/`.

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
