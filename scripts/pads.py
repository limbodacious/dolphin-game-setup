#!/usr/bin/env python3
"""pads.py - gives every connected gamepad a player slot in Dolphin. Standard library only, Windows.

  list    Show the pads this PC sees and which player each one becomes.
  apply   Write the layouts for players 1 to 4 into DOL/User/Config (old files are backed up).
  play    apply, then start Dolphin (optionally: play "path/to/game").

How a pad can join while a game runs: Dolphin reads "is there a Wii Remote here?" only when a game starts.
So all four remotes (and all four GameCube ports) are switched on from the start, and the buttons of an
empty player slot already point at the next pads that could show up. Nothing has to run in the background.

Layouts/<Wiimote|GCPad>/default.ini hold the buttons by position for every game. A game add-on with a
controller.ini (games/<ID>-*/, see games.py) becomes the Dolphin profiles <ID>-p1 to <ID>-p4.
"""
import argparse, ctypes, datetime, json, os, re, shutil, subprocess, sys, tempfile, time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dolphin_settings import REPO, die, dol_dir
import games

LAYOUTS = os.path.join(REPO, "Layouts")
CONFIG = {"Wiimote": ("WiimoteNew.ini", "Wiimote%d"), "GCPad": ("GCPadNew.ini", "GCPad%d")}
JOYCONS = ("Nintendo Switch Joy-Con (L/R)", "Switch Joy-Con (L/R)")
# USB ids -> the name Dolphin shows (SDL's hidapi drivers). Other pads are asked from Dolphin itself, see scan().
OFFICIAL = {"054c:0268": "PS3 Controller", "054c:05c4": "PS4 Controller", "054c:09cc": "PS4 Controller",
            "054c:0ba0": "PS4 Controller", "054c:0ce6": "DualSense Wireless Controller",
            "054c:0df2": "DualSense Edge Wireless Controller", "057e:2009": "Nintendo Switch Pro Controller",
            "057e:200e": JOYCONS[0], "057e:2006": "left", "057e:2007": "right"}
POINTER = ("Right X-", "Right X+", "Right Y-", "Right Y+")  # the stick that moves the pointer in our layouts
LATE = ["PS4 Controller", "DualSense Wireless Controller", "Nintendo Switch Pro Controller", JOYCONS[0], JOYCONS[1],
        "PS3 Controller", "DualSense Edge Wireless Controller"]


def xinput_slots():
    dll = ctypes.WinDLL("xinput1_4")
    return [i for i in range(4) if dll.XInputGetState(i, ctypes.create_string_buffer(16)) == 0]


def other_pads():
    """USB ids ("vid:pid") of connected gamepads that are not Xbox-type."""
    class Entry(ctypes.Structure):
        _fields_ = [("handle", wintypes.HANDLE), ("kind", wintypes.DWORD)]
    u, n = ctypes.WinDLL("user32"), wintypes.UINT(0)
    info = u.GetRawInputDeviceInfoW
    info.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT)]
    u.GetRawInputDeviceList(None, ctypes.byref(n), ctypes.sizeof(Entry))
    devs, out = (Entry * n.value)(), []
    u.GetRawInputDeviceList(devs, ctypes.byref(n), ctypes.sizeof(Entry))
    for d in devs:
        if d.kind != 2:  # 2 = HID, so not a mouse or keyboard
            continue
        size, name = wintypes.UINT(1024), ctypes.create_unicode_buffer(1024)
        info(d.handle, 0x20000007, name, ctypes.byref(size))
        data, size = (wintypes.DWORD * 8)(32), wintypes.UINT(32)
        info(d.handle, 0x2000000B, data, ctypes.byref(size))
        vid, pid, usage = data[2], data[3], data[5]
        if "IG_" not in name.value.upper() and usage in (0x00040001, 0x00050001):  # joystick, gamepad
            out.append("%04x:%04x" % (vid, pid))
    return out


