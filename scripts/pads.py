#!/usr/bin/env python3
"""pads.py - gives every connected gamepad a player slot in Dolphin. Standard library only, Windows.

  list    Show the pads this PC sees and which player each one becomes.
  apply   Write the layouts for players 1 to 4 into DOL/User/Config (old files are backed up).
  watch   The helper Install.bat starts at every login (no window; log in DOL/User/Logs/dolphin-game-setup-helper.log).
          It sleeps until this Dolphin opens, however it is opened. While Dolphin runs, a pad that connects becomes
          the next free player within a moment, even mid-game and whatever its kind; one that leaves frees its player.
          While Dolphin is closed it keeps the files matching the pads plugged in. It stops nothing and writes only
          Dolphin's controller files.
  play    apply, then start Dolphin (optionally: play "path/to/game"). Not needed with the helper; kept for scripts.

How the live part works: Dolphin reads "is there a Wii Remote here?" only when a game starts, so all four remotes
(and all four GameCube ports) are on from the start. Every button of every player picks its pad by a number the
helper sends through one pretend DSU pad (see Gated); without the helper, the pads written in the file count.

Layouts/<Wiimote|GCPad>/default.ini hold the buttons by position for every game. A game add-on with a
controller.ini (games/<name>-<ID>/, see games.py) becomes the Dolphin profiles <ID>-p1 to <ID>-p4.
"""
import argparse, ctypes, datetime, json, os, re, shutil, subprocess, sys, tempfile, time, traceback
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


def arrived(path):
    """When Windows last connected the device behind a raw-input path (a FILETIME number; 0 if unknown)."""
    inst = path[4:].rsplit("#", 1)[0].replace("#", "\\") if path.startswith("\\\\?\\") else ""
    cm, node = ctypes.WinDLL("cfgmgr32"), wintypes.DWORD()
    if not inst or cm.CM_Locate_DevNodeW(ctypes.byref(node), inst, 0):
        return 0
    class Key(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8), ("pid", wintypes.DWORD)]
    # DEVPKEY_Device_LastArrivalDate
    key = Key(0x83DA6326, 0x97A6, 0x4088, (ctypes.c_ubyte * 8)(0x94, 0x53, 0xA1, 0x92, 0x3F, 0x57, 0x3B, 0x29), 102)
    kind, val, size = wintypes.ULONG(), ctypes.c_ulonglong(), wintypes.ULONG(8)
    if cm.CM_Get_DevNode_PropertyW(node, ctypes.byref(key), ctypes.byref(kind), ctypes.byref(val), ctypes.byref(size), 0):
        return 0
    return val.value


ARRIVALS = {"xinput": [], "ids": {}}  # filled by other_pads(): connection times, for players in the order connected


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
    ARRIVALS["xinput"], ARRIVALS["ids"] = [], {}
    for d in devs:
        if d.kind != 2:  # 2 = HID, so not a mouse or keyboard
            continue
        size, name = wintypes.UINT(1024), ctypes.create_unicode_buffer(1024)
        info(d.handle, 0x20000007, name, ctypes.byref(size))
        data, size = (wintypes.DWORD * 8)(32), wintypes.UINT(32)
        info(d.handle, 0x2000000B, data, ctypes.byref(size))
        vid, pid, usage = data[2], data[3], data[5]
        if usage in (0x00040001, 0x00050001):  # joystick, gamepad
            if "IG_" in name.value.upper():  # an Xbox-type pad's own HID face
                ARRIVALS["xinput"].append(arrived(name.value))
                continue
            out.append("%04x:%04x" % (vid, pid))
            ARRIVALS["ids"].setdefault(out[-1], []).append(arrived(name.value))
    return out


def in_connect_order(players, ids):
    """Connected players sorted by when each pad connected. XInput gives the lowest free slot to the pad that
    arrives, so slot order is arrival order; Dolphin numbers pads of the same name itself (SDL/0, SDL/1), and
    that is taken as arrival order too (not guaranteed for two identical pads)."""
    xin = sorted(ARRIVALS["xinput"])
    times = {}
    for i in set(ids):
        name = OFFICIAL.get(i) or i
        times.setdefault(name, []).extend(ARRIVALS["ids"].get(i, []))
    def when(entry):
        dev = entry[0][0]
        kind, n, name = dev.split("/", 2)
        if kind == "XInput":
            return xin[int(n)] if int(n) < len(xin) else 0
        t = sorted(times.get(name, []))
        return t[int(n)] if int(n) < len(t) else 0
    on = [p for p in players if p[1]]
    if not on or any(when(p) == 0 for p in on):
        return players  # a time is missing: keep the usual order
    return sorted(on, key=when) + [p for p in players if not p[1]]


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
        shutil.rmtree(tmp, ignore_errors=True)
    return sorted({n.strip() for n in names})


