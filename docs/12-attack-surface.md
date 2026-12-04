# 12 — Attack surface review of `brownie` (NS6575 / 8349)

Static review of the images we already hold: `system.img` (squashfs + zstd), the boot FIT
(kernel 4.9.77 + recovery ramdisk), `uboot.img` and `tee1/tee2`. Every claim below is either
read out of those images or measured over USB; nothing here is assumed.

The goal was narrow: find a way in that does not need a soldering iron, and rank what is left
by cost. Two findings change the plan.

## 1. The console exists, and we were listening at the wrong speed

`uboot.img` carries the full environment as a single blob. Duplicate keys appear in it and
the last one wins, so this is the effective configuration:

```
baudrate=921600
stdin=serial  stdout=serial  stderr=serial
bootdelay=2 ... bootdelay=-2        <- last wins: -2
loadaddr=0x41000000  fdt_high=0x5d800000
bootcmd=run mtk_boot
mtk_boot=run boot_rd_img;bootm ${loadaddr}#${loadcfg};reset
boot_rd_img=ubi read ${loadaddr} ${boot_partition} ${bootimage_size};iminfo ${loadaddr}
```

and the kernel arguments baked next to it:

```
console=ttyS0,921600n1 init=/init rootwait ro initcall_debug loglevel=7
androidboot.hardware=mt8512
earlycon=uart8250,mmio32,0x11005000
```

`docs/03` recorded a UART attempt at **115200** with no output at all. That is the wrong
baud rate: both U-Boot and the kernel drive the same UART at **921600**. The bridge firmware
already has a 921600 build (`firmware/dotbridge-esp32-921600.bin`), so this is a reflash and
one boot, not a redesign.

What it buys: the complete U-Boot and kernel boot log, the decision point between normal,
fastboot and recovery boot, and the exact status codes the preloader prints if its own log is
enabled (`0xDB UART1_LOG_EN`).

What it does **not** buy: a prompt. `bootdelay=-2` makes `abortboot()` return immediately
without ever reading the serial port, so the "Hit any key to stop autoboot" path never runs.
Unless the stored environment in NAND differs from the compiled one — which we cannot see
statically — UART is read-only.

## 2. U-Boot: everything is there except the door

The command table is a normal, complete U-Boot: `mw`, `mw.b`, `md`, `setenv`, `run`, `go`,
`bootm`, `booti`, `loady`, `tftp`, tftp/ymodem download, and a console bound to `serial`.
`loadaddr` is `0x41000000`. In other words, one prompt is equivalent to arbitrary code
execution in RAM before any signature check.

That prompt is gated only by `bootdelay=-2`. Everything else — memory write, image download,
jump — is present and unrestricted. This is why the `bootdelay` line above matters more than
it looks.

## 3. Preloader: the last unsigned-write candidate

`GET_TARGET_CONFIG` (`0xD8`) returns a flag word whose bits are documented in the protocol:
bit 6 = `MEMREAD`, bit 7 = `MEMWRITE`. The preloader command table also defines, per the
protocol used by `mtkclient`:

| cmd | meaning |
|---|---|
| `0xD0` | READ16 |
| `0xD1` | READ32 |
| `0xD2` | WRITE16 |
| `0xD4` | WRITE32 |
| `0xD5` | JUMP_DA |

If `MEMREAD`/`MEMWRITE` are set on this unit, the picture changes completely: read the
preloader's own code out of RAM, find the verification routine, patch it with `WRITE32`, then
`SEND_DA` an unsigned payload and `JUMP_DA`. No glitch, no NAND reader, no soldering.

This is untested. It is also cheap to test: one `D8`, and if the bits are set, one protected
read. A failed command stalls the endpoint and costs a power cycle, which is the same cost as
a failed FIT upload.

Related negative result already in hand: `JUMP_DA` with the 612-byte DA returns `0xFFF7`, the
preloader's own refusal, not a transport error.

## 4. FireOS flags: ADB, console and auth bypass by bit

`/init.fosflags.sh` reads a hex mask from `/proc/idme/fos_flags` and acts on it, as root:

| bit | effect |
|---|---|
| `0x01` | append `adb` to `persist.sys.usb.config` |
| `0x04` | `start console` — the headless build's serial shell service |
| `0x08` | `persist.sys.mdump.enable=1` (ramdump) |
| `0x10` | init log level 7 |
| `0x20` | `amazon.fos_flags.noadbauth=1` — ADB **without authentication** |
| `0x100` | skip boot dexopt |

Two things make this more than trivia. First, `adbd` itself reads `/proc/idme/fos_flags` and
`/proc/idme/usr_flags` — it does not depend on the property alone. Second, the script's own
comment marks `/proc/idme/usr_flags` as *"user controllable flags (privilege not required to
set)"*. If that node is writable by an unprivileged uid, then `0x01|0x20` gives an
unauthenticated ADB shell on the next boot, and `0x04` gives a shell on the UART.