def scan(dol):
    """Start Dolphin for a few seconds with an empty settings folder and read the pad names it logs."""
    root = os.path.join(REPO, ".cache")
    os.makedirs(root, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="dolphin-pads-", dir=root)
    os.makedirs(os.path.join(tmp, "Config"))
    with open(os.path.join(tmp, "Config", "Logger.ini"), "w") as f:
        f.write("[Options]\nWriteToFile = True\nVerbosity = 4\n[Logs]\nCI = True\n")
    with open(os.path.join(tmp, "Config", "Dolphin.ini"), "w") as f:
        f.write("[Analytics]\nPermissionAsked = True\nEnabled = False\n")
    p, names, log = subprocess.Popen([os.path.join(dol, "Dolphin.exe"), "-u", tmp]), [], os.path.join(tmp, "Logs", "dolphin.log")
    try:
        end = time.time() + 12
        while time.time() < end:
            time.sleep(0.5)
            if os.path.isfile(log):
                with open(log, encoding="utf-8", errors="replace") as f:
                    found = re.findall(r"Added device: (\S+/\d+/.+)", f.read())
                if found and found == names:
                    break
                names = found
    finally:
        p.kill()
        p.wait()
    return sorted({n.strip() for n in names})


def name_pads(dol, ids, learned):
    """USB ids -> SDL names. Asks Dolphin once for a pad it has not met, and remembers the answer."""
    if any(i not in OFFICIAL and i not in learned for i in ids):
        known = list(OFFICIAL.values()) + list(learned.values())
        new = [d.split("/", 2)[2] for d in scan(dol) if d.startswith("SDL/")]
        new = [n for n in new if n not in known and not re.search("x-?box|xinput", n, re.I)]
        unknown = sorted({i for i in ids if i not in OFFICIAL and i not in learned})
        if len(set(new)) == 1 == len(unknown):
            learned[unknown[0]] = new[0]
        else:
            print("NOTE: cannot tell controllers %s apart; plug them in one at a time and run Install.bat again. Dolphin sees: %s"
                  % (", ".join(unknown), ", ".join(new) or "no new names"))
    names = [OFFICIAL.get(i) or learned.get(i) for i in ids]
    pairs = min(names.count("left"), names.count("right"))  # two Joy-Cons act as one pad
    return [n for n in names if n and n not in ("left", "right")] + [JOYCONS[0]] * pairs


def assign(slots, names, learned=()):
    """-> for players 1 to 4: (list of device names, True if a pad is connected now)."""
    out, seen = [["XInput/%d/Gamepad" % i] for i in slots], {}
    for n in names:
        i = seen[n] = seen.get(n, -1) + 1
        out.append(["SDL/%d/%s" % (i, x) for x in (JOYCONS if n in JOYCONS else (n,))])
    if any(n in JOYCONS for n in seen):
        seen[JOYCONS[0]] = seen[JOYCONS[1]] = max(seen.get(j, -1) for j in JOYCONS)
    out, free = [(d, True) for d in out[:4]], [i for i in range(4) if i not in slots]
    late = list(dict.fromkeys(LATE + list(learned)))
    for k in range(4 - len(out)):
        devs = ["XInput/%d/Gamepad" % free[k]] if k < len(free) else []
        out.append((devs + ["SDL/%d/%s" % (seen.get(n, -1) + 1 + k, n) for n in late], False))
    return out


def read_layout(path):
    with open(path, encoding="utf-8") as f:
        return [tuple(x.strip() for x in l.split("=", 1)) for l in f if "=" in l and l[0] not in "#;["]


KEYBOARD = "DInput/0/Keyboard Mouse"
MOTION = ("IMUGyroscope/", "IMUAccelerometer/")  # only pads with a gyro have these inputs
KEY_POINTER = ("Click 0", "Click 1")  # a mouse click also summons the pointer
MOUSE_MOVES = ("Axis X-", "Axis X+", "Axis Y-", "Axis Y+")  # mouse movement since the last frame (DInputKeyboardMouse.cpp)
IR_DIRS = ("IR/Up", "IR/Down", "IR/Left", "IR/Right")
STICK_DEAD = 0.25  # a pad stick that rests at 0.15 must not push player 1's absolute pointer off centre