def name_pads(dol, ids, learned, ask=True):
    """USB ids -> SDL names. Asks Dolphin once for a pad it has not met, and remembers the answer.
    A pad that could not be named is remembered as None, so the shortcut doesn't ask again on every start
    (a 12-second wait); players_now(retry=True), used by Install.bat, asks again.
    ask=False (the helper): never open Dolphin to ask; the helper learns the name from Dolphin's log instead."""
    if ask and any(i not in OFFICIAL and i not in learned for i in ids):
        known = list(OFFICIAL.values()) + [v for v in learned.values() if v]
        new = [d.split("/", 2)[2] for d in scan(dol) if d.startswith("SDL/")]
        new = [n for n in new if n not in known and not re.search("x-?box|xinput", n, re.I)]
        unknown = sorted({i for i in ids if i not in OFFICIAL and i not in learned})
        if len(set(new)) == 1 == len(unknown):
            learned[unknown[0]] = new[0]
        else:
            learned.update(dict.fromkeys(unknown))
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


# Live players. While Dolphin is open, `pads.py watch` tells it which controller is which player through one
# pretend DSU pad (virtual_pad.py): its four direction buttons, held part-way, carry a code per player and Cross
# says the helper is there. Every button of a player picks its controller by that code (Gated), so a controller
# that connects mid-game becomes the next free player at once, whatever kind it is. Without the helper the
# buttons fall back to the controllers written in the file.
SIGNAL = "DSUClient/0/players"
SIGNAL_PORT = 26790
SLOT_CH = ("Pad W", "Pad S", "Pad E", "Pad N")
ALIVE = "`%s:Cross` > 0.5" % SIGNAL
STEP = 3  # a code is sent as code * STEP / 255


def universe(learned=()):
    """Controller names that get a code, in a fixed order: the official ones, then the ones learned on this PC."""
    out = []
    for n in [x for x in LATE if x != JOYCONS[1]] + [v for v in (learned.values() if isinstance(learned, dict) else learned) if v]:
        if n not in out and n not in JOYCONS[1:] and n not in ("left", "right") and len(out) < 20:
            out.append(n)
    return out


def code(dev, names):
    """XInput/2/Gamepad -> 3; SDL/1/<name> -> 5 + 4 * place of name + 1. 0 = not one we can signal."""
    m = re.fullmatch(r"(XInput|SDL)/(\d+)/(.+)", dev)
    if not m or int(m[2]) > 3:
        return 0
    if m[1] == "XInput":
        return 1 + int(m[2]) if m[3] == "Gamepad" else 0
    name = JOYCONS[0] if m[3] in JOYCONS else m[3]
    return 5 + 4 * names.index(name) + int(m[2]) if name in names else 0


