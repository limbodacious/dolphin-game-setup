#!/usr/bin/env python3
"""specs.py - reads this PC's parts and says which settings suit it for ONE game. Windows, standard library only.

  specs.py            show the PC
  specs.py SOME01     show the PC and the advice for that game

The advice is a starting point made from rules. Only a measured run (gametest.py) shows the real speed.
Dolphin's own file for the game always wins: it holds fixes for that game.
"""
import argparse, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dolphin_settings import LEGACY, die, dol_dir, game_files, parse_ini

PS = ("$c=Get-CimInstance Win32_Processor|Select -First 1;$s=Get-CimInstance Win32_ComputerSystem;"
      "@{cpu=$c.Name.Trim();cores=$c.NumberOfCores;threads=$c.NumberOfLogicalProcessors;mhz=$c.MaxClockSpeed;"
      "ram=[math]::Round($s.TotalPhysicalMemory/1GB);gpus=@(Get-CimInstance Win32_VideoController|"
      "%{@{name=$_.Name;w=$_.CurrentHorizontalResolution;h=$_.CurrentVerticalResolution;hz=$_.CurrentRefreshRate}})}"
      "|ConvertTo-Json -Depth 3 -Compress")
STRONG = r"GeForce|\bRTX\b|\bGTX\b|Radeon (RX|Pro)|\bArc\b.*[AB]\d{3}"
WEAK = r"Intel.*\bU?HD\b|GMA|Basic (Display|Render)|GeForce (GT |MX1|9|8|7|6)|Radeon (R[2-5]|HD)"
DEFAULTS = {"cputhread": "False", "internalresolution": "1", "msaa": "1", "ssaa": "False", "maxanisotropy": "-1",
            "waitforshadersbeforestarting": "False", "vsync": "False", "enablepixellighting": "False"}


def read_pc():
    r = subprocess.run(["powershell", "-NoProfile", "-Command", PS], capture_output=True, text=True, timeout=60)
    if not r.stdout.strip().startswith("{"):
        die("Windows did not answer the question about the PC's parts: %s" % r.stderr.strip()[:200])
    return rate(json.loads(r.stdout))


def rate(pc):
    """Adds a rough class for processor and graphics: 0 weak, 1 middle, 2 strong."""
    def gpu_class(name):
        return 0 if re.search(WEAK, name, re.I) else 2 if re.search(STRONG, name, re.I) else 1
    best = max(pc["gpus"], key=lambda g: gpu_class(g["name"]))
    screen = next((g for g in pc["gpus"] if g.get("h")), {})
    pc["gpu"], pc["gpu_class"] = best["name"], gpu_class(best["name"])
    pc["w"], pc["h"], pc["hz"] = (screen.get(k) or 0 for k in ("w", "h", "hz"))
    pc["cpu_class"] = 0 if pc["cores"] <= 2 or pc["mhz"] < 2000 else 2 if pc["cores"] >= 6 and pc["mhz"] >= 3000 else 1
    return pc


def base_value(user, section, key):
    """The value from the user's own Dolphin settings, or None. Only ever asked for the keys named in advice()."""
    system, sec = next(k for k, v in LEGACY.items() if v == section)
    path = os.path.join(user, "Config", {"Main": "Dolphin.ini", "GFX": "GFX.ini"}[system])
    if os.path.isfile(path):
        for s, k, v in parse_ini(path):
            if (s.lower(), k.lower()) == (sec.lower(), key.lower()):
                return v
    return None


