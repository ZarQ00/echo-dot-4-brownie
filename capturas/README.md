# Captures

Raw output from the UART probe rig, unedited except for identifier removal. Filenames are
`dot-YYYYMMDD-HHMMSS.{bin,log}` in UTC.

- `.bin` — the parser's structured summary (pad classification, windows, byte counts).
- `.log` — the per-window trace: `[time] [adc] min..max mV flancos= bytes= ascii= err=`.

Reading them:

- `flancos=0 bytes=0` over a long window means the line is not carrying data. That is a
  result, not a failure — it tells us the pad is not the console.
- `EMPUJADA ABAJO` (held low) with zero edges is a strap or an idle function, not UART.
- `INTERMEDIO: driver debil o ruido` means the pull-up/pull-down test saw a weak driver;
  a clean UART line should idle high consistently.

The later captures are mostly "nothing on these pads at these bauds". We keep them because
negative results stop the next person repeating the work.

## Before adding a capture

Remove MAC addresses, device serials and anything that identifies a specific unit. See
`docs/07-publishing-policy.md`.
