# 07 — Publishing policy

This is a research notebook, not a piracy archive. The rules are simple and they are not
negotiable, because breaking them gets the repository taken down and the work lost.

## We publish

- Our own analysis, measurements, and conclusions, including negative results.
- Hashes, offsets, sizes, strings and structure of firmware we obtained from public records.
- Our own scripts and tooling.
- Photographs of hardware, with identifiers removed.

## We do not publish

- **Amazon firmware images or extracted partitions** (`ota.bin`, `payload.bin`, `boot.img`,
  `uboot.img`, `system.img`, …). These are copyrighted. Anyone can fetch them; the
  repository links to the public record instead of redistributing.
- **Device-unique secrets**: keys, certificates, MAC addresses, serial numbers.
- **Anything that turns a reader's device into a brick without warning.** If a procedure is
  destructive, it is documented as such, with a recovery path or an explicit "no recovery".

## Photo hygiene

Before committing a photo: crop out the label, blur the serial and MAC, and check the
background for anything with a readable identifier.

## Log hygiene

Raw logs can carry MAC addresses, device IDs and pairing data. Grep the capture for `MAC`,
`serial`, `0x` identifiers and device names before committing, and read the diff anyway.

## Security disclosure

If you find something that affects devices in the wild — not just ours — please open a
private security advisory on this repository rather than a public issue, and give Amazon a
reasonable window before publishing details.
