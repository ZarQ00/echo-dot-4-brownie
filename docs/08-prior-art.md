# 08 — Prior art: what has been done to neighbouring Echo models

Compiled 2026-12-04. Purpose: stop the next person from repeating a search that already
came back empty, and make explicit *why* a technique that works on one Echo does not
transfer to `brownie`.

Every claim below was checked against a public source on the date given. Where a source
could not be read (login wall, HTTP 403), that is stated rather than guessed at.

## Summary

| Model | Codename | SoC / storage | Public unlock | What it is based on |
|---|---|---|---|---|
| Echo Dot 2 | `biscuit` | MT8163 / eMMC | **Yes**, tethered root | `amonet` + `kamakiri` bootrom, patched preloader |
| Echo Dot 3 | `donut` | MT8163 / eMMC | **Yes** | Same family of bootrom work; supported by `firebreak`, `echo-dot-assist` |
| Echo Dot 3 Refresh | `crumpet` | MT8167 / MT8516, **raw NAND** | **No** | Actively researched, no reproduced root |
| Echo Dot 4 | `brownie` | **MT8512**, raw NAND | **No** | This repository |
| Echo Dot 5 | `cannoli` | MT8519 | **Yes** (vendor bug) | `CVE-2026-46728`, unsigned `hashed-nodes` in FIT |

The pattern is not "newer is harder". It is **storage type plus what the OTA ships**.
`biscuit` and `donut` are eMMC devices whose update packages contain a preloader; that is
what makes the bootrom dance possible. `crumpet` and `brownie` are raw-NAND devices, and
`brownie`'s packages contain no preloader at all.

## `biscuit` — Echo Dot 2 (the one that works)

- `amonet` reads and writes the internal eMMC, which allowed the firmware to be dumped
  and analysed.
- `kamakiri` abuses a bootrom bug to load a **patched preloader** that no longer verifies
  the next stage. The result is a **tethered** root: the payload has to be pushed over USB
  at every boot.
- Once the patched little kernel runs, Amazon's debug features (`fos_flags`) become
  reachable: root `adb`, DM-verity off, SELinux off.
- Write-up: `danieldb.uk/posts/alexa-2/` (read 2026-12-04).

**Why it does not transfer to `brownie`:** eMMC versus raw NAND, a shipped preloader to
patch, and a bootrom generation old enough to have a known bug. The Dot 4 has none of the
three confirmed.

## `donut` — Echo Dot 3

- `bboe/firebreak` roots and unroots Echo Dot 2, Echo 2 and Echo Dot 3 over USB.
- `Gamer92000/echo-dot-assist` lists `donut` (`D9N29T`) as supported.
- Both are eMMC devices with the same class of boot-chain weakness.

**Why it does not transfer:** same reasons as `biscuit`. `firebreak` issue **#211** is an
open request for Dot 4 support with no implementation behind it.

## `crumpet` — Echo Dot 3 Refresh (the closest analogue, and it is still stuck)

This is the most informative case in the whole survey, because it is the nearest hardware
to ours: MediaTek, **raw NAND**, recent Amazon firmware, and someone has been at it for
months with real discipline.

State of that work (`abuchmann/echo-dot-crumpet-research`, read 2026-12-04):

- **BROM enumerates** on some real units (`0e8d:0003`), and `kamakiri` delivers a payload
  and dumps a preloader on some of them. That part is a community hardware report, not a
  reproduced procedure.
- **Download Agent stage 2 never runs.** `Stage wasn't executed` / `Failed to upload da`
  recur across reporters. Their analysis separates *DA1 accepting the transfer* from
  *DA2 actually executing* — the log line everyone quotes only proves the first.
- **The published `amonet` port is wrong for the public firmware.** Three of its hardcoded
  function pointers resolve to the middle of a Thumb-2 instruction, or inside ASCII
  diagnostic strings. The port's author has also warned the raw-NAND target is untested
  on hardware and carries high brick risk.
- **`expdb` is absent** from the CRC-validated NAND GPT on that device, so the custom LK
  destination the port expects does not exist.
- **The TWRP device tree uses eMMC paths** that do not exist on a NAND unit.
- `Gamer92000/echo-dot-assist` explicitly marks `crumpet` (`C78MP8`) as **unsupported**.

**Why it matters for us:** the one advantage `crumpet` has over `brownie` is that its raw
NAND contains preloaders to study and, on some units, a bootrom that answers. We do not
even know whether `brownie` reaches bootrom. If `crumpet` cannot get past stage 2 with a
bootrom in hand, a `brownie` unlock is not a weekend project even in the best case.

## `cannoli` — Echo Dot 5

`CVE-2026-46728`: the FIT image's `hashed-nodes` list sits outside the signature, so a
modified configuration can be signed-adjacent and still accepted. The Dot 5 exploit path
needs an upload-and-jump primitive.

**Why it does not transfer directly:** the strings and the Amazon verification functions
(`amzn_verify_unlock`, `amzn_verify_onetime_unlock_code`, `fit_config_check_sig`) are
present in `brownie`'s U-Boot, but 4th-generation OTA packages ship **no preloader**, so
the entry point the Dot 5 route relies on does not exist here. See `docs/05-cve-2026-46728.md`.

## `mtkclient` and the MT8512

`bkerler/mtkclient` does carry an MT8512 definition: `mtkclient/config/brom_config.py`
contains `name="MT8512"`, `loader="mt8512_payload.bin"`, and a chip entry at `0x8518`
with watchdog, UART, BROM payload address, DA payload address and GCPU base.

That is **chip support in the tool, not device support**. It means the tool will try; it
does not mean the SoC hands over a download agent on this board, and it says nothing about
the DA being accepted. No public report of an MT8512 Echo reaching a working MTK session
was found.

## Forums: what was actually searched

- **XDA** — thread `4808559` ("Amazon Echo Gen 4 / Show 11 Gen 4 / Echo Dot Max pinout
  research") is the useful one: Echo Gen 4 full-size pinout is `TM3` VCC, `TM6` GND,
  `TM1` D−, `TM2` D+, and fastboot is reached with Action + Power. It covers the full-size
  Echo, **not** the Dot 4. Thread `4751623` returns HTTP 403 without a session; not read.
- **4pda** — nothing specific to `brownie`.
- **Reddit** — `r/echodot` and related are not reachable from here (403 / login wall).
  Not searched, and not claimed as searched.
- **GitHub issues** — the productive channel. `firebreak` #211, `echo-dot-assist` #91,
  `mtkclient` (no MT8512 issue that resolves; the referenced number 404s).
- **Home Assistant community** — a Crumpet firmware analysis thread corroborates that known
  exploits are patched on that generation.

## The single data point that changes everything (answered on our unit)

Nobody else found in this survey has reported what a **Dot 4** enumerates as on USB. We have,
and it is now measured rather than guessed (`docs/09-preloader-transport.md`):

- `0E8D:2000` — MediaTek **preloader**, in a short window after power-on. It speaks the full
  MediaTek download protocol and accepts an upload.
- `1949:02B0` — Amazon **fastboot** gadget (`USB download gadget`).
- `0E8D:0003` — MediaTek **bootrom**: **never observed**, in 255 enumerations including a
dedicated button-combination sweep.

So the bootrom world is closed for this device, and the preloader world is open but
signature-gated: the genuine OTA payload loads with status `0x0000`, a modified one returns
`0xFFF3` even with its FIT hash recomputed. That is the shape of the wall, and it is worth
reporting precisely because the alternative — "nobody has looked" — invites people to spend
weeks re-deriving it.
