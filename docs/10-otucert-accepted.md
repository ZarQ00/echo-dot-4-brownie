# 10 — `flash:otucert` accepted: the gate was length, not signature

This note corrects an earlier reading of the fastboot path. Up to now we assumed
`flash:otucert` refused everything because the certificate was rejected cryptographically.
It does not. **The setter performs no cryptographic validation at all. It checks the size and
copies the bytes into a RAM buffer.**

The length it wants is **592 bytes** (`0x250`), base64-encoded to 792 characters (`0x318`).

## The measurement

Payload: 592 bytes from `/dev/urandom`. No magic, no TLV, no signature, no structure of any
kind. Base64-encoded to 792 bytes and sent as a normal fastboot `download` followed by
`flash:otucert`.

```
>>> download:00000318
    <= 'DATA00000318'
  enviados 792 B
    <= 'OKAY'
>>> flash:otucert
    <= 'OKAYsuccess'
```

`OKAYsuccess`. The device stored 592 bytes of noise as if it were a certificate.

## Why the earlier attempts failed

Twenty previous probes returned `FAILFailed to set otucert`:

| Payload | Bytes sent | Decoded | Result |
|---|---|---|---|
| single byte | 1 | 1 | FAIL |
| DER certificate | 789 | ~591.75 | FAIL |
| PEM certificate | 1123 | — | FAIL |
| base64 of the DER | 1052 | ~789 | FAIL |
| lengths 2 … 4096 | varied | varied | FAIL |
| base64 of 592 random bytes | 792 | **592** | **OKAYsuccess** |

The 789-byte DER file is the interesting one: base64 of 789 bytes decodes back to 789, and
`789 / 4 * 3 = 591.75`, so the nearest whole number of encoded characters never produces
exactly 592. It failed by a fraction of a byte. The gate is `decoded_length == 592`, and
nothing else.

A rough base64-encoded string whose decoded length happens to be 592 would also be accepted.
The content is not inspected.

## Where this lands in the binary

This matches the static analysis exactly. `verify_set_otucert` at `0x44e14858`:

- base64-decodes the fastboot payload,
- requires the decoded length to be `0x250`,
- copies it to the fixed RAM buffer at `0x44f063f0`,
- returns success.

The cryptographic work is elsewhere: the cross-check at `0x44e14988`, which calls the RSA
verify routine at `0x44e14f5c` over a 0x150-byte payload plus a 0x100-byte signature, with
`0x127` passed as the fifth argument. That routine reads its public key from a fixed `.data`
address, `0x44eaa8c8`, which is **zero** in this build. No embedded X.509 certificate exists
anywhere in `uboot.img`.

Two independent paths — a disassembler and a live device — agree on the same number, 592.
That is the useful part of this result: the static analysis predicted the accepted length
before it was measured.

## What this proves

- The `otucert` fastboot command is **dispatched before** the general `flash:` gate. It is not
  a blocked command; it has its own handler with its own rules.
- We can place an arbitrary 592-byte blob in the bootloader's staging buffer, repeatedly, over
  the ESP32 bridge, without writing NAND.
- The refusal we kept seeing was our own malformed length, not a security boundary.

## What this does not prove

- That the unlock path consumes the staged certificate at all.
- That a certificate placed there survives a reboot. The buffer is RAM; the handler's name and
  the fixed address suggest it is volatile staging, not storage.
- That anything is verified, or that verification can be satisfied. The key at `0x44eaa8c8` is
  zero, and no other copy of it was found in the OTA images we hold.

Placing a certificate is not unlocking the device. It is the difference between a wall and a
locked door, and we can now reach the lock.

## Next measurement

`flash:otucode` is the sibling command, at `0x44e148dc`, and the static analysis says it takes
**256 bytes** (`0x100`). Placing a correctly sized `otucode` next to a correctly sized
`otucert` is the first state in which the cross-check at `0x44e14988` has both halves of the
pair to look at.

Even with garbage on both sides the *failure mode* is worth recording: whether it complains
about structure, about the signature, or about a device identifier tells us what the verifier
checks first, and that ordering is not visible in the disassembly.

Any `flash:` probe writes bootloader state and is run one shot at a time, with the owner's
explicit go-ahead.

## Reproduction notes

- Transport: ESP32-S3 USB-host bridge, fastboot gadget `1949:02b0`, interface `ff/42/03`,
  bulk `0x81` in / `0x01` out. Full-speed, so `wMaxPacketSize` must be capped to 64 or the
  transfer fails with `ESP_ERR_NOT_SUPPORTED`. See `docs/03-hardware-access.md`.
- The device must answer fastboot. During boot it first enumerates as `0e8d:2000`
  (preloader, brief window) and then as the Amazon fastboot gadget.
- The payload is synthetic. No Amazon firmware, key material, or device-unique identifier is
  published here, per `docs/07-publishing-policy.md`.
