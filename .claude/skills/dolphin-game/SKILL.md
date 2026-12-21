---
name: dolphin-game
description: 'Set up one GameCube or Wii game in Dolphin on this PC. Compare original and modern controller layouts across ports and rereleases, check per-game settings, and list optional cheats and patches without applying them. Use for Dolphin game setup, control mapping, or profile review.'
---

# Dolphin plug and play: add a game

**Repo (REPO):** the dolphin-plug-and-play folder, the one holding `Install.bat` (older copies are named dolphin-game-setup). This skill ships in `REPO\.claude\skills\dolphin-game\`, so when you run it from there, REPO is three folders up. If the skill was copied somewhere else (for example to `%USERPROFILE%\.claude\skills\dolphin-game\` to use it from any folder), use the folder in the `DOLPHIN_GAME_SETUP` environment variable; if that isn't set, ask the user where they unzipped dolphin-game-setup. Every script below lives in REPO. If `python` isn't found, use `REPO\.cache\python\python.exe` (the private copy `Install.bat` downloads).
**Dolphin folder (DOL):** the portable Dolphin folder (`--dol`, env `DOLPHIN_DIR`, `REPO\Dolphin` made by `Install.bat`, or a folder named `dolphin` next to REPO). The PC is read by `specs.py`, the controllers by `pads.py`; never assume either.
Read `REPO\README.md` and `REPO\games\README.md` first. If the user keeps notes on their global Dolphin settings, read those too, so you only write what differs.

## Rules

- Never edit `DOL\Sys` (shipped files). Ours go in `DOL\User\GameSettings` and `DOL\User\Config\Profiles\...`.
- Work in REPO: each game is one add-on folder, `REPO\games\<game-name>-<ID>\` (name first, ID last, e.g. `super-mario-galaxy-RMGE01`) (format in `REPO\games\README.md`; start from a copy of `_template`). Then copy to DOL with `python -I REPO\scripts\dolphin_settings.py install` (Dolphin closed; it backs up what it replaces). Never edit the game files or profiles in DOL by hand: the next install replaces them.
- An add-on's `README.md` is for players: header block, one or two sentences on what changes, a controls table ("To do this | On a controller | On the keyboard and mouse"). Name buttons by position as the main README does (bottom button, right trigger), and say "controller", not "pad". Research, measurements and reasons go in your reply or the user's notes, never in that README.
- Dolphin loads `S.ini`, `SOM.ini`, `SOME01.ini`, `SOME01r<rev>.ini`; later wins. Name our file with the full ID.
- A right key in a wrong section does nothing and shows no error. Use `REPO\ALL-SETTINGS.ini` (every setting, section, default) to pick section and key. Never guess.
- Dolphin deletes comments from a user game file when the GUI saves it, so notes go in your reply or the user's own notes, not the game file.
- Apply no cheat, AR code, Gecko code or patch until the user says yes to that one by name.
- Never copy wiki settings blindly. Each override of a shipped value needs a cited reason.

## Steps

1. **ID.** Get the game ID from its Dolphin wiki page (`https://wiki.dolphin-emu.org/index.php?title=<game>`). Ask the region only if it is unclear. If an add-on for the ID already exists in `REPO\games`, back it up first (copy it to `REPO\.cache\old\`, git-ignored).
2. **Shipped file.** Read `DOL\Sys\GameSettings\<ID>.ini` (and the `S`/`SOM` prefix files if present). Keep its values.
3. **Research.** Fetch one URL yourself first, then a web-fetch agent on the wiki page, then research original controls, known problems and recommended settings. Cite the source for each change. Say what you could not confirm.

   **Later releases and modern controls.** Before picking a layout, search for later ports, rereleases, remasters, compilations and control updates, including releases under different names. Check the release history even if the original layout works. Look up each relevant edition separately, including multiple editions on one platform. For example, Galaxy appears in both 3D All-Stars and the later Galaxy + Galaxy 2 bundle on Switch. Check modern controller schemes even if no official port exists, labeling community layouts as such.

   Open and cite manuals, publisher support pages or in-game diagrams where available. Use reliable control tables to fill gaps. Compare actions across the original, modern editions and current generated bindings on the target controller. Check button labels versus physical positions, alternate buttons, camera, pointer and recentering, motion or touch replacements, menus, special stages and multiplayer roles. Identify what Dolphin can reproduce, conflicts with user preferences and changes that require game logic. Preserve explicit preferences and other games' controls. If a modern scheme improves play, propose a game-specific profile and its INI references before assuming the default is sufficient. Honor proposal-only requests throughout, including skipping installation and commits.
