---
name: dolphin-game
description: 'Set up one GameCube or Wii game in Dolphin on this PC. Compare original and modern controller layouts across ports and rereleases, check per-game settings, and list optional cheats and patches without applying them. Use for Dolphin game setup, control mapping, or profile review.'
---

# Dolphin game setup

**Repo (the one source for the script and the list):** the folder holding this skill's parent repo. Call it REPO.
**Dolphin folder (DOL):** the portable Dolphin folder (`--dol`, env `DOLPHIN_DIR`, or a folder named `dolphin` next to REPO). The PC is read by `specs.py`, the pads by `pads.py`; never assume either.
Read `REPO\README.md` and `REPO\MY-DOLPHIN-SETTINGS.md` first (the user's global settings, so you only write what differs).

## Rules

- Never edit `DOL\Sys` (shipped files). Ours go in `DOL\User\GameSettings` and `DOL\User\Config\Profiles\...`.
- Work in REPO (`GameSettings\<ID>.ini`, `Layouts\<Wiimote|GCPad>\<name>.ini`), then copy to DOL with `python -I REPO\scripts\dolphin_settings.py install` (Dolphin closed; it backs up what it replaces). Never edit the profiles in DOL by hand: the next install replaces them.
- Dolphin loads `S.ini`, `SOM.ini`, `SOME01.ini`, `SOME01r<rev>.ini`; later wins. Name our file with the full ID.
- A right key in a wrong section does nothing and shows no error. Use `REPO\ALL-SETTINGS.ini` (every setting, section, default) to pick section and key. Never guess.
- Dolphin deletes comments from a user game file when the GUI saves it, so notes go in `MY-DOLPHIN-SETTINGS.md`, not the game file.
- Apply no cheat, AR code, Gecko code or patch until the user says yes to that one by name.
- Never copy wiki settings blindly. Each override of a shipped value needs a cited reason.

## Steps

1. **ID.** Get the game ID from its Dolphin wiki page (`https://wiki.dolphin-emu.org/index.php?title=<game>`). Ask the region only if it is unclear. If a game file for the ID already exists in DOL or REPO, back it up first (copy to `REPO\GameSettings\old\`, git-ignored is fine).
2. **Shipped file.** Read `DOL\Sys\GameSettings\<ID>.ini` (and the `S`/`SOM` prefix files if present). Keep its values.
3. **Research.** Fetch one URL yourself first, then a web-fetch agent on the wiki page, then research original controls, known problems and recommended settings. Cite the source for each change. Say what you could not confirm.

   **Later releases and modern controls.** Before picking a layout, search for later ports, rereleases, remasters, compilations and control updates, including releases under different names. Check the release history even if the original layout works. Look up each relevant edition separately, including multiple editions on one platform. For example, Galaxy appears in both 3D All-Stars and the later Galaxy + Galaxy 2 bundle on Switch. Check modern controller schemes even if no official port exists, labeling community layouts as such.

   Open and cite manuals, publisher support pages or in-game diagrams where available. Use reliable control tables to fill gaps. Compare actions across the original, modern editions and current generated bindings on the target pad. Check button labels versus physical positions, alternate buttons, camera, pointer and recentering, motion or touch replacements, menus, special stages and multiplayer roles. Identify what Dolphin can reproduce, conflicts with user preferences and changes that require game logic. Preserve explicit preferences and other games' controls. If a modern scheme improves play, propose a game-specific profile and its INI references before assuming the default is sufficient. Honor proposal-only requests throughout, including skipping installation and commits.
4. **Specs.** `python -I REPO\scripts\specs.py <ID>` reads CPU, graphics, memory and screen and prints the settings for this game with reasons. If it can't read a part, ask the user for it. Use its lines, plus what step 3 found with a source. Rhythm games also get `[DSP] Backend = WASAPI (Exclusive Mode)` (short sound delay).
5. **Layout.** Use the comparison above to decide whether the game needs its own profile. The default layout (remote pointed at the TV plus Nunchuk; GameCube pad) works in most games without a profile. Write `REPO\Layouts\Wiimote\<name>.ini` (or `GCPad`) only when the game needs another one. Check how the game's own screens show the remote held. No Nunchuk: copy `rhf.ini`. Sideways (only when the game shows it so): copy `rhf.ini`, add `Options/Sideways Wiimote = True` and turn the D-pad (`D-Pad/Up = Pad E`, Down `Pad W`, Left `Pad N`, Right `Pad S`). Never sideways for a game held upright: with a gyro pad it turns the pad's tilt into a sideways lean and the game hides the pointer (Rhythm Heaven, 2026-12-20). Name buttons by position (`Button A` = bottom). Give pointer sticks `IR/Dead Zone = 25`.
6. **Game file.** `REPO\GameSettings\<ID>.ini`: only lines that differ from the user's global settings. With an own layout, write `WiimoteProfile1` to `4 = <name>-p1` to `-p4` (GameCube: `PadProfile1` to `4`) under both `[Controls]` and `[Wiimote.Controls]` (GameCube: `[GCPad.Controls]`). Then run `install` and `python -I REPO\scripts\dolphin_settings.py check <ID>`; fix every problem it prints. "overrides shipped" lines need a cited reason or must go.
7. **Test it yourself.** `python -I REPO\scripts\gametest.py <ID> --pads "1,2" --out <scratch folder> --steps "wait 35; tap 1 Button A + Button B; wait 10; shot"`. Check screenshots for the changed actions in gameplay as well as menus, including any conflicting inputs or motion-dependent stages. Report untested cases. Write the measured speed down. Under 95%: try the specs list one line at a time and keep a line only if it measures better. It uses copies, so saves stay untouched.
8. **Codes.** List cheats, AR codes, Gecko codes and patches: name, what it does, source, region and revision. Apply none.
9. **Commit** (optional): in REPO, add the game file, layout and note changes.

## Reply to the user

- Name later editions checked and cite their controls. Explain what to adopt, what to keep and why. If none were verified, say what was searched and what remains uncertain.
- Buttons in plain words: "A on the pad = A on the Wiimote".
- What changed (file names, one line each).
- Measured speed, and what is untested.
- One thing to test first, with the first scene to try.

## Other commands

- `python -I REPO\scripts\dolphin_settings.py build` rebuilds `ALL-SETTINGS.ini` from Dolphin's source at tag 2609b. Run after a Dolphin update, with `--tag <new tag>` (`check` warns when the version differs).
- `python -I REPO\scripts\pads.py list` shows which pad is which player; `apply` after getting a new kind of pad.
- `python REPO\tests\test_all.py` after any change to a script.
- Dolphin update: ask first. Then rebuild the list, run `verify`, and re-run `check` on every game file.
