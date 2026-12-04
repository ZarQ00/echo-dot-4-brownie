# 04 — Fastboot findings

Once the ESP32 bridge was up (`docs/03-hardware-access.md`) we got a genuine fastboot
handshake, not a stub.

## What the device reports

```
fastboot: 0.4
max-download-size: 0x01e00000   (30 MB)
```

Bootloader: Amazon/MediaTek, locked.

## What that means in practice

`fastboot 0.4` with a real `max-download-size` means the protocol layer is alive and the
device is willing to talk. It does **not** mean we can write anything:

- `flash:` is rejected for every partition whose handler is gated, with one documented
  exception: `flash:otucert` has its own handler that accepts a 592-byte payload. See
  `docs/10-otucert-accepted.md`.
- `unlock` requires a token signed by Amazon; there is no `fastboot oem unlock` that we can
  satisfy ourselves.
- The command set is restricted to the subset Amazon ships — no vendor commands that expose
  memory, no `oem` escape hatch.

So the session is useful for **interrogation** (`getvar`, capability probing, confirming
which boot stage we are in) and useless for **modification**.

## Why this is still progress

Two things are now settled:

1. The USB path into the device works and is reproducible — no per-unit soldering, no
   guessing about wiring.
2. The refusal is a **policy decision in the bootloader**, not a broken connection. The
   device hears us and says no.

That distinction matters: it tells us an unlock has to arrive *before* this stage, because
this stage will never grant it.

## Open question (answered)

Whether a key combination reaches a MediaTek bootrom mode before LK. **It does not.** Across
255 recorded enumerations, including a dedicated sweep of button combinations, the device
exposes exactly two USB identities: `0E8D:2000` (preloader) and this `1949:02B0` fastboot
gadget. `0E8D:0003` — bootrom — never appears. See `docs/09-preloader-transport.md`.

That closes the `mtkclient`/`kamakiri` route by measurement, not by assumption: there is no
bootrom stage on this hardware to hand a payload to. The preloader download path does exist
and does accept a transfer, but it verifies an RSA signature and returns `0xFFF3` for any
modified image.
