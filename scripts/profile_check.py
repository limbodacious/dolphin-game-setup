"""profile_check.py - finds mistakes inside Dolphin controller profiles. Used by dolphin_settings.py check.

The names below are the ones Dolphin 2609b defines in Core/HW/WiimoteEmu, Core/HW/GCPadEmu and
InputCommon/ControllerInterface. Dolphin ignores a name it does not know, without any message.
"""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DIRS = "Up|Down|Left|Right"
STICK = r"(%s|Modifier)|(Dead Zone|Virtual Notches|Gate Size|Calibration|Center|Enabled)" % DIRS
TILT = "(Forward|Backward|Left|Right|Modifier)|(Dead Zone|Angle|Velocity)"
SWING = "(%s|Forward|Backward)|(Dead Zone|Distance|Speed|Return Speed|Angle)" % DIRS
SHAKE = "(X|Y|Z)|(Dead Zone|Intensity|Frequency)"
ACCEL = "(%s|Forward|Backward)|(Enabled)" % DIRS
GYRO = "(Pitch Up|Pitch Down|Roll Left|Roll Right|Yaw Left|Yaw Right)|(Dead Zone|Calibration Period|Enabled)"
TRIGGERS = "(L|R|L-Analog|R-Analog)|(Threshold|Dead Zone)"
# group -> "(controls)|(settings)". Controls take a button; settings take a number or True/False.
GROUPS = {"Wiimote": {
    "Buttons": "(A|B|1|2|-|\\+|Home)", "D-Pad": "(%s)" % DIRS, "Tilt": TILT, "Swing": SWING, "Shake": SHAKE,
    "IR": "(%s|Hide|Recenter|Relative Input Hold)|(Vertical Offset|Total Yaw|Total Pitch|Relative Input|Auto-Hide|"
          "Dead Zone|Calibration|Center|Enabled)" % DIRS,
    "IMUIR": "(Recenter)|(Total Yaw|Accelerometer Influence|Enabled)", "IMUAccelerometer": ACCEL, "IMUGyroscope": GYRO,
    "IRPassthrough": r"(Object [1-4] (X|Y|Size))|(Enabled)", "Rumble": "(Motor)",
    "Extension": "(Attach MotionPlus)", "Options": "()|(Speaker Pan|Battery|Upright Wiimote|Sideways Wiimote)",
    "Hotkeys": "(Sideways Toggle|Upright Toggle|Sideways Hold|Upright Hold)",
    "Nunchuk/Buttons": "(C|Z)", "Nunchuk/Stick": STICK, "Nunchuk/Tilt": TILT, "Nunchuk/Swing": SWING,
    "Nunchuk/Shake": SHAKE, "Nunchuk/IMUAccelerometer": ACCEL,
    "Classic/Buttons": "(A|B|X|Y|ZL|ZR|-|\\+|Home)", "Classic/Left Stick": STICK, "Classic/Right Stick": STICK,
    "Classic/Triggers": TRIGGERS, "Classic/D-Pad": "(%s)" % DIRS,
}, "GCPad": {
    "Buttons": "(A|B|X|Y|Z|Start)", "Main Stick": STICK, "C-Stick": STICK, "Triggers": TRIGGERS,
    "D-Pad": "(%s)" % DIRS, "Triforce": "(Test|Service|Coin)", "Microphone": "(Button)", "Rumble": "(Motor)",
    "Options": "()|(Always Connected)",
}}
ATTACHMENTS = ["None", "Nunchuk", "Classic", "Guitar", "Drums", "Turntable", "uDraw", "Drawsome", "TaTaCon", "Shinkansen"]
LIMITS = {"IR/Vertical Offset": (-100, 100), "IR/Total Yaw": (0, 360), "IR/Total Pitch": (0, 360),
          "Options/Speaker Pan": (-100, 100), "Options/Battery": (0, 100)}

COMMON = "Pad [NSWE]|Start|Back|Guide|Shoulder [LR]|Thumb [LR]|Trigger [LR]|(Left|Right) [XY][+-]|Motor [LR]|Battery"
BUTTONS = {
    "XInput": "Button [ABXY]|" + COMMON,
    "SDL": r"Button ([ABXYNSWE]|\d+)|Axis \d+[+-]|Hat \d+ [NESW]|Touchpad.*|Paddle .*|Misc.*|(Accel|Gyro).*|Motor|" + COMMON,
    "DSUClient": r"Cross|Circle|Square|Triangle|[LR][123]|Share|Options|PS|Touch .*|(Accel|Gyro) .*|"
                 r"Pad [NSWE]|(Left|Right) [XY][+-]|Battery",
}
UNCHECKED = {"DInput", "WGInput", "Bluetooth", "Pipe"}  # keyboard and others: names differ per device
XINPUT_NAMES = {"Gamepad", "Wheel", "Arcade Stick", "Flight Stick", "Dance Pad", "Guitar", "Drum Kit"}
SDL_NAMES = {"Xbox 360 Controller", "Xbox One Controller", "Xbox Series X Controller", "Xbox One S Controller"}
FUNCTIONS = set("not if abs sin cos tan asin acos atan atan2 sqrt pow min max clamp timer toggle minus plus deadzone "
                "smooth hold tap relative pulse".split())