NINTENDO_SWAP = {"Button A": "Button B", "Button B": "Button A", "Button X": "Button Y", "Button Y": "Button X"}


def pad_name(dev, name, rename=None):
    """Input name on one device. A Nintendo pad's letters sit swapped against position (its A is on the right),
    so the button labelled A is Wii A, the one labelled B is Wii B."""
    name = (rename or {}).get(name, name)
    return NINTENDO_SWAP.get(name, name) if "Nintendo" in dev else name


def has_gyro(dev):
    return dev.startswith(("SDL/", "DSUClient/"))


def read_keyboard(kind, folder=None):
    """Keyboard keys for one layout: <add-on folder>/keyboard.ini, else Layouts/Keyboard/<kind>.ini.
    -> (dict key -> key name, list of '# keys:' summary lines)"""
    for path in ([os.path.join(folder, "keyboard.ini")] if folder else []) + [os.path.join(LAYOUTS, "Keyboard", kind + ".ini")]:
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                text = f.read().splitlines()
            return dict(read_layout(path)), [l[8:].strip() for l in text if l.startswith("# keys:")]
    return {}, []


def pointer_hide(devices, rename, keyboard):
    """Dolphin variables belong to one remote. Update them once per IR poll, in order."""
    def inputs(names):
        return " | ".join("`%s:%s`" % (d, pad_name(d, x, rename)) for d in devices for x in names)

    steps = [
        "$down = (%s)" % inputs(["Thumb R"]),
        "$reset = (%s)" % inputs(["Shoulder R"]),
        "$press = $down & !$held",
        "$held = $down",
        "$moving = ((%s) > 0.3) & !$reset" % inputs(POINTER),
    ]
    if keyboard:
        # Absolute cursor coordinates never count as activity. A held mouse button
        # must not take over again after a thumb click. Once explicitly
        # hidden, require a fresh click before accepting mouse motion again.
        mouse = lambda names: " | ".join("`%s:%s`" % (KEYBOARD, x) for x in names)
        steps += [
            "$button = (%s)" % mouse(KEY_POINTER),
            "$activity = (((%s) > 0.3) & (!$locked | $visible)) | ($button & !$previous)" % mouse(MOUSE_MOVES),
            "$previous = $button",
            "$mouse = if($down | $reset | $moving, 0, $activity | $mouse)",
        ]
    # A stick can wake the initial hidden state, never an explicit hide.
    # Wait for neutral after showing or resetting, even in absolute position mode.
    steps += [
        "$blocked = ($down | $reset | $blocked) & ((%s) > 0.25)" % inputs(POINTER),
        "$locked = if($press, $visible, $locked)",
        "$visible = if($press, !$visible, $visible | ($moving & !$locked)%s)" %
        (" | $mouse" if keyboard else ""),
    ]
    return ", ".join("(%s)" % s for s in steps) + ", !$visible"


