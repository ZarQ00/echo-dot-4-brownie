# 13 — The Laser route, ported to brownie (and reproduced here)

Status as of 2026-12-04. HuskerMinion announced it in
[bboe/firebreak#211](https://github.com/bboe/firebreak/issues/211#issuecomment-7417270273) and wrote it up
in [Gamer92000/echo-dot-assist#305](https://github.com/Gamer92000/echo-dot-assist/discussions/305),
attaching `brownie-laser-port.zip`.

One unit, Fire OS NS6575/8349. Result: **root USB adb on slot B**, SELinux enforcing, **stock slot A kept**
and confirmed recoverable with only the preloader window.

This note records what we verified locally, not what the write-up claims.

## The route in one line

No signed FIT is forged. The preloader's download window (`0e8d:2000`, ~1.2 s after power-on) takes a
stock U-Boot in RAM, patched in three places and **re-sealed through the archive trick**
(`CVE-2026-46728`), so the LK's own `key-dev` key still verifies it. That RAM loader speaks fastboot with
the gates lifted and writes slot B. `misc` goes last, so a failure before it leaves A booting.

## Verified against our own copy of the 8349 OTA

Our `brownie/ota.bin` is byte-identical to the OTA the port was built from:

```
8e928cc7f1897642e2031078fd2ddb02d32b4799f6eb88a58d539360dacd59f5
```

The three U-Boot patch sites and the kernel command line site are present with exactly the preimage
bytes the script pins. `uboot.img` is a FIT with `data` at file offset `0xcc`, so file offset =
`0xcc + (addr - 0x44e00000)`:

| Patch | Address | File | Preimage | Present |
|---|---|---|---|---|
| fastboot restriction check | `0x44e4491c` | `0x449e8` | `fd7bbea9fd030091` | yes |
| flash production-lock branch | `0x44e3ed64` | `0x3ee30` | `c0000034` | yes |
| verity decision | `0x44e41d54` | `0x41e20` | `fd7bbfa9fd030091` | yes |
| kernel cmdline format | payload `+0xb82f6` | `0xb83c2` | ` root=/dev/dm-0 dm="system none %s,0 1 android-verity %s" ...` | yes |

The LK's signing key is where they say: `brhgptlk_0.img` at `0x37d58` holds a FIT (`d00dfeed`,
`size_dt_struct` `0x7e7`) with `signature` / `key-dev` / `key-daa`, both `sha256,rsa2048`.

Partition sizes from the write-up line up with the images: `system.img` is exactly `0x7728000`.

## Reproduced the whole bundle, bit for bit

With `firebreak` + `laser-os-builder` cloned, `uv sync`, `qemu-user-static` and the 8349 OTA, the four
offline steps produce images that match `SHA256SUMS` exactly — **10 of 10 built artifacts**, including
the two loaders whose reseal is the hard part:

```
access.img             24a1320d... OK      boot_b.img      32d150fe... OK
rootb.img              209cdd21... OK      system_b.img    e2c20715... OK
misc_a.img             3f421e86... OK      misc_b.img      b94f8930... OK
piece-01..04.img                             04b3c156/ cf29f4a1/ e8225618/ ad7cbcca  OK
```

`verity.img` is not built: on brownie it boot-loops (no dm-verity metadata in a rebuilt squashfs), which
is why `rootb` also patches the kernel command line.

So the pipeline is deterministic from the public OTA, and the images that ran on their unit are the
images we can rebuild here. Nothing needs to be downloaded from a stranger.

## What differs from Laser (why the port is needed)

1. `system_b` lives on **UBI**, not eMMC. A RAW/FILL sparse chunk at block 0 opens a volume update sized
   `total_blks × blk_sz` **from that piece's header**; every later chunk is appended and its offset is
   ignored. Stock `sparse.pieces()` declares only each piece's own span, so the update closes after piece
   1. Fix: rewrite every header to the full image size and add a `DONT_CARE` tail — 4 pieces under
   `0x1e00000`, the same way AOSP fastboot splits oversize images.
2. `misc` is `0x3e000`, not Laser's size.
3. U-Boot payload offsets differ (`0x4491c`/`0x3ed64`/`0x41d54` vs `0x45d64`/`0x3c9a0`/`0x3e86c`);
   instruction bytes at every site are identical, so the patches themselves carry over unchanged.
4. The kernel command line needs Cannoli's root-a patch: mount the squashfs straight from the UBI block
   device, without `dm`/`android-verity`.
5. `getvar current-slot` on the RAM loader is hard-coded: handler `0x44e3e5d8` returns the tail of
   `androidboot.slot_suffix=_a`, so it always says `_a`. The real check is the next LK line on the UART
   (`choose second boot partition:uboot_b`).

## Hardware prerequisites

- **USB D+/D−/GND soldered to TM48/TM49/TM92** on the 6-pad header under the foot (base side).
  **TM91 is 12 V — tape it before soldering.** Their first board died exactly that way: D+/D− read
  38/15 Ω to ground afterwards and the SoC never booted again. TM80 is the other GND; TM13 is a ~0.5 V
  sense line (1–1.8 MΩ) and is not needed.
- Optional but strongly advised: **UART on J6**, unpopulated 3-pin footprint on the base side's left edge
  near U19 — `GND / 60 Hz pulse (not console) / TX`, TX being the pad nearest the LED ring and the board
  edge, **921600 8N1 at 1.8 V**. Preloader, LK, ATF and U-Boot print there; the kernel console is off.
  No RX found.
- `sudo install -m 644 contrib/73-brownie.rules /etc/udev/rules.d/` for `0e8d:2000` and `1949:02b0`.
- Keep the Dot off Wi-Fi while doing this.

This **replaces the ESP32-S3 USB-host bridge** for the unlock path: the route needs the Dot's USB device
port on a Linux host running firebreak's pyusb code, not a USB host MCU. The S3 work stays useful for
UART capture, not for this.

## Order of operations

1. `ram_test.py` — RAM-only: loads `access.img`, reads `getvar` (`product brownie`, partition sizes),
   writes nothing. Power-cycle after. **This is the first thing to run once the pads are wired.**
2. `install_b.py --write` — `boot_b`, `uboot_b`, `system_b` (4 pieces), `misc` last. Then power-cycle;
   root adb appears ~30 s after power-on as `1949:02b8`.
3. Rescue, if B does not boot: preloader window opens before LK reads `misc`, so
   `install_b.py --select-a` brings the unit back to stock A. Their run did this on hardware.

Never written: slot A, LK, TEE, preloader, `userdata`.

## Open caveats

- One unit, build 8349. Loaders are build-independent (6562–8888 share `brhgptlk`, `tee1`, `uboot`), but
  the system image is 8349's. Our OTA is 8349, so this is a match, not a guess.
- `misc` is written with both slots marked successful (as Laser does), so a broken B loops instead of
  falling back on its own. That is deliberate: it keeps the rescue predictable.
- No recovery partition, no TWRP. Everything goes through the RAM loader.
- The scripts are unlicensed and ask to be told before reuse outside firebreak/laser-os-builder.

## Relation to our own dead ends

`CVE-2026-46728` alone cannot work on brownie: `uboot.img` declares `hashed-nodes = "/"` and the string
block is covered, so any edit inside the tree fails with `0xFFF3`. The port sidesteps that by attacking
the **LK's** FIT (`key-dev` verifies `uboot.img`) and re-sealing the stock signed stream unchanged — the
same class of trick, one level up. Our FIT experiments (docs/05) were aimed at the wrong verifier.
