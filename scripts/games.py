#!/usr/bin/env python3
"""games.py - reads the per-game add-on folders in games/. Standard library only.

One folder per game, named <game-name>-<game ID>, e.g. super-mario-galaxy-RMGE01 (sorts by name; the ID is always last). Folders starting with "_" (the template) are skipped.

  README.md       What the add-on changes, for people. Starts with a header block that the installer reads:
                    ---
                    id: SOME01          the game ID Dolphin shows (right-click the game > Properties > Info)
                    name: Rhythm Heaven Fever
                    console: Wii        Wii or GameCube
                    ---
  settings.ini    Optional. Dolphin settings for this game only (no [Controls] lines: the installer writes them).
  controller.ini  Optional. This game's buttons, same format as Layouts/Wiimote/default.ini (or GCPad for GameCube).
  keyboard.ini    Optional. Player one's keyboard and mouse for this game, same format as Layouts/Keyboard/*.ini.

  python scripts/games.py list     show the add-ons and any mistakes in them
"""
import os, re, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(REPO, "games")
KIND = {"wii": "Wiimote", "gamecube": "GCPad"}


def header(path):
    """key: value lines between the first two '---' lines of a README.md."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"---\s*\n(.*?)\n---\s*\n", text, re.S)
    return {k.strip().lower(): v.strip() for k, v in
            (l.split(":", 1) for l in (m[1].splitlines() if m else []) if ":" in l)}


def problems(folder):
    """Mistakes in one add-on folder, in plain words (empty list = fine)."""
    out, readme = [], os.path.join(folder, "README.md")
    if not os.path.isfile(readme):
        return ["no README.md"]
    h = header(readme)
    for key in ("id", "name", "console"):
        if not h.get(key):
            out.append("README.md header has no '%s:' line" % key)
    gid = h.get("id", "")
    if gid and not re.fullmatch(r"[A-Z0-9]{3,6}", gid):
        out.append("id '%s' is not a game ID (3 to 6 capital letters and digits, e.g. SOME01)" % gid)
    if gid and not os.path.basename(folder).endswith("-" + gid):
        out.append("folder name should end with '-%s' (game name first, ID last)" % gid)
    if h.get("console") and h["console"].lower() not in KIND:
        out.append("console '%s' should be Wii or GameCube" % h["console"])
    ini = os.path.join(folder, "settings.ini")
    if os.path.isfile(ini):
        with open(ini, encoding="utf-8") as f:
            if re.search(r"^\s*\[(Wiimote\.)?Controls\]", f.read(), re.M | re.I):
                out.append("settings.ini has a [Controls] section: remove it, the installer writes those lines")
    known = {"README.md", "settings.ini", "controller.ini", "keyboard.ini"}
    out += ["unknown file %s (expected only %s)" % (f, ", ".join(sorted(known)))
            for f in sorted(os.listdir(folder)) if f not in known and not junk(f)]
    return out


def junk(name):
    """Files Windows or a Mac add by themselves (thumbnails, folder settings)."""
    return name.startswith(".") or name.lower() in ("thumbs.db", "desktop.ini")


def load(root=GAMES):
    """-> list of dicts: id, name, console, kind (Wiimote/GCPad), folder, profile (or None). Bad add-ons stop the run."""
    found, bad = [], []
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        folder = os.path.join(root, name)
        if not os.path.isdir(folder) or name.startswith((".", "_")):
            continue
        p = problems(folder)
        if p:
            bad.append("games/%s: %s" % (name, "; ".join(p)))
            continue
        h = header(os.path.join(folder, "README.md"))
        has_buttons = os.path.isfile(os.path.join(folder, "controller.ini"))
        found.append({"id": h["id"], "name": h["name"], "console": h["console"], "kind": KIND[h["console"].lower()],
                      "folder": folder, "profile": h["id"] if has_buttons else None})
    ids = [g["id"] for g in found]
    bad += ["two add-ons for %s" % i for i in sorted(set(ids)) if ids.count(i) > 1]
    if bad:
        sys.exit("Problem in the game add-ons:\n  " + "\n  ".join(bad))
    return found


def game_ini(game):
    """Text of User/GameSettings/<id>.ini: the add-on's settings plus the lines that load its buttons for players 1-4."""
    text = "# Written by dolphin-plug-and-play from games/%s. Edit it there, then run Install.bat again.\n" \
           % os.path.basename(game["folder"])
    if game["profile"]:
        key = "WiimoteProfile%d" if game["kind"] == "Wiimote" else "PadProfile%d"
        lines = "".join("%s = %s-p%d\n" % (key % n, game["profile"], n) for n in range(1, 5))
        # [Controls] loads the buttons; for Wii, the same lines under [Wiimote.Controls] say a remote is connected.
        text += "[Controls]\n" + lines + ("[Wiimote.Controls]\n" + lines if game["kind"] == "Wiimote" else "")
    ini = os.path.join(game["folder"], "settings.ini")
    if os.path.isfile(ini):
        with open(ini, encoding="utf-8") as f:
            text += f.read()
    return text


def main():
    if sys.argv[1:] != ["list"]:
        sys.exit(__doc__)
    for g in load():
        print("%-7s %-9s %s%s" % (g["id"], g["console"], g["name"], "" if g["profile"] else " (settings only)"))


if __name__ == "__main__":
    main()
