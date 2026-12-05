# 14 — A rooted `brownie` running hassmic (the point of all this)

Status 2026-12-05. One unit, Fire OS NS6575 / 8349, slot B, SELinux enforcing, stock
slot A untouched and still recoverable.

The goal in `README.md` was "a local voice-assistant stack instead of talking to Amazon".
On this unit it now does that: [`hassmic`](https://github.com/Gamer92000/echo-dot-assist)
runs as a permanent Home Assistant satellite — wake word, microphone, speaker, the light
ring as an RGB light entity — with every Amazon daemon stopped and an egress lock that lets
the device reach private addresses only.

This note records what was needed **beyond** a plain `install-system.sh`, because four of
the five surprises are brownie-specific and would cost anyone else the same hours.

## The footprint on `/system`

`/system` is a read-only squashfs with **0 bytes free** (`113920` of `113920` kB). Nothing
can be installed at runtime; everything is baked into `system_b` and flashed:

- `/system/hassmic/` — binaries and shell scripts (the project's payload).
- `/init.hassmic.rc`, `/init.hassmic-wifi.rc`, plus two `import` lines appended to `/init.rc`.
- `sepolicy` patched offline (stock 503414 B → 538576 B): the `su` transition the rc needs,
  the LEDGID, and the ring's file labels.
- the LED animation set and the brightness table, see below.

## Surprise 1 — the daemon dies with `SIGSEGV` in its own SELinux domain

`main.sh` upstream starts hassmic with `runas -Z u:r:hassmic:s0`. On this firmware that
process dies with `rc=139` about a second after `setup:`. The denial is `dontaudit`ed:
zero `avc` lines with hassmic as the subject, and `permissive` on the type does not clear
it either. Running it as `su` — where the daemon ran before the type existed — works, with
the policy still enforcing. The type and the file labels stay in the policy for later.

## Surprise 2 — the brightness table never parses (the ring stays dark)

`ringlive.c` reads the LED brightness table with `slurp(table, 1 << 16)`: a **64 KiB**
buffer. The HAL's `/system/etc/led_mute_ring_config.json` is **119396 B**, so it is never
read, and the log says `light ring live: not here: no brightness table`. It is also
**nested per driver** (`{"lp5036": {...}}`) while the parser wants `rgbTable` flat.

Fix: a reduced, flat table at `/system/etc/hassmic-led-table.json` (15299 B) with `cap_color`
and only this unit's `lp5036` tables, every `pwm` identical to the HAL's; the other two
drivers (`is31fl3246`, `aw21036`) dropped, which is 67 kB of the original.

## Surprise 3 — where `ring.c` looks for the stock config

The animation installer refuses to replace a config unless it can still see the stock one,
and it looks for it at `path("layer_config_common.json.pre-hassmic")` — **root-relative**,
i.e. `/system/etc/`, and only then under `led-resources/`. Storing it only in
`led-resources/` makes the second boot read our already-merged config as if it were stock,
see `hassmic_` in it, and refuse with `no layer config of stock's to add ours to`. The copy
has to be in both places.

## Surprise 4 — the animations cannot be installed on the unit

657 animations, ~2.5 MB, and `/system` has no room: `sysinstall.sh leds` reports
`room for -512 kB`. They are baked into `/system/etc/led-resources/` at build time, with the
digest `hassmic-leds.digest` the satellite checks at every start, so it finds the set already
installed instead of trying again.

The result is the last line we wanted:

```
ring: our animations are installed (658 files, designs in 0 places)
light ring live: /sys/class/leds/lp5036:ledmod_%d/color, 12 LEDs a file each, at most FF at level 100
```

and in Home Assistant a real `light.<device>_light_ring` entity, `supported_color_modes:
['rgb']`. `light.turn_on` with `(0,120,255)` at brightness 180 lands on the hardware as
`led0 = 0 21 94`; `turn_off` gives `0 0 0`.

## Surprise 5 — ~6 s of every boot was starting Amazon's client to kill it

Alexa is not started by init directly. `ledcontroller` writes
`com.amazon.puffin.PUFFIN_START=1` after the boot animation, and that property (together
with `audio_mixer.init=true`) is the trigger that starts `puffinmrmd`, `puffin`, `cmbd`,
`assetmgrd`, `dacd`, plus `smarthomed` from another rc file. The satellite then spent the
next seconds stopping all of them — because the mixer feeds `micAsr` to **one** client, and
PuffinApp held it long enough for the daemon's first open to fail
(`audio: micAsr delivers nothing (status 110), reopening`).

The stock triggers now also require `property:hassmic.alexa=1`, which `/init.hassmic.rc`
sets to `0` at boot. Nothing starts, nothing has to be stopped, and `alexa-on.sh` sets it
back to `1` when Alexa is wanted (the project's `MODE=stock-online`).

Measured, same unit, `boot.log` timestamps (seconds since boot):

| | before | after |
|---|---|---|
| satellite start | 29.77 | 29.39 |
| light ring live | 41.45 | 37.25 |
| wake word active | 41.47 | 37.27 |
| daemon up (port 26053) | 42.81 | 38.74 |
| self test passed | 48.23 | 42.15 |
| `micAsr` reopen | yes | **gone** |
| HA client connected | 53.49 | 54.79 |

Everything we control is 4–6 s earlier. The HA-side connect moved *later* in that boot,
which is Home Assistant's own retry cadence rather than ours: the daemon was listening
4 s earlier and HA connected when it next looked. Treat the last row as noise, not a
regression to chase.

## Updates without a flash cable

The project's OTA push already exists: a signed bundle to TCP 28929, installed beside the
factory copy under `/data`, restarted, and rolled back by itself if it does not pass the
self test. It needs one thing `install-system.sh` normally leaves behind and a hand-built
image does not: `/system/hassmic/update.pub`, the owner's public key. Without it the port
answers `FAILED no update key on this device`. It is now baked in (32 bytes, EdDSA), and
the private half never leaves the PC.

Then the part that cost an evening: a hand-built `system_b` that starts the daemon
straight from `main.sh` (as the first images here did) accepts and verifies a push update
and **never runs it**. The installer ends with `exec sh /system/hassmic/boot.sh firewall`,
and there was no `boot.sh` on the partition:

```
sh: /system/hassmic/boot.sh: No such file or directory
```

The unit also lost `/data/local/hassmic/ota`, which `boot.sh` is what creates, so the next
push failed earlier still (`FAILED the installer did not answer`). `boot.sh` is the piece
that picks `/data/local/hassmic/ota/current` over the factory copy, counts three failed
starts and falls back. `init.hassmic.rc` now starts `boot.sh`, not `main.sh`, and the image
carries both. After a flash with that in place, the update installed the day before is what
runs:

```
HASSMIC_DIR=/data/local/hassmic/ota/current
sh /data/local/hassmic/ota/current/main.sh satellite
/data/local/hassmic/ota/current/hassmic -P esphome
```

and `ota/tries` goes `1` at boot to `0` once `main.sh` has seen the daemon stay up for a
minute. That counter, not the installer's `OK`, is the proof the update really is in use.

## What is still missing

- `whisper: no model` — the whisper-detection model is a separate download and lives on
  `/data` (the settings page's "Download from Amazon").
- plugins are **on** (`PLUGINS=1` in `hassmic.conf`): the daemon runs under `plugrun` and the
  settings page serves `/plugins/browse`. None is installed — the plugin key material is
  unreadable on this firmware — so the loader is there and idle.
- `wifi motion (experimental): not available on this Wi-Fi driver` — expected on MT7663.

## Not in this repository

The build scripts, the payload and the patched partitions are ours but they embed Amazon's
LED resources, so they are not published here; the findings above are, and that is the part
that saves someone else the hours.
