#!/usr/bin/env python3
"""gametest.py - plays a game by itself and reports speed and screenshots. Standard library only.

  gametest.py SOME01 --steps "wait 20; shot; tap 1 Button B; wait 5; shot"

It runs the real Dolphin with a fresh, retained user folder with project profiles and optional test save,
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
import games, pads
from dolphin_settings import die, dol_dir, game_files, parse_ini
from virtual_pad import VirtualPads

DSU = {"Button A": "Cross", "Button B": "Circle", "Button X": "Square", "Button Y": "Triangle", "Back": "Share",
       "Start": "Options", "Guide": "PS", "Thumb L": "L3", "Thumb R": "R3", "Shoulder L": "L1", "Shoulder R": "R1",
       "Trigger L": "L2", "Trigger R": "R2", "Motor L": "L2", "Motor R": "R2"}
PORTS = {"vpad": 26771, "ctl": 26772}


def tool_header(dol, path):
    r = subprocess.run([os.path.join(dol, "DolphinTool.exe"), "header", "-i", path], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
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


def new_run(root=None):
    root = root or os.path.join(pads.REPO, ".cache", "runs")
    os.makedirs(root, exist_ok=True)
    return tempfile.mkdtemp(dir=root, prefix="run-")


SAVE_FILES = {"RMGE01": ("524d4745", "GameData.bin"), "SOME01": ("534f4d45", "Riq.dat")}


def make_user(dol, user, plugged, keyboard=False, save=None, real=False, pointer="travel", gid="RMGE01"):
    os.makedirs(user)
    if save:
        if gid not in SAVE_FILES:
            die("--save supports only US Galaxy and Rhythm Heaven Fever")
        title, filename = SAVE_FILES[gid]
        data = os.path.join(user, "Wii", "title", "00010000", title, "data")
        os.makedirs(data)
        for name in ("banner.bin", filename):
            shutil.copy2(os.path.join(save, name), data)
    os.makedirs(os.path.join(user, "GameSettings"))
    for g in games.load():
        with open(os.path.join(user, "GameSettings", g["id"] + ".ini"), "w", encoding="utf-8") as f:
            f.write(games.game_ini(g))
    # A missing Xbox-type pad comes first, as in a real late join.
    players = [(["DSUClient/%d/vpad" % i] if i + 1 in plugged else
                ["XInput/%d/Gamepad" % i, "DSUClient/%d/vpad" % i], i + 1 in plugged) for i in range(4)]
    if real:
        players = pads.players_now(dol, remember=False)
    files = pads.build(players, None if real else DSU, keyboard=keyboard, pointer=pointer)
    files["Dolphin.ini"]["Analytics"] = [("PermissionAsked", "True"), ("Enabled", "False")]
    if real:
        pads.write(user, files)
        return
    files["Dolphin.ini"].update({
        "DSP": [("Volume", "0")], "Interface": [("ConfirmStop", "False"), ("OnScreenDisplayMessages", "True")],
        "Input": [("BackgroundInput", "True")], "General": [("HotkeysRequireFocus", "False")],
        "Display": [("Fullscreen", "False"), ("RenderToMain", "False")]})
    pads.write(user, files)
    cfg = lambda n, secs: pads.write(user, {n: secs})
    cfg("DSUClient.ini", {"Server": [("Enabled", "True"), ("Entries", "".join("%s:127.0.0.1:%d;" % e for e in PORTS.items()))]})
    cfg("Logger.ini", {"Options": [("WriteToFile", "True"), ("Verbosity", "4")], "Logs": [("IOS_WIIMOTE", "True"), ("CI", "True"), ("CORE", "True")]})
    cfg("Hotkeys.ini", {"Hotkeys": [("Device", "DSUClient/0/ctl"), ("General/Take Screenshot", "`Triangle`"), ("General/Exit", "`PS`")]})
    cfg("GFX.ini", {"Settings": [("LogRenderTimeToFile", "True")]})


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


def run(dol, game, steps, outdir, plugged, options=(), keyboard=False, save=None, real=False, pointer="travel"):
    outdir = new_run(outdir)
    user = os.path.join(outdir, "User")
    print("Test folder:", outdir, flush=True)
    gid = tool_header(dol, game).get("Game ID", "??????")
    make_user(dol, user, plugged, keyboard, save, real, pointer, gid)
    lost = missing_profiles(user, gid)
    if lost:
        die("controller profile not found: " + ", ".join(lost))
    args = [os.path.join(dol, "Dolphin.exe"), "-u", user, "-b", "-e", game]
    if real:
        return subprocess.call(args)
    vp, ctl = VirtualPads(PORTS["vpad"]), VirtualPads(PORTS["ctl"])
    ctl.plug(0)
    for n in plugged:
        vp.plug(n - 1)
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
        for step in steps.split(";") if isinstance(steps, str) else steps:
            step = step.strip()
            if not step:
                continue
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
                if rest and not re.fullmatch(r"[A-Za-z0-9_-]+", rest):
                    die("use letters, numbers, hyphens or underscores in shot names")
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
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dol")
    ap.add_argument("--pointer", choices=("travel", "position"), default="travel")
    ap.add_argument("--real", action="store_true", help="play manually with physical pads and keyboard")
    ap.add_argument("--save", help="directory containing extracted US Galaxy or Rhythm Heaven Fever save files")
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
    game = find_game(dol, a.game)
    result = run(dol, game, a.steps, a.out, {int(x) for x in a.pads.split(",") if x},
                 a.C, a.keyboard or a.real, a.save, a.real, a.pointer)
    if a.real:
        sys.exit(result)


if __name__ == "__main__":
    main()