def expand(layout, kind, devices, connected, rename=None, keyboard=None, pointer="travel"):
    """Layout lines for one player, with every button pointing at that player's device(s).
    keyboard: the keys of read_keyboard(); they are added next to the pad buttons (player 1 with no pad)."""
    out, keyboard = [("Device", devices[0])], keyboard or {}
    for key, val in layout:
        if key.startswith(MOTION):
            devs = [d for d in devices if has_gyro(d)]
            if not devs:
                continue
        else:
            devs = devices
        if "`" in val:
            if key in IR_DIRS:
                val = re.sub("`([^`]+)`", lambda m: "deadzone(`%s`, %s)" % (m[0][1:-1], STICK_DEAD), val)
            parts = [re.sub("`([^`]+)`", lambda m: m[0] if m[0].startswith("deadzone") else "`%s:%s`" % (d, pad_name(d, m[1], rename)), val) for d in devs]
            val = parts[0] if len(parts) == 1 else " | ".join("(%s)" % p if "&" in p else p for p in parts)
            if key in IR_DIRS:
                # Use Dolphin's full native speed after the stick dead zone.
                val = "(%s) * $visible * !$blocked" % val
                if keyboard:
                    val += " * !$mouse"
            if key in keyboard:
                keys = re.sub("`([^`]+)`", lambda m: "`%s:%s`" % (KEYBOARD, m[1]), keyboard[key])
                # The mouse moves the pointer only in mouse mode ($mouse, set in IR/Hide below), so a mouse
                # resting off-centre does not pull the pad's pointer away from the centre.
                val += " | " + ("(%s) * $mouse" % keys if key in IR_DIRS else keys)
            if key == "IMUIR/Recenter":
                # Dolphin adds gyro rotation to the cursor. Clear it even on
                # small intentional pushes and while the pointer is parked.
                stick = " | ".join("deadzone(`%s:%s`, %s)" % (d, pad_name(d, x, rename), STICK_DEAD)
                                   for d in devs for x in POINTER)
                val += " | ((%s) > 0.01) | !$visible" % stick
                if keyboard:
                    val += " | $mouse"
        elif not val and key in keyboard:
            # A game may free a pad button while retaining keyboard access.
            val = re.sub("`([^`]+)`", lambda m: "`%s:%s`" % (KEYBOARD, m[1]), keyboard[key])
        elif key == "IR/Relative Input":
            val = str(pointer == "travel")
        elif key == "IR/Dead Zone":
            val = "0"  # already applied to each pad axis, never to the mouse
        elif key in keyboard and "`" not in keyboard[key]:
            val = keyboard[key]
        out.append((key, val))
    if kind == "Wiimote":
        out.append(("Source", "1"))  # 1 = emulated remote, present from the start
        if any(k.startswith("IR/") for k, _ in out):
            out.append(("IR/Hide", pointer_hide(devices, rename, keyboard)))
            if keyboard and pointer == "travel":
                # Dolphin XORs this with Relative Input. Mouse stays absolute.
                out.append(("IR/Relative Input Hold", "$mouse"))
    return out


def layouts(addons=None):
    """-> [(kind, profile name or None for the default, layout file, add-on folder or None)]"""
    out = [(kind, None, os.path.join(LAYOUTS, kind, "default.ini"), None) for kind in CONFIG]
    for g in games.load() if addons is None else addons:
        if g["profile"]:
            out.append((g["kind"], g["profile"], os.path.join(g["folder"], "controller.ini"), g["folder"]))
    return out


def build(players, rename=None, keyboard=True, pointer="travel", addons=None):
    """-> {relative path under User/Config: {section: lines}}
    Player 1 always gets the keyboard too, so the file stays right whether or not a pad is plugged in
    when Dolphin starts (keyboard=False: never)."""
    files = {}
    for kind, profile, path, folder in layouts(addons):
        conf, sec = CONFIG[kind]
        layout = read_layout(path)
        keys = read_keyboard(kind, folder)[0] if keyboard else {}
        for n, (devs, on) in enumerate(players, 1):
            lines = expand(layout, kind, devs, on, rename, keys if n == 1 else None, pointer)
            if profile is None:
                files.setdefault(conf, {})[sec % n] = lines
            else:
                files[os.path.join("Profiles", kind, "%s-p%d.ini" % (profile, n))] = {"Profile": lines}
    # 6 = standard GameCube pad. Dolphin prints "Wii Remote N connected/disconnected" on screen for each of the four
    # remotes, and the game itself disconnects the ones it does not use. Only all on-screen messages can be switched off.
    files["Dolphin.ini"] = {"Core": [("SIDevice%d" % i, "6") for i in range(4)],
                            "Interface": [("OnScreenDisplayMessages", "False")]}
    return files