def advice(pc, shipped, base):
    """-> (lines to add, lines Dolphin's own file decides, what to try when too slow)
    shipped: {(section, key) in lower case: value}; base(section, key): the user's global value or None."""
    cpu, gpu = pc["cpu_class"], pc["gpu_class"]
    res = {0: 1, 1: 2, 2: max(2, round((pc["h"] or 1080) / 360))}[gpu]
    chip = ("weak", "middle", "strong")[gpu]
    want = [("Core", "CPUThread", "True", "two threads instead of one; the biggest gain on any PC. Remove it if the game freezes"),
            ("Video_Settings", "InternalResolution", str(res),
             "%s graphics chip and a screen %s pixels high" % (chip, pc["h"] or "of unknown height, taken as 1080")),
            ("Video_Settings", "WaitForShadersBeforeStarting", "True", "builds shaders before the start, so less stutter in play")]
    if gpu < 2:
        want += [("Video_Settings", "MSAA", "1", "edge smoothing costs too much on this graphics chip"),
                 ("Video_Settings", "SSAA", "False", "full smoothing costs too much on this graphics chip"),
                 ("Video_Settings", "EnablePixelLighting", "False", "costs graphics power")]
    if cpu == 0 or gpu == 0:
        want.append(("Video_Hardware", "VSync", "False", "on a slow PC it turns a small dip into a big one"))
    if gpu == 2:
        want += [("Video_Settings", "MSAA", "4", "smooth edges; this graphics chip can afford it"),
                 ("Video_Enhancements", "MaxAnisotropy", "4", "sharper floors (16x); this graphics chip can afford it")]
    add, decided = [], []
    for sec, key, val, why in want:
        k = (sec.lower(), key.lower())
        if k in shipped:
            decided.append((sec, key, shipped[k]))
            continue
        now = base(sec, key) or DEFAULTS[key.lower()]
        if now.lower() != val.lower():
            add.append((sec, key, val, why))
    slow = [("Video_Hacks", [("EFBAccessEnable", "False")], "can break pointers and some effects"),
            ("Core", [("OverclockEnable", "True"), ("Overclock", "0.75")], "the game itself may drop frames"),
            ("Video_Hacks", [("VISkip", "True")], "keeps the sound smooth but the picture skips")]
    slow = [s for s in slow if not any((s[0].lower(), k.lower()) in shipped for k, _ in s[1])]
    return add, decided, slow


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dol")
    ap.add_argument("id", nargs="?")
    a = ap.parse_args()
    if a.id and not re.fullmatch(r"[A-Z0-9]{6}", a.id):
        die("a game ID has 6 letters and numbers, like SOME01")
    pc = read_pc()
    word = ("weak", "middle", "strong")
    print("processor: %s, %d cores / %d threads (%s for Dolphin)" % (pc["cpu"], pc["cores"], pc["threads"], word[pc["cpu_class"]]))
    print("graphics:  %s (%s)" % (pc["gpu"], word[pc["gpu_class"]]))
    print("memory:    %d GB" % pc["ram"])
    print("screen:    %s x %s, %s Hz" % (pc["w"] or "?", pc["h"] or "?", pc["hz"] or "?"))
    if not a.id:
        return
    dol, shipped = dol_dir(a), {}
    for p in game_files(a.id, None, os.path.join(dol, "Sys", "GameSettings")):
        if os.path.isfile(p):
            shipped.update({(s.lower(), k.lower()): v for s, k, v in parse_ini(p)})
    add, decided, slow = advice(pc, shipped, lambda s, k: base_value(os.path.join(dol, "User"), s, k))
    print("\nput in GameSettings/%s.ini (only what differs from your own Dolphin settings):" % a.id)
    for sec in dict.fromkeys(s for s, *_ in add):
        print("[%s]" % sec)
        for s, key, val, why in add:
            if s == sec:
                print("# %s\n%s = %s" % (why, key, val))
    if not add:
        print("(nothing)")
    for sec, key, val in decided:
        print("left alone: [%s] %s = %s is set by Dolphin's own file for this game" % (sec, key, val))
    print("\nonly if gametest.py measures under 95%, one at a time, in this order:")
    for sec, keys, cost in slow:
        print("  [%s] %s  (%s)" % (sec, ", ".join("%s = %s" % kv for kv in keys), cost))


if __name__ == "__main__":
    main()