def group(c, names):
    """code -> the device names of that controller (two for a Joy-Con pair, under either SDL name)."""
    if 1 <= c <= 4:
        return ["XInput/%d/Gamepad" % (c - 1)]
    name, i = names[(c - 5) // 4], (c - 5) % 4
    return ["SDL/%d/%s" % (i, x) for x in (JOYCONS if name == JOYCONS[0] else (name,))]


def any_of(parts):
    parts = [p for p in parts if p]
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else " | ".join("(%s)" % p if "&" in p else p for p in parts)


class Fixed:
    """One player's controllers, written straight into the file."""
    def __init__(self, devices):
        self.devices = list(devices)

    def first(self):
        return self.devices[0]

    def join(self, one, keep=None, live=True):
        """one(device) -> expression; keep(device) -> False to leave it out. -> expression for the player or None."""
        return any_of(one(d) for d in self.devices if not keep or keep(d))


class Gated(Fixed):
    """One player whose controller the helper picks while Dolphin runs. devices = the fallback without it."""
    def __init__(self, slot, names, devices, seen=()):
        """seen: names of controllers this PC has had; up to four of those can join, one of each other kind."""
        super().__init__(devices)
        self.slot, self.names = slot, names
        codes = list(range(1, 5)) + [5 + 4 * k + i for k, n in enumerate(names) for i in range(4 if n in seen else 1)]
        self.cands = [(c, group(c, names)) for c in codes]

    def join(self, one, keep=None, live=True):
        fallback = super().join(one, keep)
        leaves = [(c, any_of(one(d) for d in devs if not keep or keep(d))) for c, devs in self.cands]
        leaves = [(c, e) for c, e in leaves if e]
        if not live or not leaves:  # outputs (rumble) cannot be switched by an expression
            return fallback
        var = "$p%d" % (self.slot + 1)  # the code, read once per expression (variables keep it short)

        def tree(part):  # a binary search on the code: a few comparisons per button, however many controllers
            if len(part) == 1:
                c, e = part[0]
                return "if((%s > %g) & (%s < %g), %s, 0)" % (var, c - .5, var, c + .5, e)
            m = len(part) // 2
            return "if(%s < %g, %s, %s)" % (var, part[m][0] - .5, tree(part[:m]), tree(part[m:]))
        return "if(%s, ((%s = `%s:%s` * %g), %s), %s)" % (
            ALIVE, var, SIGNAL, SLOT_CH[self.slot], 255 / STEP, tree(leaves), fallback or "0")


def gate(players, names, seen=()):
    """assign() result -> the same players, each following the helper (and falling back to these controllers)."""
    return [(Gated(k, names, devs, seen), on) for k, (devs, on) in enumerate(players)]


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
# Many Switch-style pads become an Xbox 360 pad over a USB cable. XInput then reports buttons by position, so the
# letters on the pad come out swapped. Nothing in XInput tells the two apart: Install.bat asks (ask_letters).
XINPUT_NINTENDO = False


def pad_name(dev, name, rename=None):
    """Input name on one device. A Nintendo pad's letters sit swapped against position (its A is on the right),
    so the button labelled A is Wii A, the one labelled B is Wii B."""
    name = (rename or {}).get(name, name)
    swap = "Nintendo" in dev or (XINPUT_NINTENDO and dev.startswith("XInput/"))
    return NINTENDO_SWAP.get(name, name) if swap else name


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


DPAD = ("D-Pad/Up", "D-Pad/Down", "D-Pad/Left", "D-Pad/Right")
WAKE_POLLS = 20  # how long the pointer leaves the screen to wake a game's pointer; Dolphin polls a remote about 200 times a second


def pointer_hide(src, rename, keyboard):
    """Dolphin variables belong to one remote. Update them once per IR poll, in order."""
    src = src if isinstance(src, Fixed) else Fixed(src)

    def inputs(names):
        return src.join(lambda d: " | ".join("`%s:%s`" % (d, pad_name(d, x, rename)) for x in names)) or "0"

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
            # A stick click in mouse mode switches to the controller and shows the pointer (centred by
            # IR/Recenter): the mouse may have parked it off the picture, so hiding it there took two clicks.
            "$wasmouse = $mouse",
            "$mouse = if($down | $reset | $moving, 0, $activity | $mouse)",
        ]
    # Some games (Rhythm Heaven's level select) hide their own pointer when the D-pad is used, and bring it back
    # only when the pointer comes back onto the screen. So after a D-pad press, the next stick click, stick push or
    # mouse use takes the pointer away for a moment ($gap, in IR polls) and back, instead of hiding it.
    arrows = [keyboard[k] for k in DPAD if isinstance(keyboard, dict) and "`" in keyboard.get(k, "")]
    dpad = " | ".join([inputs(SLOT_CH)] + [re.sub("`([^`]+)`", lambda m: "`%s:%s`" % (KEYBOARD, m[1]), a) for a in arrows])
    steps += [
        "$dpad = (%s)" % dpad,
        "$wake = $stale & $visible & ($press | $moving%s)" % (" | $activity" if keyboard else ""),
        "$stale = if($wake, 0, $stale | ($dpad & $visible))",
    ]
    # A stick can wake the initial hidden state, never an explicit hide.
    # Wait for neutral after a reset, even in absolute position mode. A stick click does not wait: clicking
    # while pushing the stick shows the pointer and moves it at once (it sits at the centre while the click is held).
    steps += [
        "$blocked = ($reset | $blocked) & ((%s) > 0.25)" % inputs(POINTER),
        "$locked = if($press, $visible, $locked)",
        "$visible = if($press, !$visible | $wake%s, $visible | ($moving & !$locked)%s)" %
        ((" | $wasmouse", " | $mouse") if keyboard else ("", "")),
        "$gap = if($wake, %d, if($gap > 0, $gap - 1, 0))" % WAKE_POLLS,
    ]
    return ", ".join("(%s)" % s for s in steps) + ", !$visible | ($gap > 0)"


