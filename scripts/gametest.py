#!/usr/bin/env python3
"""gametest.py - plays a game by itself and reports speed and screenshots. Standard library only.

  gametest.py SOME01 --steps "wait 20; shot; tap 1 Button B; wait 5; shot"

It runs the real Dolphin with a throwaway user folder: your saves, settings and game files are copied in,
nothing is written back. Pretend pads (virtual_pad.py) press the buttons through the real Layouts/.

Steps, separated by ';' (players 1 to 4; buttons by position, e.g. Button A = bottom, Start, Pad N, Trigger R):
  wait 5            seconds; frame times are measured per wait and printed as a speed
  shot [name]       screenshot          tap 1 Button A     press and let go
  hold 1 Trigger R  / release 1 ...     stick 1 Left X 1   -1 to 1
  tap 1 Button A + Button B             both at the same moment (some games insist on that)
  plug 2 / unplug 2 a pad joins or leaves while the game runs
  tilt 1 40         hold the pad with its front edge raised 40 degrees (as in the hands); gyro 1 30 0 0: turn it
"""
import argparse, ctypes, glob, os, re, shutil, statistics, subprocess, sys, tempfile, time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pads
from dolphin_settings import die, dol_dir, game_files, parse_ini
from virtual_pad import VirtualPads

DSU = {"Button A": "Cross", "Button B": "Circle", "Button X": "Square", "Button Y": "Triangle", "Back": "Share",
       "Start": "Options", "Guide": "PS", "Thumb L": "L3", "Thumb R": "R3", "Shoulder L": "L1", "Shoulder R": "R1",
       "Trigger L": "L2", "Trigger R": "R2", "Motor L": "L2", "Motor R": "R2"}
PORTS = {"vpad": 26771, "ctl": 26772}


def tool_header(dol, path):
    r = subprocess.run([os.path.join(dol, "DolphinTool.exe"), "header", "-i", path], capture_output=True, text=True)
    return dict((x.strip() for x in l.split(":", 1)) for l in r.stdout.splitlines() if ":" in l)


def find_game(dol, gid):
    if os.path.isfile(gid):
        return gid
    for _s, key, val in parse_ini(os.path.join(dol, "User", "Config", "Dolphin.ini")):
        if key.lower().startswith("isopath") and key[7:].isdigit():
            for f in glob.glob(os.path.join(glob.escape(val), "**", "*"), recursive=True):
                if f.lower().endswith((".iso", ".rvz", ".wbfs", ".gcm", ".ciso", ".gcz", ".wia")):
                    if tool_header(dol, f).get("Game ID") == gid:
                        return f
    die("no game with ID %s in Dolphin's game folders" % gid)


def make_user(dol, user, plugged, keyboard=False):
    src = os.path.join(dol, "User")
    for d in ("Wii", "GC", "GameSettings", "Cache", "Load"):
        if os.path.isdir(os.path.join(src, d)):
            shutil.copytree(os.path.join(src, d), os.path.join(user, d))
    # The repo's game files win over the installed ones: this is where a change is tried first.
    os.makedirs(os.path.join(user, "GameSettings"), exist_ok=True)
    for f in glob.glob(os.path.join(glob.escape(pads.REPO), "GameSettings", "*.ini")):
        shutil.copy2(f, os.path.join(user, "GameSettings"))
    os.makedirs(os.path.join(user, "Config"))
    for f in ("Dolphin.ini", "GFX.ini"):
        if os.path.isfile(os.path.join(src, "Config", f)):
            shutil.copy2(os.path.join(src, "Config", f), os.path.join(user, "Config", f))
    # A missing Xbox-type pad comes first, as in a real late join.
    players = [(["DSUClient/%d/vpad" % i] if i + 1 in plugged else
                ["XInput/%d/Gamepad" % i, "DSUClient/%d/vpad" % i], i + 1 in plugged) for i in range(4)]
    files = pads.build(players, DSU, keyboard=keyboard)
    files["Dolphin.ini"].update({
        "DSP": [("Volume", "0")], "Interface": [("ConfirmStop", "False"), ("OnScreenDisplayMessages", "True")],
        "Input": [("BackgroundInput", "True")], "General": [("HotkeysRequireFocus", "False")],
        "Display": [("Fullscreen", "False"), ("RenderToMain", "False")]})
    pads.write(user, files)
    cfg = lambda n, secs: pads.write(user, {n: secs})
    cfg("DSUClient.ini", {"Server": [("Enabled", "True"), ("Entries", "".join("%s:127.0.0.1:%d;" % e for e in PORTS.items()))]})
    cfg("Logger.ini", {"Options": [("WriteToFile", "True"), ("Verbosity", "4")], "Logs": [("IOS_WIIMOTE", "True"), ("CI", "True"), ("CORE", "True")]})
    cfg("Hotkeys.ini", {"Hotkeys": [("Device", "DSUClient/0/ctl"), ("General/Take Screenshot", "`Triangle`"), ("General/Exit", "`PS`")]})
    gfx, text = os.path.join(user, "Config", "GFX.ini"), ""
    if os.path.isfile(gfx):
        with open(gfx, encoding="utf-8") as f:
            text = f.read()
    with open(gfx, "w", encoding="utf-8") as f:
        f.write(pads.merge(text, {"Settings": [("LogRenderTimeToFile", "True")]}, whole=False))


