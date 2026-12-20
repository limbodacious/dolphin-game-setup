---
name: dolphin-game
description: Set up one Dolphin (GameCube/Wii emulator) game: controller profile plus game settings file. Triggers /dolphin-game, "set up <game> in Dolphin", "controls for <game> on Dolphin". Writes a working game file and pad profile, checks them, lists cheats and patches without applying any.
---

# Dolphin game setup

**Repo (the one source for the script and the list):** the folder holding this skill's parent repo. Call it REPO.
**Dolphin folder (DOL):** the portable Dolphin folder (`--dol`, env `DOLPHIN_DIR`, or a folder named `dolphin` next to REPO). Set your PC, pad and speed-versus-looks choice in `MY-DOLPHIN-SETTINGS.md`.
Read `REPO\README.md` and `REPO\MY-DOLPHIN-SETTINGS.md` first (the user's global settings, so you only write what differs).

## Rules

- Never edit `DOL\Sys` (shipped files). Ours go in `DOL\User\GameSettings` and `DOL\User\Config\Profiles\...`.
- Work in REPO (`GameSettings\<ID>.ini`, `Profiles\Wiimote\<name>.ini`), then copy to DOL with `python -I REPO\scripts\dolphin_settings.py install` (it backs up what it replaces).
- Dolphin loads `S.ini`, `SOM.ini`, `SOME01.ini`, `SOME01r<rev>.ini`; later wins. Name our file with the full ID.
- A right key in a wrong section does nothing and shows no error. Use `REPO\ALL-SETTINGS.ini` (every setting, section, default) to pick section and key. Never guess.
- Dolphin deletes comments from a user game file when the GUI saves it, so notes go in `MY-DOLPHIN-SETTINGS.md`, not the game file.
- Apply no cheat, AR code, Gecko code or patch until the user says yes to that one by name.
- Never copy wiki settings blindly. Each override of a shipped value needs a cited reason.

## Steps

1. **ID.** Get the game ID from its Dolphin wiki page (`https://wiki.dolphin-emu.org/index.php?title=<game>`). Ask the region only if it is unclear. If a game file for the ID already exists in DOL or REPO, back it up first (copy to `REPO\GameSettings\old\`, git-ignored is fine).
2. **Shipped file.** Read `DOL\Sys\GameSettings\<ID>.ini` (and the `S`/`SOM` prefix files if present). Keep its values.
3. **Research.** Fetch one URL yourself first, then a web-fetch agent on the wiki page, plus one or two searches: controls, known problems, recommended settings. Cite what each setting came from. Say what you could not confirm.
4. **Profile.** Write `REPO\Profiles\Wiimote\<name>.ini` (or `GCPad`). Start from `rhf-sideways.ini` for sideways Wiimote games (`Options/Sideways Wiimote = True` also rotates the D-pad). Pointer, shake and Nunchuk games each get a short mapping table in the reply: Wii action, pad button, why.
5. **Game file.** `REPO\GameSettings\<ID>.ini` with `[Controls] WiimoteProfile1 = <name>` (file name without `.ini`) and only lines that differ from the user's global settings. Run `install`.
6. **Check.** `python -I REPO\scripts\dolphin_settings.py check <ID>`. For a profile, write both `[Controls] XProfile1` and `[Wiimote.Controls]` (or `[GCPad.Controls]`) lines; check says ADD LINE if one is missing. Fix every ADD LINE, WRONG SECTION, UNKNOWN KEY, BAD VALUE and MISSING PROFILE. "overrides shipped" lines need a cited reason or must go.
7. **Codes.** List cheats, AR codes, Gecko codes and patches: name, what it does, source, region and revision. Apply none.
8. **Commit** (optional): in REPO, add the game file, profile and note changes.

## Reply to the user

- Buttons in plain words: "A on the pad = A on the Wiimote".
- What changed (file names, one line each).
- What is untested.
- One thing to test first, with the first scene to try.

## Other commands

- `python -I REPO\scripts\dolphin_settings.py build` rebuilds `ALL-SETTINGS.ini` from Dolphin's source at tag 2609b. Run after a Dolphin update, with `--tag <new tag>`.
- Dolphin update: ask first. Then rebuild the list and re-run `check` on every game file.
