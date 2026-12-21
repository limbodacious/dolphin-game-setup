# Dolphin game setup

Play Wii and GameCube games on a Windows PC with up to four controllers. One double-click downloads the Dolphin emulator and sets up your controllers. You can also play on the keyboard and mouse.

You need a Windows 10 or 11 PC, an internet connection and your own game files.

## Set it up

1. Download this folder: **[click here to download the zip](https://github.com/limbodacious/dolphin-game-setup/archive/refs/heads/main.zip)**.
2. In your Downloads folder, right-click `dolphin-game-setup-main.zip` and click **Extract All**, then **Extract**. A new folder opens.
3. In the new folder, double-click `Install.bat`.
   - If a blue box says "Windows protected your PC", click **More info**, then **Run anyway**.
   - If Windows asks "Do you want to run this file?", click **Run**.

   A black window opens and downloads Dolphin. This takes about a minute.
4. When a window asks for your games, pick the folder that holds them and click **OK**.

The black window says **Done** and Dolphin opens with your games listed. Double-click a game to play. Next time, open Dolphin from the **Dolphin** shortcut on your Desktop.

Got a new controller? Close Dolphin and double-click `Install.bat` again. Running it again is always safe: it keeps your saves and settings.

## Controls

Controllers work as soon as you plug them in, even during a game. The first controller is player 1, the next is player 2, and so on.

Wii games:

| Wii Remote | On a controller | On the keyboard and mouse (player 1) |
|---|---|---|
| A | Bottom button (Xbox A, PlayStation ✕, Switch A) | Left click |
| B | Right trigger, or the right button (Switch B) | Right click |
| Point at the screen | Right stick | Mouse |
| Recenter the pointer | R (right shoulder) | Move the mouse to the middle |
| Hide or show the pointer | Click the right stick | |
| 1 and 2 | Left and top buttons (Switch X, Y) | 1 and 2 |
| +, - and HOME | Start, Back and Home | E, Q and Enter |
| Shake the remote | Hold R and click the left stick | Middle click |
| D-pad | D-pad | Arrow keys |
| Nunchuk stick | Left stick | W A S D |
| Nunchuk C and Z | L (left shoulder) and left trigger | Left Ctrl and Left Shift |

GameCube games on the keyboard: W A S D move, arrow keys are the C-stick, J = A, K = B, U = X, I = Y, Space = Z, Enter = Start, Q = L, E = R.

## Games with their own controls

These games get their own controls when you run `Install.bat`. Every other game uses the controls above.

- [Rhythm Heaven Fever](games/SOME01-rhythm-heaven-fever/README.md)
- [Super Mario Galaxy](games/RMGE01-super-mario-galaxy/README.md)

To add a game, copy the [`games/_template`](games/_template) folder and follow [games/README.md](games/README.md).

## If something is wrong

- **The pointer is gone:** click the right stick, or click the mouse.
- **The pointer is off to one side:** press R.
- **"Close Dolphin, then double-click Install.bat again":** close Dolphin first.
- **"Unzip this folder first":** you opened `Install.bat` from inside the zip. Do step 2.
- **"Download failed":** check your internet connection and double-click `Install.bat` again.
- **Your games aren't listed:** in Dolphin, click **Config**, then **Paths**, then **Add**, and pick your games folder.
- **The wrong player moves after you unplug a controller:** restart the game.
- **Undo a change the setup made:** every file it replaced is saved in `Dolphin\User\Backup-dolphin-game-setup`, in a folder named by date and time.

## For AI agents and scripts

Everything above can run without clicks. In PowerShell or Command Prompt:

```
git clone https://github.com/limbodacious/dolphin-game-setup
cd dolphin-game-setup
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1 -Games "D:\Games" -NoStart
```

- Replace `D:\Games` with the folder that holds the game files.
- `-NoStart` skips opening Dolphin. `-NoShortcut` skips the Desktop shortcut.
- Success: exit code 0 and a last line of `Done.` Failure: exit code 1 and a plain-words message saying what to do.
- Dolphin goes to `Dolphin\` in this folder. If Python 3.9 or newer is missing, a private copy goes to `.cache\python`. Both downloads are checked against a fixed SHA-256 hash.
- Close Dolphin before running it.

If Python isn't installed, use `.cache\python\python.exe` in place of `python` below. List the game add-ons: `python scripts\games.py list`. Add one: see [games/README.md](games/README.md). Check one game's settings for mistakes: `python scripts\dolphin_settings.py check <game ID>` should print `0 problem(s)`.

## License

[MIT](LICENSE). Dolphin itself is downloaded from [dolphin-emu.org](https://dolphin-emu.org) and has its own license.
