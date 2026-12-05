# The `hassmic` port to this unit (code)

This directory holds the source side of what `docs/14-hassmic-on-brownie.md` describes: the
device directory for [`hassmic`](https://github.com/Gamer92000/echo-dot-assist) and the two
changes that unit needed in `scripts/system/main.sh`.

It applies to upstream `17b6380` (*Action button: a ringing timer goes before the music*,
2026-12-03). Nothing here is a release; one unit, Fire OS NS6575 / 8349, was run through it.

## What is here

- `devices/brownie/` — the port itself: `board.c`, `kconfig`, `device.conf`, `device.mk`,
  `hassmic.rc`, `sepolicy.rules`, `prepare.sh`, `Module.symvers`, the three `stubs/*.syms`
  link stubs, `PORTING_NOTES.md`, and `evidence/` (the 41 files read off the unit:
  properties, mixer paths, ALSA, init, users, LED resources, storage).
- `patches/0001-main.sh-remove-Z-domain-and-reduced-led-table.patch` — the two edits to
  `scripts/system/main.sh`, with the reasoning in the comments:
  1. `runas -Z u:r:hassmic:s0` is gone. In that domain the daemon dies with `SIGSEGV`
     (`rc=139`) a second after `setup:`; as `su` it runs, with SELinux still enforcing.
  2. `LED_TABLE` points at `/system/etc/hassmic-led-table.json` (15299 B, flat, `lp5036`
     only) instead of the HAL's 119396 B `led_mute_ring_config.json`, which
     `ringlive.c` cannot parse — it reads the table into a 64 KiB buffer.

To use it: copy `devices/brownie/` into the upstream `devices/` and apply the patch, then
build and install as usual.

## What is deliberately not here

- **Amazon's LED resources.** The 657 animations and the stock layer config are Amazon's,
  so they are not redistributed. `docs/14-hassmic-on-brownie.md` says where each file has
  to end up and why `layer_config_common.json.pre-hassmic` must exist in *two* places.
- **Firmware, patched partitions and images.** Per `docs/07-publishing-policy.md`: no
  `system.img`, no OTA partitions, no loaders.
- **Keys.** Only the public half of the update key (`update.pub`, 32 B EdDSA) belongs on
  the device; the private half never leaves the build machine and is not here either.
