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

## The four pads beside the SoC: measured 2026-12-04

Four small pads sit next to the MediaTek package. Measured DC against chassis, device powered
and idle:

| pad | reading | what it is |
|---|---|---|
| A | **3.3 mV** | GND (probe offset, not a real rail) |
| B | 1.70 V | 1.8 V-domain line, idle high |
| C | 1.70 V | 1.8 V-domain line, idle high |
| D | 1.70 V | 1.8 V-domain line, idle high |

So the layout is the usual four-pad debug footprint: **GND + three 1.8 V-domain pads** —
almost certainly VCC (the reference rail), TX and RX. The VCC pad exists precisely so an
adapter knows what voltage to speak.

**Three of these cannot be told apart by DC level.** VCC is a hard rail; TX and RX are
push-pull outputs sitting idle high. The discriminator is a load: 1 kΩ from each pad to GND
(1.8 mA, harmless). The rail sags by tens of millivolts at most; a driven output or a weak
pull-up collapses.

### The ESP32-S3 cannot listen to this directly

GPIO `VIH` on an ESP32-S3 running at 3.3 V is **0.75 × VDD ≈ 2.45 V**. A 1.70 V idle-high
line sits in the undefined band between `VIL(max) ≈ 0.83 V` and `VIH(min)`. It may read,
it may not, and when it does it can read *wrong* — corrupted bytes that look like a baud
mismatch. At 921600 one bad bit per byte is enough to make the log useless.

This is why the listening tap needs a level translator too, not just the transmit path:

- **74LVC1T45 ×2** (or one 74LVC2T45): VCCA from the Dot's **VCC pad** (1.7–1.8 V),
  VCCB 3.3 V, DIR strapped per channel. `VCCA` range is 1.65–5.5 V, so 1.7 V is in spec.
  Feeding `VCCA` from the pad makes the translator track the device's own IO rail.
- **BSS138 bidirectional module** as the cheap option: works 1.8 ↔ 3.3 V, but its 10 kΩ
  pull-ups give ~200 ns edges against ~1.08 µs bit times — workable, less margin.
- **Not** a resistive divider: it lowers the level further and guarantees failure.
- Bench hack, listen-only: 2N3904 with 10 kΩ base, 10 kΩ collector pull-up to 3.3 V. Inverts;
  compensate in software. Fine at 921600 if leads are short.

### Wiring order

1. Load test → identify VCC. Mark it.
2. Translator with `VCCA` on that pad, **Dot → ESP32 direction only**.
3. ESP32 RX on one of the two remaining pads, capture a full boot. Text ⇒ that is TX.
   No text ⇒ try the other one.
4. Do **not** connect the ESP32 TX to the Dot yet: two push-pull outputs on one net is
   contention, and reading `bootdelay` does not need it.

The ESP32-S3 GPIO is 5 V-intolerant but 1.7 V is not a damage risk — the failure here is
functional (threshold), not electrical.
