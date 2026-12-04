# 03 — Hardware access: UART pads and the ESP32 USB↔TCP bridge

## Opening the unit

The Dot 4 comes apart from the bottom: rubber base off, screws under it, then the shell
clips. The **UART header is under the rubber pad**, not in a cut-out on the side. Any
teardown that puts it elsewhere is for a different generation.

Plan the work with the device unplugged, and only probe with it unplugged or on a current-
limited supply. A slip on a powered board is how these end up as parts.

## Finding the pads

We used a three-step protocol instead of guessing:

1. **Continuity to chassis** → that pad is GND.
2. **DC voltage on each pad**, device powered, black probe on GND. Look for a rail
   (~1.8 V or ~3.3 V) and lines that sit at rail idle.
3. **Resistance signature.** A USB D+ pull-up to the 3.3 V rail in the ~1.5 kΩ range
   identifies a USB data line.

Observed on our unit:

- One pad reads a steady low with no activity: **line held low**, likely a strap or an
  unpopulated function rather than an active UART line.
- Pull-up/pull-down tests on the same pad show a weak driver or noise, not a clean idle-high
  UART. Raw captures are in `capturas/`.

This matters: the obvious 4-pin header is not simply `VCC/TX/RX/GND`. Do not assume.

## The bridge

Rather than tether the Dot to a laptop with a USB-serial adapter, we built a tiny
**USB↔TCP bridge on an ESP32-S3** so the device can be probed remotely and stays isolated
from the host electrically.

- UART: **115200 8N1**, ESP32 **GPIO16 = RX**, **GPIO17 = TX**
- Data plane: **TCP :23** ↔ UART
- Control plane: **TCP :24** (CTLPORT)
- Firmware env is `sysrq`; after an OTA update the bridge comes back on :23 and :24 by itself.

Source and `platformio.ini` live in `tools/esp32-dot-bridge/`. The logger we used to record
sessions is `tools/dot_uart_log.py`; captures land in `capturas/`.

```
host ──TCP:23──▶ ESP32-S3 ──UART 115200──▶ Dot 4 pads
                    │
                    └──TCP:24──▶ control
```

## What this bought us

With the bridge in place the Dot enumerated as a real USB device on the host side and we got
a working fastboot session (see `docs/04-fastboot.md`). That is the useful part of this
document: **you do not need to keep the unit open on a bench with a soldered adapter** once
the pads are identified.

## What the USB path actually gives us

Corrected 2026-12-04: the pads **do** carry the SoC's USB, and the Dot does enumerate.
Across 255 recorded enumerations only two identities appear — `0E8D:2000`
(`MT65xx Preloader`) and `1949:02B0` (`USB download gadget`, fastboot). `0E8D:0003`
(bootrom) never appears. Full measurements and consequences: **`docs/09-preloader-transport.md`**.

What is still missing is the *other* half:

- Any UART output before U-Boot. Either the console is disabled in the preloader, or there
  are no UART pads on this board at all: the six-contact cluster under the rubber pad is a
  manufacturing test/programming face carrying USB, 12 V and GND, not a console.
  `console=ttyS0,921600` is compiled into the DTB for the MT8518 config, so if a console
  exists on an MT8512 unit it is at a different base address and would need a pad we have
  not located.

A boot log from a known-good unit is still the single most useful thing a contributor could
send us.