def merge(text, sections, whole):
    """Put sections into ini text. whole: replace a section completely; else only change the given keys."""
    blocks, cur = [[None, []]], None
    for line in text.splitlines():
        m = re.match(r"\s*\[([^\]]+)\]", line)
        if m:
            blocks.append([m[1], []])
        else:
            blocks[-1][1].append(line)
    for sec, lines in sections.items():
        cur = next((b for b in blocks if b[0] == sec), None)
        if cur is None:
            cur = [sec, []]
            blocks.append(cur)
        keys = {k.lower() for k, _ in lines}
        keep = [] if whole else [l for l in cur[1] if l.strip() and l.split("=")[0].strip().lower() not in keys]
        cur[1] = keep + ["%s = %s" % kv for kv in lines]
    return "\n".join(l for s, b in blocks for l in (["[%s]" % s] if s else []) + b).strip("\n") + "\n"


def write(user, files, backup=None):
    """Write build() output under <user>/Config. Returns the changed paths."""
    changed = []
    for rel, sections in files.items():
        path, old = os.path.join(user, "Config", rel), ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                old = f.read()
        new = merge(old, sections, whole=rel != "Dolphin.ini")
        if new.split() == old.split():
            continue
        if old and backup:
            os.makedirs(os.path.dirname(os.path.join(backup, rel)), exist_ok=True)
            shutil.copy2(path, os.path.join(backup, rel))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        changed.append(rel)
    return changed


def running():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Dolphin.exe", "/NH"], capture_output=True, text=True)
    return "Dolphin.exe" in r.stdout


def players_now(dol, remember=True):
    """Who gets which pad right now. Prints it and remembers names of new pads."""
    memo, learned = os.path.join(dol, "User", "dolphin-game-setup-pads.json"), {}
    if os.path.isfile(memo):
        with open(memo, encoding="utf-8") as f:
            learned = json.load(f)
    before = dict(learned)
    players = assign(xinput_slots(), name_pads(dol, other_pads(), learned), learned.values())
    if remember and learned != before:
        with open(memo, "w", encoding="utf-8") as f:
            json.dump(learned, f, indent=1)
    real = [(n, d[0]) for n, (d, on) in enumerate(players, 1) if on]
    if real:
        print("%d controller%s connected:" % (len(real), "" if len(real) == 1 else "s"))
        for n, dev in real:
            print("  player %d: %s" % (n, dev))
    else:
        print("No controller connected: player 1 can play on the keyboard and mouse.")
        for kind in ("Wiimote", "GCPad"):
            for line in read_keyboard(kind)[1]:
                print("  %s keys: %s" % ("Wii" if kind == "Wiimote" else "GameCube", line))
    if len(real) < 4:
        print("Players %s are free. A controller you plug in joins as the next free player, even mid-game."
              % ("%d to 4" % (len(real) + 1) if len(real) < 3 else "4"))
    return players


def apply(dol, pointer="travel"):
    user = os.path.join(dol, "User")
    bak = os.path.join(user, "Backup-dolphin-game-setup", datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-pads")
    changed = write(user, build(players_now(dol), pointer=pointer), bak)
    print("changed: %s" % (", ".join(changed) or "nothing"))
    if os.path.isdir(bak):
        print("old copies: %s" % os.path.relpath(bak, dol))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dol")
    ap.add_argument("cmd", choices=["list", "apply", "play"])
    ap.add_argument("game", nargs="?")
    ap.add_argument("--pointer", choices=("travel", "position"), default="travel")
    a = ap.parse_args()
    dol = dol_dir(a)
    if a.cmd == "list":
        players_now(dol)
        return
    if running():
        die("close Dolphin first: it writes its own controller files when it closes")
    apply(dol, a.pointer)
    if a.cmd == "play":
        subprocess.Popen([os.path.join(dol, "Dolphin.exe")] + (["-e", a.game] if a.game else []))


if __name__ == "__main__":
    main()