def window_titles(pid):
    """Visible windows of one process, as titles. A popup shows up here."""
    u, out = ctypes.WinDLL("user32"), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        owner, title = wintypes.DWORD(), ctypes.create_unicode_buffer(200)
        u.GetWindowThreadProcessId(h, ctypes.byref(owner))
        if owner.value == pid and u.IsWindowVisible(h):
            u.GetWindowTextW(h, title, 200)
            out.append(title.value)
        return True
    u.EnumWindows(each, 0)
    return out


def missing_profiles(user, gid):
    """Profiles the game's files ask for that do not exist. Dolphin would stop on a popup for each one."""
    out = []
    for p in game_files(gid, None, os.path.join(user, "GameSettings")):
        for _s, key, val in parse_ini(p) if os.path.isfile(p) else []:
            m = re.fullmatch(r"(wiimote|pad)profile\d", key.lower())
            if m and val:
                f = os.path.join(user, "Config", "Profiles", {"wiimote": "Wiimote", "pad": "GCPad"}[m[1]], val + ".ini")
                if not os.path.isfile(f):
                    out.append("%s = %s" % (key, val))
    return sorted(set(out))


def speed(user, mark):
    """New frame times since mark -> (text, new mark)."""
    out = []
    for name in ("render_times.txt", "vblank_times.txt"):
        path = os.path.join(user, "Logs", name)
        vals = []
        if os.path.isfile(path):
            with open(path) as f:
                f.seek(mark.get(name, 0))
                for l in f.read().split():
                    try:
                        vals.append(float(l))
                    except ValueError:
                        pass
                mark[name] = f.tell()
        out.append(vals)
    r, v = out
    if len(v) < 30:
        return "no frames"
    txt = "speed %3.0f%%" % (100 * 1001 / 60 / statistics.mean(v))
    if len(r) > 10:
        txt += "  picture %.0f fps, slowest 1%% of frames %.0f ms" % (1000 / statistics.mean(r), sorted(r)[int(len(r) * .99)])
    return txt