def expand(layout, kind, devices, connected=True, rename=None, keyboard=None, pointer="travel"):
    """Layout lines for one player, with every button pointing at that player's device(s).
    devices: a list, or a Gated (the helper picks the controller live).
    keyboard: the keys of read_keyboard(); they are added next to the pad buttons (player 1 with no pad)."""
    src = devices if isinstance(devices, Fixed) else Fixed(devices)
    out, keyboard = [("Device", src.first())], keyboard or {}
    for key, val in layout:
        keep = has_gyro if key.startswith(MOTION) else None
        if "`" in val:
            if key in IR_DIRS:
                val = re.sub("`([^`]+)`", lambda m: "deadzone(%s, %s)" % (m[0], STICK_DEAD), val)
            def one(d, tpl=val):
                return re.sub("`([^`]+)`", lambda m: "`%s:%s`" % (d, pad_name(d, m[1], rename)), tpl)
            val = src.join(one, keep, live=not key.startswith("Rumble/"))
            if val is None:
                continue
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
                stick = src.join(lambda d: " | ".join("deadzone(`%s:%s`, %s)" % (d, pad_name(d, x, rename), STICK_DEAD)
                                                      for x in POINTER))
                val += " | ((%s) > 0.01) | !$visible" % stick
                if keyboard:
                    val += " | $mouse"
        elif key.startswith(MOTION) and not src.join(lambda d: d, keep):
            continue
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
            out.append(("IR/Hide", pointer_hide(src, rename, keyboard)))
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
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        for tries in range(20):  # Dolphin may be reading the file this moment
            try:
                os.replace(path + ".tmp", path)
                break
            except PermissionError:
                if tries == 19:
                    raise
                time.sleep(0.1)
        changed.append(rel)
    return changed


def running():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Dolphin.exe", "/NH"], capture_output=True,
                       creationflags=0x08000000)  # CREATE_NO_WINDOW: no console flash when started from the shortcut
    return b"Dolphin.exe" in r.stdout  # bytes: the "no tasks" text is in the PC's language


def memo_path(dol):
    return os.path.join(dol, "User", "dolphin-game-setup-pads.json")


def read_memo(dol):
    """{USB id or "name:<name>": controller name or None}: every kind of controller this PC has had."""
    try:
        with open(memo_path(dol), encoding="utf-8") as f:
            learned = json.load(f)
    except (OSError, ValueError):
        return {}  # missing or half-written: learn again
    return learned if isinstance(learned, dict) else {}


def save_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(path + ".tmp", path)


def players_now(dol, remember=True, retry=False, ask=True):
    """Who gets which pad right now. Prints it and remembers names of new pads."""
    learned = read_memo(dol)
    if retry:
        learned = {k: v for k, v in learned.items() if v}
    before = dict(learned)
    ids = other_pads()
    learned.update({i: OFFICIAL[i] for i in ids if i in OFFICIAL})  # seen here: up to four of them can join live
    players = assign(xinput_slots(), name_pads(dol, ids, learned, ask), [v for v in learned.values() if v])
    players = in_connect_order(players, [i for i in ids if i in OFFICIAL])
    if remember and learned != before:
        save_json(memo_path(dol), learned)
    real = [(n, d[0]) for n, (d, on) in enumerate(players, 1) if on]
    if real:
        print("%d controller%s connected:" % (len(real), "" if len(real) == 1 else "s"))
        for n, dev in real:
            print("  player %d: %s" % (n, friendly(dev)))
    else:
        print("No controller connected: player 1 can play on the keyboard and mouse.")
        for kind in ("Wiimote", "GCPad"):
            for line in read_keyboard(kind)[1]:
                print("  %s keys: %s" % ("Wii" if kind == "Wiimote" else "GameCube", line))
    if len(real) < 4:
        print("Players %s are free. A controller you plug in joins as the next free player, even mid-game."
              % ("%d to 4" % (len(real) + 1) if len(real) < 3 else "4"))
    return players


def options_path(dol):
    return os.path.join(dol, "User", "dolphin-game-setup-options.json")


def read_options(dol):
    try:
        with open(options_path(dol), encoding="utf-8") as f:
            o = json.load(f)
        return o if isinstance(o, dict) else {}
    except (OSError, ValueError):
        return {}


def press_a(seconds=20):
    """Waits for A on any Xbox-style pad. -> "xbox" (A came as A), "nintendo" (it came as B) or None."""
    dll, state = ctypes.WinDLL("xinput1_4"), ctypes.create_string_buffer(16)
    end = time.time() + seconds
    while time.time() < end:
        for i in range(4):
            if dll.XInputGetState(i, state) == 0:
                buttons = int.from_bytes(state.raw[4:6], "little")
                if buttons & 0x1000:
                    return "xbox"
                if buttons & 0x2000:
                    return "nintendo"
        time.sleep(0.02)
    return None


