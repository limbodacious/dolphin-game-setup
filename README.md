# Dolphin game setup

Makes Wii and GameCube games in the Dolphin emulator play with any gamepad, or with keyboard and mouse, with no button setup. Up to four pads; plug one in at any time, even mid-game. Windows only.

## Set it up (once)

1. **Get Python.** Download it from [python.org/downloads](https://www.python.org/downloads/), run the installer and click **Install Now**.
2. **Get Dolphin.** Download Dolphin for Windows from [dolphin-emu.org/download](https://dolphin-emu.org/download/) (tested with version 2609b) and unzip it into a folder named `dolphin`. Inside that folder, next to `Dolphin.exe`, make an empty file named `portable.txt`: right-click > New > Text Document, and name it `portable` (Windows adds the `.txt` itself). It keeps Dolphin's settings and saves in that folder.
3. **Get this folder.** On [this page on GitHub](https://github.com/limbodacious/dolphin-game-setup), click the green **Code** button, then **Download ZIP**. Unzip it next to the `dolphin` folder and name it `dolphin-game-setup` (GitHub calls it `dolphin-game-setup-main`), so you have:
   ```
   dolphin\              (Dolphin.exe is in here)
   dolphin-game-setup\   (Install.bat is in here)
   ```
4. **Close Dolphin, then double-click `Install.bat`.** It ends with "Done". Your old Dolphin settings are kept in `dolphin\User\Backup-dolphin-game-setup`.
5. **Play.** Open `Dolphin.exe`, click **Config > Paths > Add**, choose the folder with your games, and double-click a game.

Got a new kind of controller? Double-click `Install.bat` again (Dolphin closed).

## Controls

Every Wii game uses these unless it says otherwise below.

| Wii Remote | Gamepad | Keyboard and mouse (player 1) |
|---|---|---|
| A | bottom face button (Xbox A, PlayStation ✕); on a Switch pad, the button labelled A | left click |
| B | right trigger, or the right face button (Switch pad: the button labelled B) | right click |
| Pointer | right stick; on a pad with motion sensors also tilt the pad | mouse |
| 1, 2 | left, top face buttons (Switch pad: X, Y) | 1, 2 |
| +, -, HOME | Start, Back, Guide (Home) | E, Q, Enter |
| Shake the remote | right shoulder button | middle click |
| D-pad | D-pad | arrow keys |
| Nunchuk stick | left stick | W A S D |
| Nunchuk C, Z | left shoulder, left trigger | Left Ctrl, Left Shift |

GameCube games on the keyboard: WASD = stick, arrow keys = C-stick, J = A, K = B, U = X, I = Y, Space = Z, Enter = Start, Q = L, E = R.

**The pointer:**
- It shows up when you move or click the right stick, or move the mouse.
- Let go of the right stick and the pointer goes back to the middle.
- Pads with motion sensors (PlayStation, Switch): tilt the pad to move the pointer from there. Click the right stick to put it back in the middle; pushing the stick also starts it from the middle again.

## If something is wrong

- **No pointer:** move or click the right stick, or move the mouse.
- **Pointer off-centre:** click the right stick (press it down).
- **`Install.bat` says "close Dolphin first":** close Dolphin and double-click it again.
- **"Python is not installed":** do step 1, then double-click `Install.bat` again.
- **The wrong player moves after you unplug a pad:** restart the game.
- **A Wii game finds no remote:** in Dolphin, Controllers > "Emulate the Wii's Bluetooth adapter", and Wii Remote 1 = Emulated Wii Remote.
- **Undo everything:** copy the files from `dolphin\User\Backup-dolphin-game-setup` back, or delete `dolphin\User\Config` for Dolphin's own defaults.

## Games with their own setup

- **Rhythm Heaven Fever:** press A and B at the same moment on the title screen. Keyboard: J and K also work as A and B.
- **Super Mario Galaxy:** the controls above.

Every other game uses the controls above and Dolphin's own settings.

## Optional: let an AI assistant set up a new game

If you use Claude Code: copy `skill/dolphin-game/` into `.claude/skills/` in your user folder and write this folder's path where the skill says REPO. Then "set up <game> in Dolphin" finds the best settings for that game on your PC and test-plays it. Replace `MY-DOLPHIN-SETTINGS.md` with your own global settings first; it describes another PC.

## Details, for tinkerers

### Set up a new game by hand

Other games already work with the default buttons. For the best speed on your PC: `python scripts/specs.py <game ID>`. The ID is in Dolphin under right-click the game > Properties > Info, for example `SOME01`. Put its lines in `GameSettings/<game ID>.ini`, run `Install.bat` again, then `python scripts/dolphin_settings.py check <game ID>`. It should say 0 problems.

### Repo layout

| Path | What it is |
|---|---|
| `Install.bat` | Double-click: runs `dolphin_settings.py install` |
| `scripts/dolphin_settings.py` | `build` makes `ALL-SETTINGS.ini` from Dolphin's source. `verify` proves the list has no gaps (every setting, default, option, description and range, and every key in all 1,883 shipped game files). `check <ID>` finds mistakes in a game file and its controller profiles. `install` copies game files and controller layouts into DOL and backs up what it replaces |
| `scripts/specs.py` | Reads CPU, graphics, memory and screen. `specs.py <ID>` prints the best settings for that game on this PC, with a reason for each |
| `scripts/pads.py` | Gives every connected pad a player slot. `list` shows who gets what, `apply` writes it, `play` writes it and starts Dolphin |
| `scripts/gametest.py` | Plays a game by itself with pretend pads in a throwaway copy of the settings; reports speed and takes screenshots |
| `scripts/setting_info.txt` | Plain-words description and range of every setting, each marked: from Dolphin's menu, from its source, or unverified |
| `scripts/profile_check.py`, `setting_info.py`, `virtual_pad.py` | Helpers for the scripts above |
| `tests/test_all.py` | Planted mistakes the checker must catch, pad assignment, advice. Run after every change |
| `ALL-SETTINGS.ini` | Every game-file setting, commented out, with default, description, allowed values and how many shipped files use it |
| `GameSettings/` | Our game files. The repo is the source; `install` copies them |
| `Layouts/Keyboard/` | Keys for player 1 when no pad is plugged in; same names as the layouts (`Wiimote.ini` is the default, `<layout name>.ini` is for one game) |
| `Layouts/Wiimote/`, `Layouts/GCPad/` | Button layouts by position on the pad. `default.ini` is for every game without its own; `<name>.ini` becomes the profiles `<name>-p1` to `<name>-p4` |
| `SCREENSHOTS.md` | The screenshots from setup day, written out |
| `MY-DOLPHIN-SETTINGS.md` | My global settings from the screenshots, and the speed list |
| `skill/dolphin-game/SKILL.md` | Claude Code skill: set up one game (copy it to `.claude/skills/dolphin-game/`) |

The paths below are inside DOL.

Dolphin 2609b, the GameCube and Wii emulator, installed 2026-12-20 from the official site. Start it with `Dolphin.exe`.

### What is where

| Path | What it is |
|---|---|
| `Dolphin.exe` | The emulator |
| `portable.txt` | Empty file. Keeps all settings and saves in `User`. Don't delete it |
| `User\GameSettings\<game ID>.ini` | Settings for one game. Loads by itself when that game starts |
| `User\Config\Profiles\Wiimote` and `GCPad` | Saved controller layouts |
| `Sys\GameSettings` | Dolphin's own fixes per game. Read only: updates overwrite it |
| `DolphinTool.exe` | Command-line helper (convert or check game files). Not needed to play |
| `COPYING` | The license |

### Controllers

`Install.bat` runs `python scripts/pads.py apply` (Dolphin must be closed). After that, up to four pads work in any game, also when plugged in while the game runs.

- **Why Wii games used to need a restart:** Dolphin reads "is there a Wii Remote here?" only when a game starts. So all four remotes and all four GameCube ports are on from the start, and an empty player slot already listens to the next pads that could appear.
- **Run `apply` again** when you get a new kind of pad. Plug in one unknown pad at a time so its name can be learned.
- **Xbox-type pads** (many third-party pads count as these) use XInput. **PlayStation and Switch pads** use SDL names. Tested here: two real Xbox-type pads are recognised, and pretend pads play. PlayStation and Switch pads are covered by automated tests only, not by a real pad.
- **Side effect:** a game sees four players connected even when fewer are playing. Dolphin announces that on screen ("Wii Remote N connected", then the game disconnects the ones it does not use). Dolphin can only hide all on-screen messages, not these alone, so `pads.py apply` turns them all off (`[Interface] OnScreenDisplayMessages = False`).
- **Pointer:** hidden until its player clicks the right stick (press it down), clicks the mouse, or moves the stick, then it stays. On pads with a gyro (PlayStation, Switch) tilting the pad moves the pointer too. The gyro is held centred (`IMUIR/Recenter`) while the pointer is hidden, while the right stick is pushed and on a stick click: Dolphin adds the gyro's angle to the stick's, so a pad held tilted in the hands would otherwise point above the TV, out of the stick's reach, and after a tilt the stick's rest point would no longer be the centre. Tested 2026-12-20 with a pretend gyro pad tilted 40 degrees, in Rhythm Heaven's level select and Galaxy's file select. Xbox-type pads have no gyro: the right stick moves the pointer.
- **Keyboard and mouse (player 1, always on, with or without a pad):** same as Dolphin's own built-in keyboard default. Wii: mouse = pointer, left click = A, right click = B, middle click = shake, WASD = Nunchuk stick, arrow keys = D-pad, 1 = 1, 2 = 2, Q = -, E = +, Enter = Home, Left Ctrl = C, Left Shift = Z. GameCube: WASD = main stick, arrow keys = C-stick, J = A, K = B, U = X, I = Y, Space = Z, Enter = Start, Q = L, E = R, 1/2/3/4 = D-pad. Files: `Layouts/Keyboard/` (`<layout name>.ini` is used for that game only; Rhythm Heaven Fever takes left/right click or J/K). Always on because the settings are written when `pads.py` runs, not when Dolphin starts. Because the mouse points in absolute mode, player 1's pad stick also moves the pointer by position, with a 25% dead zone; players 2 to 4 use the relative stick pointer. Player 1 switches by itself between mouse mode (the mouse moved or clicked: the mouse alone places the pointer and the gyro is held centred) and pad mode (the right stick moved or clicked: stick and gyro only, so a right-stick click puts the pointer in the centre). In absolute mode Dolphin's own recentre does nothing (`Cursor.cpp`), hence the switch.
- **Pointer range:** `IR/Total Yaw = 19.3`, `IR/Total Pitch = 19.4` instead of Dolphin's 25 and 20. Measured 2026-12-20 in Rhythm Heaven's HOME menu: with 25/20 the pointer went 1.30x too far sideways, so the mouse at the window edge put it off the screen; now the stick at 33/50/67% lands within 2 px of where it should.
- **Worn sticks:** the layouts ignore small stick movement (`Dead Zone`). Without it, a stick resting at 0.15 pushed the pointer off the screen.
- A pad unplugged mid-game can make Dolphin renumber Xbox-type pads. If the wrong player moves, restart the game.

Default Wii layout, remote pointed at the TV plus Nunchuk:

| On the pad | Wii |
|---|---|
| Bottom face button | A |
| Right trigger or right face button | B |
| Left, top face button | 1, 2 |
| Right stick (click it to center) | pointer |
| Right shoulder | shake the remote |
| Left stick | Nunchuk stick (click it to shake the Nunchuk) |
| Left shoulder, left trigger | C, Z |
| Start, Back, Guide | +, -, HOME |

### Controller profiles in a game file

The `[Controls]` lines load the buttons. The same lines under `[Wiimote.Controls]` only pass on whether there is a Wii Remote. Write both, for all four players: naming player 1 only leaves players 2 to 4 without buttons.

### Wii games

Controllers > "Emulate the Wii's Bluetooth adapter", and Wii Remote 1 = Emulated Wii Remote. Passthrough gives the "Could not find any usable Bluetooth USB adapter" error.

### Rhythm Heaven Fever (USA, SOME01)

Profiles `rhf-p1` to `-p4` (from `Layouts/Wiimote/rhf.ini`), loaded by `User\GameSettings\SOME01.ini`: the default buttons with the remote held upright and no Nunchuk. The title screen only reacts when A and B are pressed at the same moment. Keyboard: J and K also work as A and B.

Upright, not sideways: the game's own title screen shows the remote held upright and pointed at the TV ([Gamicus](https://gamicus.fandom.com/wiki/Rhythm_Heaven_Fever)). The old sideways layout turned a gyro pad's real tilt into a sideways lean, and the game then hid the pointer: with the pad tilted 40 degrees (as in the hands) neither the stick nor a stick click showed it, laying the pad flat did (tested 2026-12-20).

`SOME01.ini` leaves `EFBToTextureEnable` at Dolphin's shipped False. The wiki says Micro-Row and Shrimp Shuffle freeze or glitch with it on. Their speed is not measured yet (they unlock late). The first rhythm game, Hole in One, runs at 100% on an [removed] with [removed].

### Super Mario Galaxy (USA, RMGE01)

Default Wii layout. Dual core on: file select went from about 50% to 55-80% speed, the title screen runs at 86-95%. Not full speed on an [removed].

### Settings for one game

- Right-click the game > Properties > Game Config. The boxes and the file are the same thing. **Bold = this game overrides the global setting**, so bold is the proof a line loaded.
- A setting in the wrong section does nothing and shows no error.
- `WASAPI (Exclusive Mode)` is the exact name of that audio option. HLE is the fast sound mode; keep it.
- Best settings depend on the PC and the game: run `python scripts/specs.py <ID>`.