def run(dol, game, steps, outdir, plugged, options=(), keyboard=False):
    user = os.path.join(tempfile.mkdtemp(prefix="dolphin-test-"), "User")
    os.makedirs(user)
    make_user(dol, user, plugged, keyboard)
    lost = missing_profiles(user, tool_header(dol, game).get("Game ID", "??????"))
    if lost:
        shutil.rmtree(os.path.dirname(user), ignore_errors=True)
        die("controller profile not found: " + ", ".join(lost))
    vp, ctl = VirtualPads(PORTS["vpad"]), VirtualPads(PORTS["ctl"])
    ctl.plug(0)
    for n in plugged:
        vp.plug(n - 1)
    args = [os.path.join(dol, "Dolphin.exe"), "-u", user, "-b", "-e", game]
    for o in options:
        args += ["-C", o]
    p, mark, shots, results = subprocess.Popen(args), {}, 0, []
    names, t0, seen = set(DSU), time.time(), None
    try:
        vb = os.path.join(user, "Logs", "vblank_times.txt")
        while p.poll() is None and time.time() - t0 < 240 and not (os.path.isfile(vb) and os.path.getsize(vb)):
            time.sleep(0.25)
            titles = window_titles(p.pid)
            if time.time() - t0 > 40 and titles != seen:  # slow start: a popup may be waiting for a click
                seen = titles
                print("%-28s still no picture; open windows: %s" % ("start", " / ".join(titles)))
        print("%-28s %.0f seconds until the first frame" % ("start", time.time() - t0))
        for step in [s.strip() for s in steps.split(";") if s.strip()]:
            word, _, rest = step.partition(" ")
            if p.poll() is not None:
                print("Dolphin stopped by itself (code %s) before: %s" % (p.returncode, step))
                break
            if word == "wait":
                speed(user, mark)
                time.sleep(float(rest))
                s = speed(user, mark)
                results.append(s)
                print("%-28s %s" % (step, s))
            elif word == "shot":
                d, before = os.path.join(user, "ScreenShots"), set(glob.glob(os.path.join(user, "ScreenShots", "**", "*.png"), recursive=True))
                ctl.tap(0, "Triangle")
                end, new = time.time() + 5, set()
                while time.time() < end and not new:
                    time.sleep(0.3)
                    new = set(glob.glob(os.path.join(d, "**", "*.png"), recursive=True)) - before
                time.sleep(0.4)
                shots += 1
                if new:
                    dst = os.path.join(outdir, "%02d%s.png" % (shots, "-" + rest if rest else ""))
                    shutil.copy2(new.pop(), dst)
                    print("%-28s %s" % (step, dst))
                else:
                    print("%-28s no screenshot" % step)
            elif word in ("tilt", "gyro"):
                n, *vals = rest.split()
                getattr(vp, word)(int(n) - 1, *map(float, vals))
                print(step)
            elif word in ("plug", "unplug"):
                getattr(vp, word)(int(rest) - 1)
                print(step)
                time.sleep(2)  # Dolphin looks for new pads once a second
            elif word in ("tap", "hold", "release", "stick"):
                n, what = rest.split(" ", 1)
                if word == "stick":
                    axis, val = what.rsplit(" ", 1)
                    vp.stick(int(n) - 1, axis, float(val))
                else:
                    buttons = [b.strip() for b in what.split("+")]
                    if not all(b in names or b.startswith("Pad ") for b in buttons):
                        die("unknown button in step: " + step)
                    {"tap": vp.tap, "hold": vp.press, "release": vp.release}[word](int(n) - 1, *[DSU.get(b, b) for b in buttons])
                    time.sleep(0.15)
            else:
                die("unknown step: " + step)
        ctl.tap(0, "PS")
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            print("Dolphin did not close by itself; stopped it")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        vp.close()
        ctl.close()
        log = os.path.join(user, "Logs", "dolphin.log")
        if os.path.isfile(log):
            shutil.copy2(log, os.path.join(outdir, "dolphin.log"))
        shutil.rmtree(os.path.dirname(user), ignore_errors=True)
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dol")
    ap.add_argument("game", help="game ID (looked up in Dolphin's game folders) or a file")
    ap.add_argument("--steps", default="wait 30; shot; wait 10; shot")
    ap.add_argument("--pads", default="1", help="players with a pad at the start, e.g. 1,2")
    ap.add_argument("--out", help="folder for screenshots and the log")
    ap.add_argument("--keyboard", action="store_true", help="player 1 also gets keyboard and mouse, as in real play")
    ap.add_argument("-C", action="append", default=[], metavar="System.Section.Key=Value", help="try a setting; the game file wins over it")
    a = ap.parse_args()
    dol = dol_dir(a)
    if pads.running():
        die("close Dolphin first, so the speed numbers mean something")
    out = os.path.abspath(a.out or tempfile.mkdtemp(prefix="dolphin-shots-"))
    os.makedirs(out, exist_ok=True)
    run(dol, find_game(dol, a.game), a.steps, out, {int(x) for x in a.pads.split(",") if x}, a.C, a.keyboard)
    print("files:", out)


if __name__ == "__main__":
    main()
