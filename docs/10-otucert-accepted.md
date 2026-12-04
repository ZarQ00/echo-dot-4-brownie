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
`0x127` passed as the fifth argument.

An earlier version of this note said the verifying key lived at `0x44eaa8c8` and was zero. That
was wrong: `0x44eaa8c8` is a LibTomMath `ltc_mp` descriptor (its `name` field points at the
string `"LibTomMath"`), fixed up by 53 `.rela.dyn` entries and copied to RAM at `0x44f05850`.
It holds math function pointers, not key material. See `notas/RE-otucert-tlv.md` in the
analysis tree.

The real verifying key is a **fixed DER SubjectPublicKeyInfo at `0x44ea7450`**, 294 bytes,
RSA-2048 with `e=65537`, returned by the getter at `0x44e44aa8` together with the length
`0x127`. So `uboot.img` does carry an embedded RSA public key. It is not an X.509 certificate
with a subject and validity dates, which is why the earlier header sweep missed it — but it is
key material, and it is what anchors the chain.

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
- That anything is verified, or that verification can be satisfied. The chain is anchored: the
  certificate's own key, taken from `cert+0x24`, is only trusted after a signature over
  `cert[0x000..0x150)` verifies against the fixed RSA-2048 key at `0x44ea7450`. Producing a
  certificate that passes therefore requires a signature from the holder of the matching
  private key, not merely a correctly sized blob.

Placing a certificate is not unlocking the device. It is the difference between a wall and a
locked door, and we can now reach the lock.

## What the 592 bytes contain

Per the disassembly (`notas/RE-otucert-tlv.md`), the buffer is:

- `0x150` (336) bytes of signed content: an opaque 32-byte field at `0x00` that is never read,
  a length at `0x20`, and a DER public key at `0x24`.
- `0x100` (256) bytes of RSA-2048 signature at `0x150`, over the first 336 bytes.

The chain is: fixed Amazon key at `0x44ea7450` authenticates the certificate; the certificate's
key authenticates the 256-byte unlock code; and the message that gets signed is derived from
the eFuse device identifier, so a certificate is bound to one unit.

There is no magic number and no TLV. The only structural checks are `cmp x2, #0x250` on the
certificate (`0x44e148ac`) and `cmp w1, #0x100` on the unlock code (`0x44e149b8`).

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
