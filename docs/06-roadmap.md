# 06 — Roadmap and open questions

Status at 2026-12-04: **blocked on first-stage execution.** Work below is ordered by
cost/benefit, cheapest and least destructive first.

## Track A — information (days, no risk)

- [ ] Collect boot UART logs from other `brownie` units. The pads are documented; the output
      is not. Everything downstream depends on knowing where the console dies.
- [ ] Enumerate `lsusb` behaviour across boot states: cold boot, holding action button,
      holding both volume keys, USB attached at power-on. We need one `0E8D:*` hit.
- [ ] Diff `brhgptlk_*` (all four copies) between `brownie` and `cannoli` to locate the BL2
      key material that `cannoli` has at `0x353E8`.
- [ ] Confirm whether the four `brhgptlk` copies differ from each other. If they are slots,
      there may be a fallback slot we can influence.

## Track B — bootrom / preloader (weeks, medium risk)

- [ ] Determine whether MT8512 retail units expose MediaTek bootrom (`0E8D:0003`). If yes,
      the `mtkclient` toolchain applies and the situation changes completely.
- [ ] If USB download is reachable, test whether `D7`/`D5` are accepted before verification.
      This is the exact question that decides the whole project.

## Track C — U-Boot (weeks, low risk to the unit)

- [ ] Port the FIT `archive/` transform to `brownie`'s build (including `-recovery`).
      This is mechanical once a staging primitive exists; it is listed here because it can be
      developed and tested offline against the extracted images.
- [ ] Identify every config node in `brownie`'s `boot.img` and confirm the board-revision
      selection path, so a modified image lands on the right config.

## Track D — hardware (last resort)

- [ ] Identify the eMMC package and locate test pads.
- [ ] Read the eMMC off-chip with a programmer, on a sacrificial unit.
- [ ] Note: publicly circulated advice for this model is "software older than May 2026 plus
      BGA skills". Treat that as a rumour until someone documents it.

## What we will not do

- Publish Amazon firmware images or extracted partitions.
- Publish device-unique keys, MAC addresses or serial numbers.
- Ship a "brick your Dot" script with no recovery path.

## Definition of done

A Dot 4 boots a locally built image with `adb`/root, and a recovery path back to stock is
documented and tested by someone other than the author.