4. **Specs.** `python -I REPO\scripts\specs.py <ID>` reads CPU, graphics, memory and screen and prints the settings for this game with reasons. If it can't read a part, ask the user for it. Use its lines, plus what step 3 found with a source. Rhythm games also get `[DSP] Backend = WASAPI (Exclusive Mode)` (short sound delay).
5. **Layout.** Use the comparison above to decide whether the game needs its own profile. The default layout (remote pointed at the TV plus Nunchuk; GameCube controller) works in most games without a profile. Write `controller.ini` in the add-on folder only when the game needs another one (copy `REPO\Layouts\Wiimote\default.ini` or `GCPad\default.ini`); player 1's keys go in `keyboard.ini` (copy `REPO\Layouts\Keyboard\<Wiimote|GCPad>.ini`). Check how the game's own screens show the remote held. No Nunchuk: copy `REPO\games\rhythm-heaven-fever-SOME01\controller.ini`. Sideways (only when the game shows it so): copy that file, add `Options/Sideways Wiimote = True` and turn the D-pad (`D-Pad/Up = Pad E`, Down `Pad W`, Left `Pad N`, Right `Pad S`). Never sideways for a game held upright: with a gyro controller it turns its tilt into a sideways lean and the game hides the pointer (Rhythm Heaven, 2026-12-20). Name buttons by position (`Button A` = bottom). Give pointer sticks `IR/Dead Zone = 25`.
6. **Game file.** `settings.ini` in the add-on folder: only lines that differ from the user's global settings. Never write `[Controls]` lines: install generates them for players 1 to 4 when `controller.ini` exists. Fill in the README header (`id`, `name`, `console`, `region`) and run `python -I REPO\scripts\games.py list` until it shows the add-on with no mistakes. Then run `install` and `python -I REPO\scripts\dolphin_settings.py check <ID>`; fix every problem it prints. "overrides shipped" lines need a cited reason or must go.
7. **Test it yourself.** `python -I REPO\scripts\gametest.py <ID> --pads "1,2" --out <scratch folder> --steps "wait 35; tap 1 Button A + Button B; wait 10; shot"`. Check screenshots for the changed actions in gameplay as well as menus, including any conflicting inputs or motion-dependent stages. Report untested cases. Write the measured speed down. Under 95%: try the specs list one line at a time and keep a line only if it measures better. It uses copies, so saves stay untouched.
8. **Codes.** List cheats, AR codes, Gecko codes and patches: name, what it does, source, region and revision. Apply none.
9. **Commit** (optional): in REPO, add the add-on folder.

## Reply to the user

- Name later editions checked and cite their controls. Explain what to adopt, what to keep and why. If none were verified, say what was searched and what remains uncertain.
- Buttons in plain words: "bottom button on the controller = A on the Wii Remote".
- What changed (file names, one line each).
- Measured speed, and what is untested.
- One thing to test first, with the first scene to try.

## Other commands

- `python -I REPO\scripts\dolphin_settings.py build` rebuilds `ALL-SETTINGS.ini` from Dolphin's source at tag 2609b. Run after a Dolphin update, with `--tag <new tag>` (`check` warns when the version differs).
- `python -I REPO\scripts\pads.py list` shows which controller is which player. The controller helper (`pads.py watch`, started at login by `Install.bat`) assigns players while Dolphin runs; its log is `DOL\User\Logs\dolphin-game-setup-helper.log`.
- `python REPO\tests\test_all.py` after any change to a script.
- Dolphin update: ask first. Then rebuild the list, run `verify`, and re-run `check` on every game file.
