# Contributing

Thanks for looking at the same wall we are. A few things make contributions actually useful.

## Before you open an issue

- Search open and closed issues. The Dot 4 question attracts duplicates, and duplicates push
  the useful thread down.
- State your **build number** (`8349` here), your model number (`B7W64E` / `AEOBN`) and
  whether the unit is stock or already modified.
- Do not paste Amazon firmware or keys. See `docs/07-publishing-policy.md`.

## What we need most

1. **Boot logs.** UART capture from the pads in `docs/03-hardware-access.md`, from power-on
   to the first prompt. Even "nothing comes out" is a result worth reporting — say which pads,
   which baud rates, and how you probed.
2. **`lsusb` at every boot state.** Cold, action button held, both buttons held, USB attached
   before power. We are hunting for a MediaTek bootrom ID.
3. **Board photos.** Both sides, macro, labels and serials obscured.
4. **Independent verification.** Reproduce the firmware diff and tell us where it is wrong.

## Pull requests

- One topic per PR, matching the `docs/` layout.
- Say what you measured and how. "It should work" is not a result.
- Keep binaries out. If a finding needs an image, describe how to obtain it and give hashes.

## Style

- Documentation in English, plain Markdown, no emoji in headings.
- Claims that are unverified go in a section called **Unknowns**, not in the findings.

## Conduct

Be technical, be blunt, be kind. Nobody here owes anyone a working exploit.
