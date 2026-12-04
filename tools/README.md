# Host-side tooling

This is the software half of the setup. The hardware half is the ESP32-S3 USB host
bridge in `esp32-dot-bridge/`: the Dot's USB pads go to the S3, and the S3 exposes two
TCP ports on the LAN.

Everything here was used to produce the measurements in `docs/09-preloader-transport.md`
and `docs/04-fastboot.md`. It is published so the next person does not have to rebuild
it from scratch; it is not a one-click unlock.

```
Dot USB pads ──USB──▶ ESP32-S3 ──TCP 2325 (events)──▶ listen.py / mtk.py
                                 └─TCP 2326 (tunnel)──▶ mtk.py / fb.py
```

* Python 3.8+, no third-party packages.
* Inline comments are in Spanish (the author's working language); the docs are in English.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `DOT_BRIDGE` | `127.0.0.1` | IP/host of the ESP32-S3 bridge |
| `DOT_UBOOT_IMG` | `../ota/uboot.img` | FIT image to upload (extract it yourself) |
| `DOT_DA_PAYLOAD` | `../mtkclient/.../mt8512_payload.bin` | DA payload from mtkclient |
| `DOT_CAPTURE` | `usbhost.log` | Output file for `listen.py` |

No firmware images or third-party binaries are vendored here. The FIT comes from the
public OTA record (`docs/01-device.md`); the DA comes from
[bkerler/mtkclient](https://github.com/bkerler/mtkclient), which is GPL-3.0 and is not
redistributed in this repository.

## Tools

### `mtk.py` — preloader transport library

Implements the bridge framing (`0x01` OUT, `0x02` IN, `0x03` CONTROL), the MediaTek
handshake (`A0 0A 50 05` → `~byte`), and `wait_mtk()` / `run_armed()` to catch the short
preloader window at power-on.

The three host-side bugs that make naive attempts fail are handled here: the cached
descriptor is clamped to 64-byte MPS before the claim, IN transfers are rounded to a
multiple of the endpoint size, and the data interface is claimed only after the device
signals `ready`.

### `listen.py` — enumeration capture

Subscribes to the event port and timestamps every `dev` / `ready` / `gone` record.
Useful to prove what the unit enumerates as across boot states.

```
DOT_BRIDGE=192.168.1.50 python3 tools/listen.py
```

### `brom_info.py` — read-only security probe

Tries the standard MediaTek information commands (`0xD8`, `0xFB`, `0xFC`, `0xFD`,
`0xFE`, `0xE7`). On this preloader they are not implemented: it echoes the command byte
and never returns the payload, so the security configuration cannot be read this way.
The script stops at the first failure because a failed command STALLs the endpoint.

### `brom_fit_upload.py` — upload a FIT (`0xD7`)

The measured sequence:

```
D7 | addr | len | sig_len=0 | status | data | checksum | status
```

* Genuine `uboot.img` from the OTA → `0x0000`, and `0xD5` jumps to U-Boot.
* One modified region → `0xFFF3`, with or without the FIT hash recomputed.
* A 612-byte non-FIT payload → `0xFFF7` (this preloader's own "refused" code, not an
  MTK status).

`--salta` adds the `0xD5` jump. Without it the payload is only uploaded to SRAM.

```
DOT_UBOOT_IMG=/path/to/uboot.img python3 tools/brom_fit_upload.py
```

### `brom_jump_da.py` — SEND_DA + JUMP_DA

Same sequence with the mtkclient `mt8512_payload.bin`. It exists to test whether an
unsigned DA runs. On this unit it does not: the load returns `0xFFF7` and the jump
STALLs. Kept because it is the probe that closed that hypothesis, and because it is the
harness a glitching attempt would reuse.

**This executes ARM code from SRAM.** There are no flash writes, but a payload that does
not fit leaves the unit hung until the 12 V is cycled. Do not run it on a unit you cannot
power-cycle.

### `fb.py` — fastboot over the same tunnel

```
python3 tools/fb.py getvar:version
python3 tools/fb.py getvar:all
python3 tools/fb.py download:file.bin
```

`download:` only fills the 30 MB RAM buffer; `flash:` is refused on locked hardware.

### `fdt_dump.py` — FIT/FDT tree dump

Prints nodes, properties and inline data sizes. Used to confirm that `uboot.img` has
`hashed-nodes = "/"`, which is why the Dot 5 `archive/` trick does not transfer as-is.

```
python3 tools/fdt_dump.py uboot.img
```

## Minimal reproduction

1. Flash the bridge, join it to the network, confirm `listen.py` connects.
2. Start `listen.py`, power-cycle the Dot with the action button held.
3. In the `ready` event, run the probe you want. The preloader window is a few seconds.
4. The bridge keeps the unit powered; a failed upload needs a 12 V cycle, not a reflash.

## Licence

MIT, same as the repository. `mtkclient` payloads and code remain GPL-3.0 and are not
included.