BOOL = re.compile(r"(?i)true|false|[01]")


def number(text):
    try:
        return float(text)
    except ValueError:
        return None


def check_device(dev, known):
    """-> what is wrong with a device name like XInput/0/Gamepad, or None."""
    m = re.fullmatch(r"(\w+)/(\d+)/(.+)", dev)
    if not m:
        return "device %r is not written as type/number/name, for example XInput/0/Gamepad" % dev
    kind, num, name = m[1], int(m[2]), m[3]
    if kind not in BUTTONS and kind not in UNCHECKED:
        return "device type %r does not exist (use %s)" % (kind, ", ".join(list(BUTTONS) + sorted(UNCHECKED)))
    if kind == "XInput" and (name not in XINPUT_NAMES or num > 3):
        return "device %r does not exist: Xbox-type pads are XInput/0/Gamepad to XInput/3/Gamepad" % dev
    if kind == "SDL" and name not in known:
        return "device %r: no pad with that name has been seen. Plug it in and run: pads.py list" % dev
    return None


def check_expression(expr, device, known):
    """-> list of mistakes in one button expression."""
    out = []
    if expr.count("`") % 2:
        return ["a ` is missing"]
    for name in re.findall(r"`([^`]*)`", expr):
        dev, button = name.rsplit(":", 1) if ":" in name else (device, name)
        if not dev:
            out.append("button %r has no device: the profile has no Device line" % button)
            continue
        if ":" in name:
            wrong = check_device(dev, known)
            if wrong:
                out.append(wrong)
                continue
        kind = dev.split("/")[0]
        if kind in BUTTONS and not re.fullmatch(BUTTONS[kind], button):
            out.append("button %r does not exist on a %s pad" % (button, kind))
    rest = re.sub(r"`[^`]*`", " 1 ", expr)
    if rest.count("(") != rest.count(")"):
        out.append("the brackets do not match")
    rest = re.sub(r"'[^']*'|\$\w+", " 1 ", rest)
    for word, call in re.findall(r"([A-Za-z_]\w*)\s*(\(?)", rest):
        if call and word.lower() not in FUNCTIONS:
            out.append("function %r does not exist" % word)
        elif not call and (not device or device.split("/")[0] in BUTTONS):
            out.append("%r is not a button name (button names go between ` signs)" % word)
    return out


def check_profile(lines, kind, known=()):
    """lines: list of (key, value) from [Profile]. -> (mistakes, number of lines that could not be checked)"""
    out, skipped, seen = [], 0, set()
    known = set(known) | SDL_NAMES
    device = dict((k.lower(), v) for k, v in lines).get("device", "")
    for key, val in lines:
        if key.lower() in seen:
            out.append("%s is there twice; only the last one counts" % key)
        seen.add(key.lower())
        if key == "Device":
            wrong = check_device(val, known)
            if wrong:
                out.append(wrong)
            continue
        if kind == "Wiimote" and key == "Source":
            if val not in ("0", "1", "2"):
                out.append("Source = %s: must be 0 (none), 1 (emulated) or 2 (real Wii Remote)" % val)
            continue
        if kind == "Wiimote" and key == "Extension":
            if val not in ATTACHMENTS:
                out.append("Extension = %s: must be one of %s" % (val, ", ".join(ATTACHMENTS)))
            continue
        base = key[:-6] if key.endswith("/Range") else key
        group, _, name = base.rpartition("/")
        if group not in GROUPS.get(kind, {}):
            if kind not in GROUPS or group.split("/")[0] in ATTACHMENTS[3:]:
                skipped += 1
            else:
                out.append("%s: Dolphin has no control group %r for this pad" % (key, group or name))
                out += ["%s = %s: %s" % (key, val, w) for w in check_expression(val, device, known) if "`" in val]
            continue
        m = re.fullmatch(GROUPS[kind][group], name)
        if not m or not name:
            out.append("%s: Dolphin has no control %r in %s" % (key, name, group))
            out += ["%s = %s: %s" % (key, val, w) for w in check_expression(val, device, known) if "`" in val]
            continue
        if base != key:
            if number(val) is None or not -500 <= number(val) <= 500:
                out.append("%s = %s: must be a number, 100 is normal" % (key, val))
        elif m[1]:
            out += ["%s = %s: %s" % (key, val, w) for w in check_expression(val, device, known)]
            if device.split("/")[0] in UNCHECKED:
                skipped += 1
        elif name in ("Enabled", "Relative Input", "Auto-Hide", "Upright Wiimote", "Sideways Wiimote", "Always Connected"):
            if not BOOL.fullmatch(val) and "`" not in val:
                out.append("%s = %s: must be True or False" % (key, val))
        elif name in ("Calibration", "Center"):
            if any(number(x) is None for x in val.split()):
                out.append("%s = %s: must be numbers" % (key, val))
        elif "`" not in val:
            lo, hi = LIMITS.get(base, (0, 10000))
            if number(val) is None or not lo <= number(val) <= hi:
                out.append("%s = %s: must be a number from %g to %g" % (key, val, lo, hi))
    if not any(k == "Device" for k, _ in lines) and any("`" in v for _, v in lines):
        out.insert(0, "there is no Device line")
    return out, skipped