`0x04` is the interesting one for us: `console` is `/system/bin/sh` running as uid 2000, and
uid 2000 is exactly what the setuid `su` below accepts.

The gap is getting a write into `/proc/idme`. That is the same class of problem as everything
else here, so treat this as a multiplier — a one-bit change once *any* local write primitive
exists, not as an entry by itself.

## 5. One setuid binary, and it is the useful one

`unsquashfs -ll` on the whole system image returns exactly one setuid file:

```
-rwsr-x--- root/2000  17940  system/xbin/su
```

`system/xbin/su` is a stock AOSP-style `su`, statically inspected: `getuid()` must be `0` or
`2000`, then `setgroups(0)`, `setgid()`, `setuid()`, `setenv()` and `execvp()`. Its group is
`shell` and its mode is `4750`, so **any** process at uid/gid 2000 can become root. It is not
SELinux-gated in any way we can see, and the build's own properties set
`ro.boot.selinux=disable`.

Consequence: a shell-level primitive is a root primitive. There is no second hurdle.

## 6. Scripts that run as root

| script | started by | touches | writable input |
|---|---|---|---|
| `davsFileCheck.sh` | `davsCheckAsRoot` | `find /data/davs -user root`, then `rm -rf /data/davs/*` | `/data/davs` (owned by `davs`) |
| `random_seed.sh` | `load_seed` / `store_seed` | writes `/data/seed/random-seed` every 600 s | none |
| `btmac.sh` | `btmac` | reads `/proc/idme/bt_mac_addr`, sets a property | `/proc/idme` |
| `init.fosflags.sh` | `wipe_fos_flags`, plus a boot-time caller | see §4 | `/proc/idme/*` |
| `enableswap.sh`, `set_memtotal_prop.sh`, `dhcpcd_static.sh`, `p2p_dnsmasq.sh`, `disable_rf.sh` | one-shots at boot | system properties | none |

No `import` of an rc file from `/data`, and no `exec` of a path under `/data`, was found. The
one script whose input is attacker-adjacent is `davsFileCheck.sh`, and it only deletes inside
`/data/davs`; `rm -rf` does not follow symlinks, so it is not a pivot.

## 7. Network-facing root daemons

`avahi-daemon` is started as **root** and with `--no-drop-root`:

```
service avahi-daemon /system/bin/avahi-daemon --no-drop-root
    user root
    group dbus
    disabled
```

A root mDNS responder is a remote, unauthenticated surface on the LAN. It is only started
when the Wi-Fi stack comes up (the service is `disabled` and started by an `on boot` step in
`init.mt8512.rc`), so it is a real target only on a provisioned device. Worth a version check
before anything else; it is not something to attack blind.

## 8. What is genuinely closed

- Preloader `D7` with a modified FIT: `0xFFF3`, measured across the whole variant battery
  (`docs/09`). `off_dt_strings` lies are rejected with `0xFFFF`; `size_dt_strings` is ignored
  and proves nothing.
- Any boot image whose content inside `hashed-nodes="/"` changes.
- Fastboot `flash`, `erase`, and every `oem` subcommand except `oem flags PRINT`:
  `fastboot command %s is restricted on locked hardware`.
- Recovery as a shortcut: its `adbd` is `disabled` and `ro.debuggable=0`, and the recovery
  ramdisk is only entered through the `misc` BCB — which needs a write we do not have.
- ADB as a shortcut: `ro.adb.secure=1`, `adbd` reads `/adb_keys` and
  `/data/misc/adb/adb_keys`, and neither exists in the shipped images.

## 9. Ranked next tests

1. **UART at 921600.** Reflash the bridge with the 921600 build and read one full boot. Cheap,
   and it either confirms `bootdelay=-2` in practice or hands us a U-Boot prompt, which ends
   the problem outright.
2. **`GET_TARGET_CONFIG` bits.** One `0xD8`. If `MEMREAD`/`MEMWRITE` are set, the preloader
   becomes a RAM editor and `0xD1`/`0xD4`/`0xD5` is a complete exploit chain.
3. **`fastboot boot`.** Untested because every attempt so far landed in the preloader. If the
   `boot` verb is not in the restricted table, a downloaded image runs from RAM without
   touching flash.
4. **`/proc/idme` permissions.** One `ls -l` on the device, whenever a shell exists. Decides
   whether §4 is a one-bit escalation or a dead end.
5. **CVE-2026-46728 on `brownie`.** Our in-place FIT patcher cannot restructure the tree, so
   this is still open on this unit: it needs a rebuilt FIT with the payload moved out of the
   hashed subtree, not a same-size byte patch.

The glitch and the NAND reader stay on the list, but they are now behind a 30-minute UART
test and a one-byte protocol question.
