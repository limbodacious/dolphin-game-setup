# Dolphin game setup

Tools and notes for setting up games in Dolphin 2609b. Private repo. Dolphin itself, games and saves are not in it; the portable Dolphin folder (DOL) is found next to this repo, or with `--dol` or `DOLPHIN_DIR`.

## Repo layout

| Path | What it is |
|---|---|
| `scripts/dolphin_settings.py` | `build` (make `ALL-SETTINGS.ini` from Dolphin's source), `verify` (proves the list has no gaps: every setting in the source parsed, every default and option list resolved, every key in all 1,883 shipped game files recognised), `check <ID>` (find wrong sections, unknown keys, bad values, missing profiles), `install` (copy game files and profiles into DOL, backing up what it replaces) |
| `ALL-SETTINGS.ini` | Every game-file setting, commented out, with default and how many shipped files use it |
| `skill/dolphin-game/SKILL.md` | Claude Code skill: set up one game (copy it to `.claude/skills/dolphin-game/`) |
| `GameSettings/`, `Profiles/` | Our game files and controller profiles. The repo is the source; `install` copies them to DOL |

The paths below are inside DOL.

Dolphin 2609b, the GameCube and Wii emulator, installed 2026-12-20 from the official site. Start it with `Dolphin.exe`.

## What is where

| Path | What it is |
|---|---|
| `Dolphin.exe` | The emulator |
| `portable.txt` | Empty file. Keeps all settings and saves in `User`. Don't delete it |
| `User\GameSettings\<game ID>.ini` | Settings for one game. Loads by itself when that game starts |
| `User\Config\Profiles\Wiimote` and `GCPad` | Saved controller layouts |
| `Sys\GameSettings` | Dolphin's own fixes per game. Read only: updates overwrite it |
| `SCREENSHOTS.md` | The screenshots from setup day, written out |
| `MY-DOLPHIN-SETTINGS.md` | My global settings from the screenshots, and the speed list |
| `DolphinTool.exe` | Command-line helper (convert or check game files). Not needed to play |
| `COPYING` | The license |

## Controller

- Use `SDL/0/Xbox 360 Controller` as the device. XInput also works. DInput is the old one; avoid it.
- For GameCube games: choose the stock SDL profile, click Load, **and** set Device to SDL. The stock profile has no device line, so it doesn't switch the device for you.
- The Default button puts the device back to the keyboard.
- The profile name box is empty after a restart. That's normal; the buttons are still saved.
- No input at all: try another USB cable. Some only charge.

## Wii games

Controllers > "Emulate the Wii's Bluetooth adapter", and Wii Remote 1 = Emulated Wii Remote. Passthrough gives the "Could not find any usable Bluetooth USB adapter" error.

## Rhythm Heaven Fever (USA, SOME01)

Profile `rhf-sideways`, loaded by `User\GameSettings\SOME01.ini`.

| On the pad | Wii Remote |
|---|---|
| Right face button (SDL name: Button E) | A |
| Bottom face button (Button S), or right trigger (ZR) | B |
| Left and top face buttons | 1 and 2 |
| Start, Back, Guide | +, -, Home |
| D-pad | D-pad, turned to cancel the sideways rotation |

`SOME01.ini` leaves `EFBToTextureEnable` at Dolphin's shipped False. The wiki says Micro-Row and Shrimp Shuffle freeze or glitch with it on.

## Settings for one game

- Right-click the game > Properties > Game Config. The boxes and the file are the same thing. **Bold = this game overrides the global setting**, so bold is the proof a line loaded.
- A setting in the wrong section does nothing and shows no error.
- `WASAPI (Exclusive Mode)` is the exact name of that audio option. HLE is the fast sound mode; keep it.
- This PC has Intel [removed], which is weak: native resolution, no anti-aliasing, Specialized shaders, Compile Shaders Before Starting on.