def ask_letters(dol):
    """Xbox-style pad connected and someone at the keyboard: one button press tells whose letters it has."""
    opts = read_options(dol)
    if not xinput_slots():
        return opts
    # Only A tells the letters apart: a pad without letters, or with PlayStation symbols, is laid out like an Xbox pad,
    # and the bottom button (or no press) keeps that.
    print("Press the A button on your controller (the button with A printed on it).\n"
          "No A on it? Press the bottom one of the four face buttons, or just wait 20 seconds...", flush=True)
    got = press_a()
    if got is None:
        print("No button press, so the controller keeps its %s letters." % opts.get("xinput_letters", "Xbox"))
        return opts
    print("Got it: %s letters." % ("Nintendo" if got == "nintendo" else "Xbox"))
    if opts.get("xinput_letters") != got:
        opts["xinput_letters"] = got
        with open(options_path(dol) + ".tmp", "w", encoding="utf-8") as f:
            json.dump(opts, f, indent=1)
        os.replace(options_path(dol) + ".tmp", options_path(dol))
    return opts


def friendly(dev):
    """XInput/0/Gamepad -> Xbox-style controller; SDL/0/Nintendo Switch Pro Controller -> the name."""
    kind, _, name = dev.split("/", 2) if dev.count("/") >= 2 else ("", "", dev)
    if kind == "XInput":
        return "Xbox-style controller" + (" with Nintendo letters (A on the right)" if XINPUT_NINTENDO else "")
    return name


def live_setup(user):
    """Dolphin settings the helper needs: the pretend signal pad, and Dolphin's log of controllers coming and going.
    Only these keys change; other DSU servers and log settings stay."""
    path = os.path.join(user, "Config", "DSUClient.ini")
    entry = "players:127.0.0.1:%d;" % SIGNAL_PORT
    old = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
    m = re.search(r"(?im)^\s*Entries\s*=\s*(.*)$", old)
    entries = m[1].strip() if m else ""
    if entry not in entries:
        entries = (entries + ";" if entries and not entries.endswith(";") else entries) + entry
    out = {"DSUClient.ini": {"Server": [("Enabled", "True"), ("Entries", entries)]}}
    path = os.path.join(user, "Config", "Logger.ini")
    verbosity = 0
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            m = re.search(r"(?im)^\s*Verbosity\s*=\s*(\d+)", f.read())
            verbosity = int(m[1]) if m else 0
    out["Logger.ini"] = {"Options": [("WriteToFile", "True"), ("Verbosity", str(max(verbosity, 4)))],
                         "Logs": [("CI", "True")]}  # CI = controller interface: "Added device: ..."
    for rel, sections in out.items():
        p = os.path.join(user, "Config", rel)
        text = ""
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                text = f.read()
        new = merge(text, sections, whole=False)
        if new != text:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(new)


def players_path(dol):
    return os.path.join(dol, "User", "dolphin-game-setup-players.json")


def write_players(dol, players, pointer="travel", backup=None):
    """Write the controller files for these players (assign() format); every player follows the helper live."""
    learned = read_memo(dol)
    names = universe(learned)
    seen = {v for v in learned.values() if v}
    save_json(players_path(dol), [code(d[0], names) if on else 0 for d, on in players])
    user = os.path.join(dol, "User")
    live_setup(user)
    return write(user, build(gate(players, names, seen), pointer=pointer), backup)


