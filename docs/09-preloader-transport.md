# 09 — Preloader transport: what the MT8512 actually exposes over USB

Measured 2026-11-26 with an ESP32-S3 acting as USB host on the Dot's USB pads. Everything
below is from captured logs, not inference. No firmware image, key or unit-unique
identifier is reproduced here.

This document corrects an earlier claim in `docs/03` and `docs/05` that no `0E8D:*`
enumeration had been obtained. It had. This is what it looks like.

## Enumeration matrix

Two device identities were observed over the whole log set, across **255 device
enumerations** (79 of them in a dedicated button-combination sweep: cold boot, Action only,
Action + Power, volume keys, USB attached before and after power):

| VID:PID | Product string | bcdUSB | Speed | Meaning |
|---|---|---|---|---|
| `0E8D:2000` | `MT65xx Preloader` | `0210` | full | MediaTek **preloader** download mode |
| `1949:02B0` | `USB download gadget` | `0200` | full | Amazon/LK **fastboot** gadget |

`0E8D:0003` — MediaTek **bootrom** — was never seen, not once. That is the single most
important negative result in this repository: **there is no bootrom stage to attack on this
device.** The boot chain goes straight from the mask ROM into the Amazon preloader.

The preloader window is short — it closes by itself within a few seconds — so a host must be
already waiting when power is applied. Reconnecting after the fact always misses it.

## Preloader USB interface

- Interface 0: CDC comm, class `0x02/0x02/0x01`, 64-byte endpoints.
- Interface 1: CDC data, class `0x0A/0x00/0x00`, bulk IN `0x81` / OUT `0x01`.
- The data interface **declares `wMaxPacketSize = 512` on a full-speed bus**, which is not
  conformant. A strict host rejects the claim. The descriptor has to be clamped to 64 in the
  host's cached copy before claiming, or the whole thing fails with `ESP_ERR_NOT_SUPPORTED`.
  This is a host-side defect, not a device fault, and it is the reason naive attempts report
  "cannot claim interface" and give up.

## The device speaks the full MediaTek download protocol

After claiming the data interface and setting line coding, the standard handshake works:

```
host -> A0 0A 50 05        device -> 5F F5 AF FA   (bitwise complement)
```

From there the download commands are accepted:

- `D7` (SEND_DA) with address, length and signature-length fields, each echoed back.
- Status `0x0000` on acceptance.
- Data transferred with the chip returning a running checksum.
- Final status `0x00F7` on a good transfer.

A full 970,752-byte FIT payload moved at roughly 180–240 KB/s over a 12 Mbps link:
**948 responses, 0 errors, no STALL, checksum reproduced byte for byte by the device.**

So transport is not the problem. Anyone claiming "the preloader does not answer" is hitting
one of the three host-side issues above, not a device refusal.

## The wall: signature verification, not transport

Three uploads of the same size, same path, same transport:

| Image | Load status | Verdict |
|---|---|---|
| `uboot` FIT exactly as shipped in the OTA | `0x0000` | **accepted** |
| Same image, one region corrupted | `0xFFF3` | rejected |
| Same image corrupted **and** the FIT hash recomputed | `0xFFF3` | rejected |

The third row is the decisive one. Recomputing the hash does not help, because the preloader
is not checking a hash — it is checking an **RSA signature** over the image. A modified image
cannot be made acceptable by fixing the checksum, and the transport was proven perfect in the
same run, so this is not a data-integrity artefact.

## FIT parser surface: measured 2026-12-04

The preloader parses the FIT header before it verifies anything, and the header fields are
**not** covered by the signed hash. A battery of malformed variants was uploaded to see
which fields are validated. Same transport, same 970,752-byte size, `0x200000`:

| Variant | Changed | Load status | Reading |
|---|---|---|---|
| genuine | — | `0x0000` | accepted |
| corrupt body | 1 region | `0xFFF3` | signature fails |
| body + hash recomputed | hash field | `0xFFF3` | hash is not the check |
| `signature` node renamed | node name | `0xFFF3` | node presence is not the check |
| `off_dt_strings` → `0x00F00000` | header | `0xFFFF` | header rejected before verify |
| `size_dt_strings` → `0x7FFFFFFF` | header | `0x0000` | **not validated, not used** |

The last two rows are the asymmetric result. `off_dt_strings` is used to locate property
names, so a lying value is caught and the header is rejected outright with a status code
never seen on a well-formed image (`0xFFFF`). `size_dt_strings` is neither validated nor
consumed by the verification path, so the image is accepted — because the signed content is
byte-identical, not because anything was bypassed.

Every variant that touched content inside `hashed-nodes="/"` returned `0xFFF3`, which is the
same rejection the corrupt body gets. That is the control, and it confirms the rule: **the
check is a signature over the image content, and the header cannot be used to escape it.**

This closes the FIT line. There is no field to lie in that turns an unsigned payload into an
accepted one.

After a `D5` (JUMP_DA) with the genuine image, the device leaves preloader mode and
re-enumerates as `1949:02B0 USB download gadget` — i.e. the download path really does hand
control to the loaded payload. It works exactly as designed; it is simply designed to refuse
anything Amazon did not sign.

## What this closes and what it leaves open

**Closed:**

- Bootrom exploitation (`kamakiri`, `amonet`, the whole MTK bootrom family). There is no
  `0E8D:0003` on this hardware. This is not "not yet found" — it is 255 enumerations with
  zero hits.
- Hash-level FIT tampering. Signature, not hash.
- FIT header tampering. Fields outside the signature are either rejected (`off_dt_strings`
  → `0xFFFF`) or irrelevant to acceptance (`size_dt_strings` → `0x0000` on an otherwise
  genuine image). Measured, see the table above.
- The idea that the Dot 4 lacks a preloader download mode. It has one, and it is reachable.

**Left open, in cost order:**

1. **The vendor unlock path in U-Boot.** `getvar:unlock_code` answers while locked, and the
   rodata carries `flash:unlock`, `flash:otucert`, `flash:otucode` with
   `amzn_verify_onetime_unlock_code` / `amzn_verify_code_internal` behind them. The open
   question is whether the certificate is anchored to an Amazon root or supplied by the
   caller. **It is anchored**: a fixed RSA-2048 public key at `0x44ea7450` authenticates the
   certificate's own key, so a self-signed certificate does not pass. See
   `docs/10-otucert-accepted.md`. This was offline work on an image we already have.
2. **`oem` surface.** Closed in testing: every subcommand returns `restricted command` on a
   locked unit, including read-only ones.
3. **Physical NAND access.** Requires identifying the package and reading it with a
   programmer on a sacrificial unit.

## Reproducing

The host-side tooling used for this was an ESP32-S3 USB-host bridge publishing one JSON line
per USB event, plus a small client for the download protocol. It is not in this repository
yet; if you want it, open an issue and it will be published in a redacted form.
