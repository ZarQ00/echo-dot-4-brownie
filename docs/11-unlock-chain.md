# 11 — The unlock chain: reachable, but anchored

This note closes the `otucert` / `otucode` line. `docs/10-otucert-accepted.md` established that
the staging handler accepts a correctly sized blob. This one answers what the verifier does
with it.

Short version: **the handler runs, the check is reachable, and it cannot be satisfied without
Amazon's private key.**

## The command is not gated

`flash:unlock` does not answer `restricted command` like `oem` does. Sending a download whose
length is wrong produces a specific rejection:

```
>>> download:00000001
    <= 'DATA00000001'
  enviados 1 B
    <= 'OKAY'
>>> flash:unlock
    <= 'FAILInvalid unlock code length'
```

So the dispatcher reaches the handler, and the handler reaches its own length check. The
generic "restricted on locked hardware" wall does not apply to this command. The gate that
stops us is the cryptographic one, not the policy one.

`getvar:unlock_status` answers `false` and `getvar:otu_status` answers `false`, both before and
after staging a certificate and an unlock code. Setting the buffers does not change state.

## The chain

From the disassembly of the cross-check at `0x44e14988`:

1. The certificate buffer is 592 bytes (`0x250`). Its first 336 bytes (`0x150`) are signed
   content, the remaining 256 bytes are an RSA-2048 signature over it.
2. Inside the signed content: an opaque 32-byte field at `0x00` that is never read, a length at
   `0x20`, and a DER public key at `0x24`.
3. That signature is verified against a **fixed key embedded in `uboot.img`** at `0x44ea7450`,
   294 bytes of DER SubjectPublicKeyInfo, RSA-2048, `e=65537`. The getter at `0x44e44aa8`
   returns the pointer and length `0x127`.
4. Only then does the certificate's own key at `0x24` get used, to verify the 256-byte unlock
   code.
5. The message that gets signed is derived from the eFuse device identifier
   (`0x44e44960`, indices `0xc`/`0xd`, formatted `"%08x%08x%08x"`), so a certificate is bound to
   one unit.

Step 3 is the wall. A self-signed certificate fails at the anchor, before its key is ever used.

## The anchor key is not shared

The key at `0x44ea7450` does not appear anywhere else in the OTA tree. A byte-exact search
across the images returns six files, all of them U-Boot:

- `uboot-payload.bin`
- `full6562/uboot.img`
- `full8349/uboot.img`
- `dump8349/uboot.img`
- `dump8349/uboot-corrupto.img`
- `dump8349/uboot-hashok.img`

It is not the preloader's FIT key and not a shared platform key we could source from a
neighbouring device. It exists to anchor this chain.

## Two dead ends worth recording

- The key *allowlist* for `cert+0x24` is compiled out: `0x44e146e4` is `mov w0, #-1; ret`, and
  the `cbz` that follows never enters the comparison at `0x44e14ad4`. Removing an allowlist
  does not remove an anchor.
- The alternative verification path at `0x44e1510c` (second fixed key at `0x44ea78d0`) cannot
  complete in this build: it passes `w5 = 0` to `0x44e14f5c`, and `0x44e14fd4: cbnz w5` rejects
  the call.

## What is left

The lock state itself is a single byte in IDME/seccfg, field `0x10`, read via `0x44e17a54`.
`get_lock_state` at `0x44e44640` sets `w0 = 1` unconditionally on its error path, so an
unreadable IDME means "locked". The write side is behind `oem amzn idme` (`0x44e40ae0`), which
answers `restricted command` on a locked unit — the same check we would need to bypass in order
to write the byte that turns the check off. That is circular, and it is a policy wall rather
than a cryptographic one, so it is the only remaining place where a single byte would matter.

Every other route converges on the same conclusion:

- Bootrom: not exposed on this hardware (255 enumerations, `0E8D:0003` never appeared).
- Preloader: accepts the transfer, verifies an RSA signature over the FIT (`docs/09`).
- U-Boot unlock: anchored to a key we do not have.
- U-Boot modification: U-Boot itself is inside the signed FIT the preloader checks.

That leaves physical NAND access on a sacrificial unit, which is Track D in
`docs/06-roadmap.md`.
