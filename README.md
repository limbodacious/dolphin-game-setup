# Dolphin game setup

Play Wii and GameCube games on Windows with up to four gamepads. Player one can also use the keyboard and mouse, even with a pad connected.

**New Wii controls** &mdash; Click the right stick to hide or show your pointer. Press **R** to recenter it. In Super Mario Galaxy, press **X** or **Y** to spin. [Try the controls without installing](#try-the-controls-without-installing).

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
| Reset pointer | right shoulder (R) | move mouse to center |
| Shake the remote | hold R and click left stick, or X or Y alone in Galaxy | middle click |
| D-pad | D-pad | arrow keys |
| Nunchuk stick | left stick | W A S D |
| Nunchuk C, Z | left shoulder, left trigger | Left Ctrl, Left Shift |

GameCube games on the keyboard: WASD = stick, arrow keys = C-stick, J = A, K = B, U = X, I = Y, Space = Z, Enter = Start, Q = L, E = R.

### Wii pointer controls

Each player starts with a hidden pointer. Move the right stick deliberately to bring it up. On a motion controller, tilt to fine-tune your aim.

| What you want | What to do |
|---|---|
| Hide the pointer | Click the right stick once. Stick movement and tilt leave it hidden. |
| Show it again | Click the right stick again. The pointer starts in the middle. Release the stick before aiming. |
| Correct drift | Press the right shoulder button (R). This centers the pointer and resets the tilt offset without changing visibility. |
| Switch to the mouse | Move the mouse or click. After deliberately hiding the pointer, click to resume mouse control. A click also presses Wii A or B. |
| Switch back to the pad | Move the right stick or press R. |

### Try the controls without installing

With Dolphin closed, double-click a launcher. It looks for the US game in the game folders already configured in Dolphin.

| Launcher | What to try first | Optional test save folder |
|---|---|---|
| [Test-Galaxy.bat](Test-Galaxy.bat) | Press A and B together at the title screen. Aim at a file, let go, then press R. | `.cache/galaxy-import` |
| [Test-Rhythm-Heaven.bat](Test-Rhythm-Heaven.bat) | Press A and B together or use J and K. Try hiding and showing the pointer at level select. | `.cache/rhythm-import` |

Both launchers offer the same choice.

| Mode | Launcher input | Right stick behavior |
|---|---|---|
| Travel (default) | Enter | Push farther to move faster. Release to stop at the current spot. |
| Position | P then Enter | Stick position determines where you aim. Release to return to center. |

Each launch creates a separate folder under `.cache/runs`. If the optional folder contains an extracted test save, the launcher copies it into the new run. Otherwise the game starts with an empty save. Progress stays in that run. Your regular Dolphin profiles and saves stay separate.

To install position mode, close Dolphin and run `python scripts/dolphin_settings.py install --pointer position`. Running `Install.bat` restores travel mode.

## If something is wrong

- **No pointer:** click the right stick or a mouse button.
- **Pointer off-centre:** press R to reset aim without changing visibility.
- **`Install.bat` says "close Dolphin first":** close Dolphin and double-click it again.
- **"Python is not installed":** do step 1, then double-click `Install.bat` again.
- **The wrong player moves after you unplug a pad:** restart the game.
- **A Wii game finds no remote:** in Dolphin, Controllers > "Emulate the Wii's Bluetooth adapter", and Wii Remote 1 = Emulated Wii Remote.
- **Undo everything:** copy the files from `dolphin\User\Backup-dolphin-game-setup` back, after backing up your current configuration.

## Games with their own setup

- **Rhythm Heaven Fever:** press A and B at the same moment on the title screen. Keyboard: J and K also work as A and B.
- **Super Mario Galaxy:** X or Y shakes the remote to spin. Wii 1 and 2 are keyboard-only. ZR still shoots Star Bits.

Every other game uses the controls above and Dolphin's own settings.

## Optional game setup skill

The [dolphin-game skill](skill/dolphin-game/SKILL.md) checks later ports, remasters and collections for modern controller layouts. It compares those controls with the original game and your existing bindings, flags conflicts and identifies features that need changes to the game itself.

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
| `scripts/gametest.py` | Runs isolated tests with virtual pads, screenshots and speed measurements. The two launchers use `--real` for manual play. |
| `scripts/setting_info.txt` | Plain-words description and range of every setting, each marked: from Dolphin's menu, from its source, or unverified |
| `scripts/profile_check.py`, `setting_info.py`, `virtual_pad.py` | Helpers for the scripts above |
| `tests/test_all.py` | Planted mistakes the checker must catch, pad assignment, advice. Run after every change |
| `ALL-SETTINGS.ini` | Every game-file setting, commented out, with default, description, allowed values and how many shipped files use it |
| `GameSettings/` | Our game files. The repo is the source; `install` copies them |
| `Layouts/Keyboard/` | Player one keyboard and mouse bindings, available with or without a pad. Files use the same names as the layouts (`Wiimote.ini` is the default, `<layout name>.ini` is for one game) |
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
- **Pointer movement** uses Dolphin's relative input at 100% of its usual speed. The stick retains a 25% dead zone. The mouse uses absolute coordinates. Dolphin switches modes through IR/Relative Input Hold. See [Cursor.cpp](https://github.com/dolphin-emu/dolphin/blob/2609b/Source/Core/InputCommon/ControllerEmu/ControlGroup/Cursor.cpp).
- **Keyboard and mouse** work alongside player one's pad. See Layouts/Keyboard for each game's bindings.
- **Pointer range:** `IR/Total Yaw = 19.3`, `IR/Total Pitch = 19.4` instead of Dolphin's 25 and 20. Measured 2026-12-20 in Rhythm Heaven's HOME menu: with 25/20 the pointer went 1.30x too far sideways, so the mouse at the window edge put it off the screen; in position mode the stick at 33/50/67% lands within 2 px of where it should.
- **Worn sticks:** the layouts ignore small stick movement (`Dead Zone`). Without it, a stick resting at 0.15 pushed the pointer off the screen.
- A pad unplugged mid-game can make Dolphin renumber Xbox-type pads. If the wrong player moves, restart the game.

Default Wii layout, remote pointed at the TV plus Nunchuk:

| On the pad | Wii |
|---|---|
| Bottom face button | A |
| Right trigger or right face button | B |
| Left, top face button | 1, 2 |
| Right stick (click to hide or show centered) | pointer |
| Right shoulder | reset pointer |
| Right shoulder + left stick click | shake the remote (Galaxy uses X or Y instead) |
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

[RMGE01.ini](GameSettings/RMGE01.ini) loads `galaxy-p1` through `galaxy-p4` from the [Galaxy layout](Layouts/Wiimote/galaxy.ini). The Wii Remote and Nunchuk stay connected. Dual core remains enabled.

| Pro Controller | Wii input | In Galaxy |
|---|---|---|
| A | Wii A | Jump, swim or select |
| B or ZR | Wii B | Shoot Star Bits or go back in menus |
| X or Y | Simulated remote shake | Spin once unlocked. Either button works on its own. |
| ZL | Nunchuk Z | Crouch or ground pound |
| L | Nunchuk C | Reset camera |
| D-pad | Wii D-pad | Change camera view where the game allows it |
| Right stick and tilt | Wii pointer | Aim and collect Star Bits |
| R | Pointer and gyro reset | Recenter aim |

Wii 1 and 2 remain available on the keyboard. In other Wii games, X and Y keep their usual bindings. Hold R and click the left stick to shake the remote.

### Settings for one game

- Right-click the game > Properties > Game Config. The boxes and the file are the same thing. **Bold = this game overrides the global setting**, so bold is the proof a line loaded.
- A setting in the wrong section does nothing and shows no error.
- `WASAPI (Exclusive Mode)` is the exact name of that audio option. HLE is the fast sound mode; keep it.
- Best settings depend on the PC and the game: run `python scripts/specs.py <ID>`.
