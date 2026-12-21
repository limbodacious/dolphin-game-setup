# Game add-ons

A game add-on gives one game its own controls or settings. Each add-on is one folder here. `Install.bat` sets up every add-on in this folder, and Dolphin uses it whenever that game starts.

## Add a game

1. Find the game ID: in Dolphin, right-click the game, click **Properties**, then the **Info** tab. It looks like `RMGE01`.
2. Copy the `_template` folder and rename the copy to the game ID, a dash and the game's name, for example `RMGE01-super-mario-galaxy`.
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

- `id`: the game ID from step 1. The folder name must start with it.
- `console`: `Wii` or `GameCube`.
- `region`: optional, for people reading it.

Don't put `[Controls]` lines in `settings.ini`. When `controller.ini` is there, the installer adds the lines that give all four players its buttons.

## Share an add-on

An add-on is just its folder. To share one, send the folder; to use one, drop it in here and run `Install.bat` again.
