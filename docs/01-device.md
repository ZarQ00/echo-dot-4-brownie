# 01 — Device profile and partition map

## Identity

| Field | Value |
|---|---|
| Retail model | Echo Dot (4th generation) |
| Model numbers | `B7W64E`, `AEOBN` |
| Codename | `brownie` |
| SoC | MediaTek MT8512, NAND storage (from OTA filename `..._mt8512_nand-NS6575_...`) |
| FireOS | 6.5.7.5 |
| Build | 8349 |
| OTA package | `update-kindle-brownie_mt8512_nand-NS6575_user_8349_0013323246980.bin` |
| OTA size | 128,681,684 bytes |
| OTA sha256 | `8e928cc7f1897642e2031078fd2ddb02d32b4799f6eb88a58d539360dacd59f5` |

Comparison device: Echo Dot 5, codename `cannoli`, MT8519, same build 8349
(sha256 `a55e7223383ec0c3987b0bcdda4105049a5433b11b1ef3d0053566b10f5996d9`,
matching the public `cannoli-os-builder` pin).

## Where to get the packages

These are public firmware records, not leaks. We link to them and publish hashes; we do
not redistribute the images themselves.

- `brownie` (Dot 4):
  https://ftvdb.com/echo/firmware/com.amazon.brownie.android.os/799f78eebae48b3002cc92299861a88d-13323246980-fire-os-6-5-7-5-ns6575-8349-2026-10-27/
- `cannoli` (Dot 5):
  https://ftvdb.com/echo/firmware/com.amazon.cannoli.android.os/0bf96b3cd8fca30fdd12f61208e44d76-13323246980-fire-os-6-5-7-5-ns6575-8349-2026-10-27/

Check the sha256 of whatever you download against the table above before analysing it. If it
does not match, you have a different build and the comparisons in `docs/02` will not line up.

## OTA format

The package is a ZIP containing `payload.bin`, an Android OTA payload
(magic `CrAU`, version 2). Extracted with `payload_dumper`.

## Partition inventory

`brownie`:

| Partition | Size (bytes) |
|---|---|
| boot | 11,161,600 |
| system | 124,944,384 |
| uboot | 970,752 |
| tee1 | 512,000 |
| tee2 | 512,000 |
| brhgptlk_0 | 237,568 |
| brhgptlk_1 | 237,568 |
| brhgptlk_2 | 237,568 |
| brhgptlk_3 | 237,568 |
| reserve_0 | 4,096 |
| reserve_1 | 4,096 |
| reserve_2 | 4,096 |

`cannoli`:

| Partition | Size (bytes) |
|---|---|
| boot | 10,072,064 |
| system | 131,088,384 |
| uboot | 991,232 |
| tee1 | 647,168 |
| tee2 | 647,168 |
| mcupm | 122,880 |
| scp | 1,028,096 |
| brhgptlk_0..3 | 249,856 each |
| reserve_0..2 | 4,096 each |

### Notes

- Same partition scheme, different SoC support blocks: `brownie` ships no `scp`/`mcupm`.
- Both carry four `brhgptlk_*` copies. These are BL2/LK images and are the most interesting
  targets, because the Dot 5 unlock stores per-device key material inside BL2.
- `reserve_*` are 4 KB and untouched by the OTA.

## What is missing from the OTA

The **preloader** is not part of the OTA payload on 4th-generation Echos. This is the single
most important structural difference from the Dot 5, whose unlock starts in the preloader's
USB mode. Upstream confirms the same in `bboe/firebreak` PR #192.

Consequence: whatever we do from software has to survive a boot chain whose first stage we
cannot read, modify, or reach.
