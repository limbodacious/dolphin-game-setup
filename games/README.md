# Game add-ons

A game add-on gives one game its own controls or settings. Each add-on is one folder here. `Install.bat` sets up every add-on in this folder, and Dolphin uses it whenever that game starts.

The two add-ons here, Rhythm Heaven Fever and Super Mario Galaxy, are examples. Add your own for any game you play.

## Add a game with an AI agent (easiest)

This folder comes with a skill for Claude Code in `.claude/skills/dolphin-game`. It looks up the game's controls and known problems, reads your PC's specs to pick settings, test-plays the game, then writes and installs the add-on for you.

1. Open this folder in Claude Code (or copy `.claude/skills/dolphin-game` into `%USERPROFILE%\.claude\skills\` to use it from anywhere).
2. Type `/dolphin-game Super Mario Galaxy`, with your game's name.

Other agents can follow the same steps: point them at [the skill file](../.claude/skills/dolphin-game/SKILL.md).

## Add a game by hand

1. Find the game ID: in Dolphin, right-click the game, click **Properties**, then the **Info** tab. It looks like `RMGE01`.
2. Copy the `_template` folder and rename the copy to the game's name, a dash and the game ID, for example `super-mario-galaxy-RMGE01` (name first so the folders sort by name; the ID at the end is what the installer reads).
3. Edit the files in the copy (see below). Delete the ones you don't need.
4. Close Dolphin and double-click `Install.bat`.

Check your add-on for mistakes with `python scripts\games.py list`. It lists every add-on, or says what's wrong with one.

## What goes in the folder

| File | Needed? | What it holds |
|---|---|---|
| `README.md` | Yes | A header block (below), then what the add-on changes and a controls table, for players. |
| `settings.ini` | No | Dolphin settings for this game only. Every setting you can use is in [ALL-SETTINGS.ini](../ALL-SETTINGS.ini). |
| `controller.ini` | No | This game's buttons, in the same format as [Layouts/Wiimote/default.ini](../Layouts/Wiimote/default.ini) (or [Layouts/GCPad/default.ini](../Layouts/GCPad/default.ini) for GameCube). |
| `keyboard.ini` | No | Player 1's keyboard and mouse keys for this game, in the same format as [Layouts/Keyboard/Wiimote.ini](../Layouts/Keyboard/Wiimote.ini). |

The header block at the top of `README.md`:

```
---
id: RMGE01
name: Super Mario Galaxy
console: Wii
region: USA
---
```

- `id`: the game ID from step 1. The folder name must end with it.
- `console`: `Wii` or `GameCube`.
- `region`: optional, for people reading it.

Don't put `[Controls]` lines in `settings.ini`. When `controller.ini` is there, the installer adds the lines that give all four players its buttons.

## Share an add-on

An add-on is just its folder. To share one, send the folder; to use one, drop it in here and run `Install.bat` again.
