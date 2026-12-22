# Dolphin plug and play

Plain Dolphin makes you open its settings and map every controller by hand before anyone can play, and a controller plugged in halfway through a game is ignored until you map that one too. This skips all of it. Plug in your controllers and they become players 1 to 4 on their own, even mid-game.

[![Download for Windows](https://img.shields.io/badge/Download-for%20Windows-2ea44f?style=for-the-badge&logo=windows)](https://github.com/limbodacious/dolphin-plug-and-play/releases/latest/download/dolphin-plug-and-play.zip)

For Windows 10 and 11. Tested with Dolphin 2609b, which it downloads for you.

[![License: MIT](https://img.shields.io/github/license/limbodacious/dolphin-plug-and-play)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/limbodacious/dolphin-plug-and-play)](https://github.com/limbodacious/dolphin-plug-and-play/releases/latest)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)
![Tested with Dolphin 2609b](https://img.shields.io/badge/tested%20with-Dolphin%202609b-blue)

## What it does

- Downloads the Dolphin emulator for GameCube and Wii games and sets it up. You never open its settings.
- Gives each controller its own player, in the order you plug them in. Xbox, PlayStation and Switch Pro controllers all work, mixed however you like.
- Picks up a controller plugged in during a game, and frees its player when it's unplugged.
- Player 1 can also play on the keyboard and mouse.
- Some games get their own controls and settings. Two are included as examples, and you can add any game you own.

You need your own game files.

**Controllers it works with:** only standard "pro-style" controllers (two sticks, four face buttons, four arrow buttons, two shoulder buttons and two triggers). It knows two button layouts: Switch Pro, and Xbox or PlayStation. Look-alikes from other brands work if they use one of those layouts. Anything else, such as single Joy-Cons, GameCube controllers on an adapter, arcade sticks or guitars, isn't supported and hasn't been tested. If you have one and get it working, a pull request is welcome.

## Download and install

1. Click the green **Download for Windows** button above.
2. In your Downloads folder, right-click `dolphin-plug-and-play.zip` and click **Extract All**, then **Extract**. A new folder opens.
3. In the new folder, double-click `Install.bat`.
   - If a blue box says "Windows protected your PC", click **More info**, then **Run anyway**.
   - If Windows asks "Do you want to run this file?", click **Run**.

   A black window opens and downloads Dolphin. This takes a minute or two, longer on a slow connection.
4. When the black window asks for your games folder, paste its path (for example, `D:\Games`) and press **Enter**. Press **Enter** with the field empty to skip.
5. If it says "Press the A button on your controller", press the button with **A** printed on it. This tells it which letters your controller has. No A on yours? Press the bottom one of the four buttons on the right, or wait 20 seconds.

The black window says **Done** and Dolphin opens with your games listed. Double-click a game to play.

That's the only setup. From now on, open Dolphin any way you like (the Desktop shortcut, the Start menu, a game file) and controllers just work. Keep this folder where it is: Dolphin lives inside it.

## Use

The first controller is player 1, the next is player 2, and so on.

Wii games. Buttons go by the letter printed on them; on a PlayStation controller, A is ✕, B is ○, X is □ and Y is △.

| Wii Remote | On a controller | On the keyboard and mouse (player 1) |
|---|---|---|
| A | A | Left click |
| B | B, or the right trigger | Right click |
| Point at the screen | Right stick (and tilting, on PlayStation and Switch controllers) | Mouse |
| Recenter the pointer | R (right shoulder) | |
| Show or hide the pointer | Click the right stick | |
| 1 and 2 | X and Y | 1 and 2 |
| +, - and HOME | Start, Back (Select) and Home | E, Q and Enter |
| Shake the remote | Hold R and click the left stick | Middle click |
| Arrow buttons | Arrow buttons | Arrow keys |
| Nunchuk stick | Left stick | W A S D |
| Nunchuk C and Z | L (left shoulder) and the left trigger | Left Ctrl and Left Shift |
| Shake the Nunchuk | Click the left stick | R |

GameCube games on the keyboard: W A S D move, arrow keys are the C-stick, J = A, K = B, U = X, I = Y, Space = Z, Enter = Start, Q = L, E = R.

### Games with their own controls

Most games work with the controls above. These two come with their own controls and settings, as examples:

- [Rhythm Heaven Fever](games/rhythm-heaven-fever-SOME01/README.md)
- [Super Mario Galaxy](games/super-mario-galaxy-RMGE01/README.md)

To add a game of your own, the easy way is an AI agent: this folder includes a Claude Code skill that looks up the game's controls, picks settings for your PC, test-plays it and writes the add-on. You can also do it by hand from a template. Both ways are in [games/README.md](games/README.md).

## Troubleshooting

- **The pointer is gone:** click the right stick, or move the mouse.
- **The pointer is off to one side:** press R.
- **"Close Dolphin, then double-click Install.bat again":** close Dolphin first.
- **"Unzip this folder first":** you opened `Install.bat` from inside the zip. Do step 2.
- **"Download failed":** check your internet connection and double-click `Install.bat` again.
- **Your games aren't listed:** in Dolphin, click **Config**, then **Paths**, then **Add**, and pick your games folder.
- **A Switch Pro Controller won't connect over Bluetooth:** double-click `Reconnect.bat`, type how many controllers, and hold each one's HOME button when it asks.
- **Controllers stopped getting players:** double-click `Install.bat` again. It's always safe to re-run: it keeps your saves and settings.
- **Undo a change the setup made:** every file it replaced is saved in `Dolphin\User\Backup-dolphin-game-setup`, in a folder named by date and time.

## What it leaves on your PC

Everything stays in this folder (Dolphin, its settings and your saves), plus two shortcuts:

- **Dolphin** on your Desktop, to open it.
- **Dolphin controller helper** in your Startup folder. It's a small background program that starts when you sign in and gives controllers their players while Dolphin is open. It does nothing while Dolphin is closed.

To remove it all, delete this folder and the two shortcuts. To find the Startup folder, press Windows + R, type `shell:startup` and press Enter.

## For AI agents

Everything above runs without clicks. In PowerShell or Command Prompt:

```
curl -L -o dolphin-plug-and-play.zip https://github.com/limbodacious/dolphin-plug-and-play/releases/latest/download/dolphin-plug-and-play.zip
tar -xf dolphin-plug-and-play.zip
cd dolphin-plug-and-play
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1 -Games "D:\Games" -NoStart
```

- Replace `D:\Games` with the folder that holds the game files. It must already exist; an empty folder is fine. `git clone https://github.com/limbodacious/dolphin-plug-and-play` works too, in place of the first two lines.
- `-NoStart` skips opening Dolphin. `-NoShortcut` skips the Desktop shortcut. The Startup helper is always set up.
- The Dolphin download is about 20 MB and can take several minutes. Run the command in the background or with a long timeout, and wait for it to exit.
- Success: exit code 0 and a last line starting with `From now on` (with or without the options). Failure: exit code 1 and a message saying what to do.
- Dolphin goes to `Dolphin\` in this folder. If Python 3.9 or newer is missing, a private copy goes to `.cache\python`. Both downloads are checked against a fixed SHA-256 hash.
- If Dolphin is open, it stops with `Close Dolphin` and exit code 1. With `-Games`, the "Press the A button" question is skipped.
- From Git Bash, put the paths in single quotes (`'scripts\setup.ps1'`, `'D:\Games'`): unquoted, bash drops the backslashes.

If Python isn't installed, use `.cache\python\python.exe` in place of `python` below. List the game add-ons: `python scripts\games.py list`. Add one: follow [the dolphin-game skill](.claude/skills/dolphin-game/SKILL.md). Check one game's settings: `python scripts\dolphin_settings.py check <game ID>` should print `0 problem(s)`.

## Contributing

Found a controller that doesn't get a player, or a game that needs its own controls? [Open an issue](https://github.com/limbodacious/dolphin-plug-and-play/issues) and say which controller or game. Made an add-on for a game? Send it as a pull request: an add-on is one folder in `games`.

## License

[MIT](LICENSE). Dolphin itself comes from [dolphin-emu.org](https://dolphin-emu.org) and has its own license. Not made by or affiliated with the Dolphin team.