def apply(dol, pointer="travel", retry=True, ask=False, scan=True):
    global XINPUT_NINTENDO
    XINPUT_NINTENDO = (ask_letters(dol) if ask else read_options(dol)).get("xinput_letters") == "nintendo"
    top = os.path.join(dol, "User", "Backup-dolphin-game-setup")
    bak = os.path.join(top, datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-pads")
    changed = write_players(dol, players_now(dol, retry=retry, ask=scan), pointer, bak)
    old = sorted(n for n in os.listdir(top) if n.endswith("-pads")) if os.path.isdir(top) else []
    for n in old[1:-9]:  # keep the first backup (the settings from before this setup) and the 9 newest
        shutil.rmtree(os.path.join(top, n), ignore_errors=True)
    if changed:
        print("Controller settings updated (%d files)." % len(changed))
    if os.path.isdir(bak):
        print("Your old settings are saved in Dolphin\\%s, in case you want them back." % os.path.relpath(bak, dol))


# The helper. `pads.py play` runs it for one Dolphin run; `pads.py watch` (no shortcut uses it now) sleeps until this folder's Dolphin
# opens, however Dolphin is opened; then, while Dolphin runs, it gives each controller that connects the next free
# player (through the signal pad, see Gated) and stops when Dolphin closes. While Dolphin is closed it keeps the
# controller files matching what is plugged in, so Dolphin starts with the right players.
GRACE = 4  # seconds after Dolphin opens in which it lists the controllers already there
LEAVE = 1.5  # a controller that comes back within this many seconds keeps its player (Dolphin re-lists them)


def dolphin_process(exe):
    """A handle to a running Dolphin.exe at this exact path (to wait on), or None."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("prio", ctypes.c_long), ("flags", wintypes.DWORD),
                    ("name", ctypes.c_wchar * 260)]
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.OpenProcess.restype = wintypes.HANDLE
    snap, e = k.CreateToolhelp32Snapshot(2, 0), Entry()  # 2 = processes
    e.size, found = ctypes.sizeof(Entry), None
    try:
        ok = k.Process32FirstW(wintypes.HANDLE(snap), ctypes.byref(e))
        while ok and not found:
            if e.name.lower() == "dolphin.exe":
                h = k.OpenProcess(0x00101000, False, e.pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
                if h:
                    buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
                    k.QueryFullProcessImageNameW(wintypes.HANDLE(h), 0, buf, ctypes.byref(n))
                    if os.path.normcase(buf.value) == os.path.normcase(exe):
                        found = h
                    else:
                        k.CloseHandle(wintypes.HANDLE(h))
            ok = k.Process32NextW(wintypes.HANDLE(snap), ctypes.byref(e))
    finally:
        k.CloseHandle(wintypes.HANDLE(snap))
    return found


def still_running(h, ms):
    return ctypes.windll.kernel32.WaitForSingleObject(wintypes.HANDLE(h), ms) == 0x102  # WAIT_TIMEOUT


def newest_arrival():
    """Seconds since Windows last connected any controller (to measure how fast a new one becomes a player)."""
    other_pads()
    t = max(ARRIVALS["xinput"] + [x for v in ARRIVALS["ids"].values() for x in v] + [0])
    return time.time() - (t / 1e7 - 11644473600) if t else None


def read_players(dol):
    try:
        with open(players_path(dol), encoding="utf-8") as f:
            got = json.load(f)
        return [int(c) for c in got][:4] + [0] * (4 - len(got)) if isinstance(got, list) else [0] * 4
    except (OSError, ValueError, TypeError):
        return [0] * 4


def players_of(codes, names):
    """The helper's players -> assign() format, with free players waiting for the next controllers as usual."""
    taken = [group(c, names) for c in codes if c]
    slots = [c - 1 for c in codes if 1 <= c <= 4]
    sdl = [g[0].split("/", 2)[2] for g in taken if g[0].startswith("SDL/")]
    base = assign(slots, [], universe(names))
    seen = {}
    for n in sdl:
        seen[n] = seen.get(n, -1) + 1
    free = iter(d for d, on in base if not on)
    out = []
    for c in codes:
        if c:
            out.append((group(c, names), True))
        else:
            devs = next(free, [])
            # the next controller of a kind already playing has the next number
            out.append(([d if not d.startswith("SDL/") or d.split("/", 2)[2] not in seen else
                         "SDL/%d/%s" % (seen[d.split("/", 2)[2]] + 1, d.split("/", 2)[2]) for d in devs], False))
    return out


class Players:
    """Who is which player while Dolphin runs, from Dolphin's log lines "Added device: ..." / "Removed device: ...".
    A controller that connects gets the lowest free player; one that leaves frees its player."""
    def __init__(self, codes, names, learned, t0):
        self.codes, self.names, self.learned, self.t0 = list(codes), names, learned, t0
        self.present, self.gone, self.order, self.new_kinds = set(), {}, [], []

    def feed(self, lines, now):
        """-> list of messages; self.codes is updated."""
        out = []
        for line in lines:
            m = re.search(r"(Added|Removed) device: ((XInput|SDL)/\d+/.+?)\s*$", line)
            if not m or (m[3] == "SDL" and re.search("x-?box|xinput", m[2], re.I)):
                continue
            c = code(m[2], self.names)
            if not c:
                name = m[2].split("/", 2)[2]
                if m[3] == "SDL" and name not in self.learned.values():
                    self.learned["name:" + name] = name  # a new kind: it can join from the next time Dolphin opens
                    self.new_kinds.append(name)
                    out.append("New kind of controller: %s (it gets a player the next time Dolphin opens)" % name)
                continue
            if m[1] == "Added":
                self.present.add(c)
                self.gone.pop(c, None)
                if c not in self.order:
                    self.order.append(c)
            else:
                self.present.discard(c)
                self.gone[c] = now
        for k, c in enumerate(self.codes):
            if c and ((c in self.gone and now - self.gone[c] > LEAVE) or
                      (now - self.t0 > GRACE and c not in self.present and c not in self.gone)):
                self.codes[k] = 0
                out.append("player %d is free (%s left)" % (k + 1, friendly(group(c, self.names)[0])))
        if now - self.t0 > GRACE:
            for c in self.order:
                if c in self.present and c not in self.codes and 0 in self.codes:
                    k = self.codes.index(0)
                    self.codes[k] = c
                    out.append("player %d: %s" % (k + 1, friendly(group(c, self.names)[0])))
            self.order = [c for c in self.order if c in self.present]
        return out


def session(dol, proc, log, pos):
    """While Dolphin runs: follow its log of controllers and send who is which player."""
    from virtual_pad import VirtualPads
    learned = read_memo(dol)
    names = universe(learned)
    try:
        sig = VirtualPads(SIGNAL_PORT, every=0.05)
    except OSError as e:  # another program holds the port: the files from last time still work
        print("Helper cannot listen on port %d (%s); players stay as Dolphin started." % (SIGNAL_PORT, e))
        while still_running(proc, 1000):
            pass
        return
    sig.plug(0)
    track = Players(read_players(dol), names, learned, time.time())
    print("%s Dolphin opened; players: %s" % (time.strftime("%H:%M:%S"), track.codes))

    def send():
        sig.level(0, "Cross", 255)
        for k, c in enumerate(track.codes):
            sig.level(0, SLOT_CH[k], c * STEP)
    send()
    try:
        while still_running(proc, 50):
            try:
                with open(log, "rb") as f:
                    f.seek(pos)
                    data = f.read()
            except OSError:
                data = b""
            data = data[:data.rindex(b"\n") + 1] if b"\n" in data else b""
            pos += len(data)
            before = list(track.codes)
            for msg in track.feed(data.decode("utf-8", "replace").splitlines(), time.time()):
                if msg.startswith("player") and ":" in msg:
                    ago = newest_arrival()
                    msg += " (%.1f s after Windows connected it)" % ago if ago is not None and ago < 60 else ""
                print(time.strftime("%H:%M:%S"), msg)
            if track.new_kinds:
                save_json(memo_path(dol), learned)
                track.new_kinds = []
            if track.codes != before:
                send()
                try:  # for the next game started in this Dolphin: rumble and the fallback follow too
                    write_players(dol, players_of(track.codes, names))
                except OSError as e:
                    print("Could not update the controller files: %s" % e)
    finally:
        sig.close()
        print("%s Dolphin closed" % time.strftime("%H:%M:%S"))


def trim():
    """Give back memory not needed while waiting (Windows pages it back in if it is needed again)."""
    k = ctypes.windll.kernel32
    k.SetProcessWorkingSetSize(wintypes.HANDLE(k.GetCurrentProcess()), ctypes.c_size_t(-1), ctypes.c_size_t(-1))


def watch(dol, start=None):
    """start = a function that opens Dolphin: help just that one run, then quit (`play`)."""
    if not start and not os.environ.get("DOLPHIN_GAME_SETUP_HELPER"):
        # Started through the py launcher (pyw.exe), which would stay open beside us all day: run on our own.
        os.environ["DOLPHIN_GAME_SETUP_HELPER"] = "1"
        subprocess.Popen([sys.executable, os.path.abspath(sys.argv[0])] + sys.argv[1:], cwd=REPO, close_fds=True,
                         creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        return
    if not single_run("dolphin-game-setup-watch"):
        if start:
            start()  # an always-on helper is already there
        return  # already running
    logs = os.path.join(dol, "User", "Logs")
    os.makedirs(logs, exist_ok=True)
    mine = os.path.join(logs, "dolphin-game-setup-helper.log")
    if os.path.isfile(mine) and os.path.getsize(mine) > 1 << 20:
        os.replace(mine, mine + ".old")
    sys.stdout = sys.stderr = open(mine, "a", encoding="utf-8", buffering=1)
    print("%s helper started for %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), dol))
    exe, log = os.path.join(dol, "Dolphin.exe"), os.path.join(logs, "dolphin.log")
    size = lambda: os.path.getsize(log) if os.path.isfile(log) else 0
    last, pos = None, size()
    live_setup(os.path.join(dol, "User"))
    code_files = [os.path.join(REPO, "scripts", n) for n in ("pads.py", "virtual_pad.py", "games.py", "dolphin_settings.py")]
    stamp = lambda: [os.path.getmtime(p) if os.path.isfile(p) else 0 for p in code_files]
    started = stamp()
    if start:
        start()
    while True:
        if stamp() != started:  # updated (Install.bat run again, or a new download): run the new code
            print("%s scripts changed: restarting the helper" % time.strftime("%H:%M:%S"))
            for h in single_run.keep:
                ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(h))
            subprocess.Popen([sys.executable, os.path.abspath(sys.argv[0])] + sys.argv[1:], cwd=REPO, creationflags=0x08000000)
            return
        proc = dolphin_process(exe)
        if proc:
            try:
                session(dol, proc, log, pos)
            except Exception:
                traceback.print_exc()
                while still_running(proc, 1000):
                    pass
            ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(proc))
            time.sleep(1)  # Dolphin writes its own files as it closes
            last = None
            if size() > 2 << 20:  # Dolphin only adds to its log
                os.replace(log, log + ".old")
            pos = size()
            trim()
            if start:
                return
            continue
        if start:  # it closed before it could be seen
            return
        try:
            now = (tuple(xinput_slots()), tuple(sorted(other_pads())))
            if now != last:
                apply(dol, retry=False, scan=False)
                last = now
                trim()
        except Exception:
            traceback.print_exc()
            last = None
            time.sleep(10)
        pos = size()
        time.sleep(1)


def windowless(dol):
    """Started by pythonw.exe (the Desktop shortcut): there is no console, so keep a log and show problems."""
    os.makedirs(os.path.join(dol, "User", "Logs"), exist_ok=True)
    sys.stdout = sys.stderr = open(os.path.join(dol, "User", "Logs", "dolphin-game-setup.log"), "w", encoding="utf-8")


def message(text):
    ctypes.windll.user32.MessageBoxW(None, text, "Dolphin plug and play", 0x30)  # 0x30 = warning icon


def main():
    try:
        run()
    except SystemExit as e:
        if sys.__stdout__ is None and isinstance(e.code, str):
            text = e.code.replace("ERROR: ", "")  # Python writes e.code to the log as it exits
            message(text[:1].upper() + text[1:])
        raise
    except Exception:
        if sys.__stdout__ is not None:
            raise
        traceback.print_exc()  # goes to the log if windowless() ran
        message("Something went wrong, so Dolphin did not start: %s\n\nTry the Desktop shortcut again. "
                "If that fails, double-click Install.bat again." % traceback.format_exc(limit=0).strip())
        sys.exit(1)


def single_run(name="dolphin-game-setup-play"):
    """Two quick double-clicks would start two runs that write the same files. True if this is the only one."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    single_run.keep = getattr(single_run, "keep", []) + [k.CreateMutexW(None, False, name)]
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def run():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dol")
    ap.add_argument("cmd", choices=["list", "apply", "play", "watch"])
    ap.add_argument("game", nargs="?")
    ap.add_argument("--pointer", choices=("travel", "position"), default="travel")
    a = ap.parse_args()
    dol = dol_dir(a)
    if sys.__stdout__ is None and a.cmd != "watch":
        windowless(dol)
    if a.cmd == "list":
        players_now(dol, retry=True)
        return
    if a.cmd == "watch":
        watch(dol)
        return
    if a.cmd == "play" and not single_run():
        return
    if running():
        die("Dolphin is already open. Close it first, then start it again so every controller gets a player."
            if a.cmd == "play" else "close Dolphin first: it writes its own controller files when it closes")
    if a.cmd != "play":
        apply(dol, a.pointer)
        return
    try:
        apply(dol, a.pointer, retry=False)
    except (Exception, SystemExit):
        # Never block playing: the controller files from last time still work.
        traceback.print_exc()
        if sys.__stdout__ is None:
            message("Could not set up the controllers this time (details in Dolphin\\User\\Logs\\dolphin-game-setup.log). "
                    "Dolphin starts with the controllers from last time.")
    def start():
        subprocess.Popen([os.path.join(dol, "Dolphin.exe")] + (["-e", a.game] if a.game else []), cwd=dol)
        for _ in range(50):  # until Windows lists it
            if running():
                break
            time.sleep(0.1)
    watch(dol, start)  # returns when Dolphin closes


if __name__ == "__main__":
    main()
