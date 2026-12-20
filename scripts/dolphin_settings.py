#!/usr/bin/env python3
"""dolphin_settings.py - settings list, game-file checker and installer for Dolphin.

Standard library only. Run from anywhere; paths come from the repo location.

  build            Download Dolphin's settings source at the installed tag and
                   write ALL-SETTINGS.ini (every setting, commented out).
  check <ID>       Check DOL/User/GameSettings files for <ID> (e.g. SOME01):
                   keys missing from the list, keys in the wrong section,
                   known-bad values, missing controller profiles, and lines
                   that override a value Dolphin ships for that game.
  install          Copy GameSettings/ and Profiles/ from this repo into
                   DOL/User, backing up whatever they replace.

DOL (the portable Dolphin folder): --dol PATH, or env DOLPHIN_DIR, or the
folder named "dolphin" next to this repo.
"""
import argparse, datetime, os, re, shutil, sys, urllib.request

TAG = "2609b"  # Dolphin version the list is built from (override with --tag)
RAW = "https://raw.githubusercontent.com/dolphin-emu/dolphin/%s/Source/Core/%s"
SOURCES = ["Core/Config/MainSettings.cpp", "Core/Config/GraphicsSettings.cpp",
           "Core/ConfigLoaders/GameConfigLoader.cpp"]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST = os.path.join(REPO, "ALL-SETTINGS.ini")

# Dolphin's own legacy section names (GameConfigLoader.cpp, GetINIToSectionMap).
LEGACY = {("Main", "Core"): "Core", ("Main", "DSP"): "DSP", ("Main", "Display"): "Display",
          ("GFX", "Hardware"): "Video_Hardware", ("GFX", "Settings"): "Video_Settings",
          ("GFX", "Enhancements"): "Video_Enhancements", ("GFX", "Stereoscopy"): "Video_Stereoscopy",
          ("GFX", "Hacks"): "Video_Hacks", ("GFX", "GameSpecific"): "Video"}
SYSNAME = {"Main": "Dolphin", "GFX": "Graphics", "GCPad": "GCPad", "WiiPad": "Wiimote",
           "Logger": "Logger", "SYSCONF": "SYSCONF", "FreeLook": "FreeLook",
           "Achievements": "Achievements", "GCKeyboard": "GCKeyboard"}
# Sections that hold codes/patches, not settings. check ignores them.
CODE_SECTIONS = re.compile(r"^(ActionReplay|AR_|Gecko|Patches|OnFrame|WC24Patch|EmuState|Speedhacks|"
                           r"ControllerInterface)", re.I)
# Machine-only keys: paths, network addresses, dump options. Left out of the list.
MACHINE = re.compile(r"(path|folder|directory|dir$|file$|address|ipaddr|host|port$|server|dump|"
                     r"token|password|username|mac$|bba|bluetooth|usb|passthrough|netplay|"
                     r"hardwareid|recent|lastfilename)", re.I)
# Values Dolphin accepts in the file but that do not mean what they look like.
# (section, key) -> (test, message). Source: GraphicsSettings.cpp, GFX_MSAA default 1.
BAD_VALUES = {("video_settings", "msaa"): (lambda v: v.strip() == "0",
              "MSAA = 0 is not a valid level; 1 means off")}

INFO_RE = re.compile(
    r"Info<(?P<type>[^;{]+?)>\s+(?P<name>\w+)\s*\{\s*\{\s*System::(?P<sys>\w+)\s*,\s*"
    r'"(?P<sec>[^"]*)"\s*,\s*"(?P<key>[^"]*)"\s*\}\s*,\s*(?P<def>.*?)\}\s*;', re.S)
# Headers that define the named-option (enum) types used by settings.
ENUM_HEADERS = ["VideoCommon/VideoConfig.h", "Core/PowerPC/PowerPC.h", "AudioCommon/Enums.h",
                "Core/HW/EXI/EXI_Device.h", "Core/HW/HSP/HSP_Device.h", "DiscIO/Enums.h",
                "Core/HW/SI/SI_Device.h", "Core/Config/MainSettings.h", "Core/HW/Wiimote.h"]
# Source files read only to look up defaults of settings that GameConfigLoader.cpp maps by hand.
EXTRA_SOURCES = ["Core/Config/WiimoteSettings.cpp", "Core/Config/SYSCONFSettings.cpp"]
ENUM_RE = re.compile(r"enum\s+(?:class\s+)?(\w+)\s*(?::\s*[\w ]+?)?\s*\{([^}]*)\}", re.S)
SI_RE = re.compile(r'Info<[^>]+>\{\{System::Main,\s*"Core",\s*"(SIDevice\d)"\},\s*SerialInterface::(\w+)\}')
LEG_RE = re.compile(r'\{\{"(?P<sec>\w+)",\s*"(?P<key>\w+)"\},\s*\{Config::(?P<name>\w+)\.GetLocation')


def parse_enums(tag):
    """-> dict type name -> list of (name, value or None). Value is None when not a plain number."""
    out = {}
    for path in ENUM_HEADERS:
        for m in ENUM_RE.finditer(fetch(tag, path)):
            items, nxt = [], 0
            for part in re.sub(r"//[^\n]*|/\*.*?\*/", "", m[2], flags=re.S).split(","):
                part = part.strip()
                if not part:
                    continue
                name, _, val = part.partition("=")
                name, val = name.strip(), val.strip()
                if val:
                    try:
                        nxt = int(val, 0)
                    except ValueError:
                        nxt = None
                items.append((name, nxt))
                nxt = nxt + 1 if nxt is not None else None
            if items:
                out.setdefault(m[1], items)
    return out


def die(msg):
    sys.exit("ERROR: " + msg)


def dol_dir(args):
    d = args.dol or os.environ.get("DOLPHIN_DIR") or os.path.join(os.path.dirname(REPO), "dolphin")
    if not os.path.isdir(os.path.join(d, "Sys")):
        die("DOL not found at %s (use --dol or DOLPHIN_DIR)" % d)
    return d


def fetch(tag, path) -> str:
    try:
        with urllib.request.urlopen(RAW % (tag, path), timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        die("download failed for %s at tag %s: %s" % (path, tag, e))


def ini_name(system, sec):
    if (system, sec) in LEGACY:
        return LEGACY[(system, sec)]
    return "%s.%s" % (SYSNAME.get(system, system), sec)


def parse_ini(path):
    """-> list of (section, key, value) in file order; comments dropped."""
    out, sec = [], None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line[0] in ";#":
                continue
            if line.startswith("["):
                sec = line[1:line.find("]")] if "]" in line else line[1:]
            elif sec is not None and "=" in line:
                k, v = line.split("=", 1)
                out.append((sec, k.strip(), v.strip()))
    return out


def load_settings(tag):
    """Download and parse the source. -> dict (section_lower, key_lower) -> record."""
    settings, names = {}, {}
    for path in SOURCES[:2]:
        text = fetch(tag, path)
        for m in INFO_RE.finditer(text):
            sec = ini_name(m["sys"], m["sec"])
            rec: dict = dict(section=sec, key=m["key"], type=" ".join(m["type"].split()),
                       default=" ".join(m["def"].split()), name=m["name"], file=os.path.basename(path))
            if MACHINE.search(m["key"]) or MACHINE.search(m["sec"]):
                rec["machine"] = True
            k = (sec.lower(), m["key"].lower())
            if k in settings and settings[k]["default"] != rec["default"]:
                settings[k]["default"] += "  (varies by platform: %s)" % rec["default"]
            settings.setdefault(k, rec)
            names[m["name"]] = rec
    for path in EXTRA_SOURCES:
        for m in INFO_RE.finditer(fetch(tag, path)):
            names.setdefault(m["name"], dict(section=ini_name(m["sys"], m["sec"]), key=m["key"],
                             type=" ".join(m["type"].split()), default=" ".join(m["def"].split()),
                             name=m["name"], file=os.path.basename(path)))
    for m in SI_RE.finditer(fetch(tag, SOURCES[0])):
        names["SI" + m[1]] = dict(section="Core", key=m[1], type="SerialInterface::SIDevices",
                                  default=m[2], name=m[1], file="MainSettings.cpp")
        settings[("core", m[1].lower())] = names["SI" + m[1]]
    # Legacy keys Dolphin maps by hand (e.g. [Core] HLE_BS2, [Controls] PadType0).
    for m in LEG_RE.finditer(fetch(tag, SOURCES[2])):
        k = (m["sec"].lower(), m["key"].lower())
        src = names.get(m["name"])
        settings.setdefault(k, dict(section=m["sec"], key=m["key"], type=src["type"] if src else "option",
                                    default=src["default"] if src else "set it in the Dolphin GUI first", name=m["name"],
                                    file="GameConfigLoader.cpp"))
    for m in re.finditer(r'\{"Controls",\s*"(PadType(\d))"\},\s*\{Config::GetInfoForSIDevice\(\d\)', fetch(tag, SOURCES[2])):
        src = names["SISIDevice" + m[2]]
        settings[("controls", m[1].lower())] = dict(src, section="Controls", key=m[1], name=m[1])
    for i in range(1, 5):  # per-game controller profiles, read by Dolphin from [Controls]
        for kind, tp in (("PadProfile", "GCPad"), ("WiimoteProfile", "Wiimote")):
            settings[("controls", ("%s%d" % (kind, i)).lower())] = dict(
                section="Controls", key="%s%d" % (kind, i), type="string", default="(none)",
                name=kind, file="profile file name without .ini, in User/Config/Profiles/" + tp)
    return settings


def shipped_usage(dol):
    """-> dict (section_lower, key_lower) -> number of shipped game files using it."""
    use, d = {}, os.path.join(dol, "Sys", "GameSettings")
    for fn in os.listdir(d):
        if not fn.lower().endswith(".ini"):
            continue
        for k in {(s.lower(), key.lower()) for s, key, _ in parse_ini(os.path.join(d, fn))}:
            use[k] = use.get(k, 0) + 1
    return use


def enum_items(rec, enums):
    return enums.get(rec["type"].split("::")[-1])


def fmt_enum(items):
    return " | ".join("%s = %s" % (v, n) if v is not None else n for n, v in items)


def allowed(rec, enums):
    t = rec["type"]
    if t == "bool":
        return "True | False"
    items = enum_items(rec, enums)
    if items:
        return "number: " + fmt_enum(items)
    if t in ("int", "u32", "u16", "u8", "s32", "s16", "u64", "size_t", "float", "double", "std::string", "string"):
        return t.replace("std::", "")
    return "%s (named options not found in the source; set it in the Dolphin GUI and copy what it writes)" % t


def default_text(rec, enums):
    d, items = rec["default"], enum_items(rec, enums)
    if items:
        name = d.split("::")[-1].split("  ")[0].strip()
        for n, v in items:
            if n == name and v is not None:
                return "%s  (%s)" % (v, n)
    return d


def cmd_build(args):
    dol = dol_dir(args)
    settings, use, enums = load_settings(args.tag), shipped_usage(dol), parse_enums(args.tag)
    secs, skipped = {}, 0
    for k, r in settings.items():
        if r.get("machine"):
            skipped += 1
            continue
        secs.setdefault(r["section"], []).append((r["key"], r, use.get(k, 0)))
    n = sum(len(v) for v in secs.values())
    out = ["# ALL-SETTINGS.ini - every Dolphin %s setting a game file can set." % args.tag,
           "# Made by scripts/dolphin_settings.py build. Do not edit by hand.",
           "# Every line is commented out. Remove the '#' only for a line that must differ.",
           "# Format: '# Key = default'  then  '#   allowed: ...  | shipped files using it: N'.",
           "# Dolphin ignores a right key in a wrong section without any error: check the [Section].",
           "# %d settings listed; %d machine-only keys (paths, network, dumps) left out." % (n, skipped), ""]
    order = sorted(secs, key=lambda s: (("." in s), s.lower()))
    for sec in order:
        out.append("[%s]" % sec)
        for key, r, u in sorted(secs[sec], key=lambda x: x[0].lower()):
            out.append("# %s = %s" % (key, default_text(r, enums)))
            out.append("#   allowed: %s  | shipped files using it: %d" % (allowed(r, enums), u))
        out.append("")
    with open(LIST, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    print("wrote %s: %d settings in %d sections, %d machine-only left out" % (LIST, n, len(secs), skipped))


def game_files(dol, gid, rev, base):
    """Files Dolphin loads for this ID, in order (later wins). Mirrors GetGameIniFilenames."""
    names = [gid[0] + ".ini", gid[:3] + ".ini", gid + ".ini"]
    if rev is not None:
        names.append("%sr%d.ini" % (gid, rev))
    return [os.path.join(base, n) for n in names]


def cmd_check(args):
    dol = dol_dir(args)
    gid = args.id
    if not re.fullmatch(r"[A-Z0-9]{4,6}", gid):
        die("ID looks wrong: %s (expected like SOME01)" % gid)
    settings = load_settings(args.tag)
    enums = parse_enums(args.tag)
    by_key = {}
    for (_s, k), r in settings.items():
        by_key.setdefault(k, []).append(r["section"])
    valid_secs = {s.lower() for s, _ in settings}
    user = [p for p in game_files(dol, gid, args.rev, os.path.join(dol, "User", "GameSettings")) if os.path.isfile(p)]
    shipped = {}
    for p in game_files(dol, gid, args.rev, os.path.join(dol, "Sys", "GameSettings")):
        if os.path.isfile(p):
            for s, k, v in parse_ini(p):
                shipped[(s.lower(), k.lower())] = (v, os.path.basename(p))
    if not user:
        die("no game file for %s in DOL/User/GameSettings" % gid)
    problems, notes = 0, 0
    for p in user:
        print("file:", os.path.basename(p))
        for sec, key, val in parse_ini(p):
            sl, kl = sec.lower(), key.lower()
            if CODE_SECTIONS.match(sec):
                continue
            if sl not in valid_secs:
                print("  WRONG SECTION NAME  [%s] %s: Dolphin does not know this section" % (sec, key))
                problems += 1
                continue
            rec = settings.get((sl, kl))
            if rec is None:
                where = by_key.get(kl)
                if where:
                    print("  WRONG SECTION  %s is under [%s]; it belongs under [%s]" % (key, sec, " or ".join(where)))
                else:
                    print("  UNKNOWN KEY    [%s] %s is not a setting in Dolphin %s" % (sec, key, args.tag))
                problems += 1
                continue
            bad = BAD_VALUES.get((sl, kl))
            if bad and bad[0](val):
                print("  BAD VALUE      [%s] %s = %s: %s" % (sec, key, val, bad[1]))
                problems += 1
            items = enum_items(rec, enums)
            if items and all(v is not None for _, v in items) and val.strip() not in {str(v) for _, v in items}:
                print("  BAD VALUE      [%s] %s = %s: must be one of %s" % (sec, key, val, fmt_enum(items)))
                problems += 1
            if sl == "controls" and re.match(r"(pad|wiimote)profile\d$", kl) and val:
                sub = "GCPad" if kl.startswith("pad") else "Wiimote"
                prof = os.path.join(dol, "User", "Config", "Profiles", sub, val + ".ini")
                if not os.path.isfile(prof):
                    print("  MISSING PROFILE  %s = %s: no %s" % (key, val, os.path.relpath(prof, dol)))
                    problems += 1
            sh = shipped.get((sl, kl))
            if sh and sh[0].strip().lower() != val.strip().lower():
                print("  overrides shipped  [%s] %s = %s (Dolphin ships %s in %s)" % (sec, key, val, sh[0], sh[1]))
                notes += 1
    print("%d problem(s), %d override(s) of shipped values" % (problems, notes))
    sys.exit(1 if problems else 0)


def cmd_install(args):
    dol = dol_dir(args)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = os.path.join(dol, "User", "Backup-dolphin-game-setup", stamp)
    jobs = []
    for sub, dest in (("GameSettings", os.path.join(dol, "User", "GameSettings")),
                      (os.path.join("Profiles", "Wiimote"), os.path.join(dol, "User", "Config", "Profiles", "Wiimote")),
                      (os.path.join("Profiles", "GCPad"), os.path.join(dol, "User", "Config", "Profiles", "GCPad"))):
        src = os.path.join(REPO, sub)
        if os.path.isdir(src):
            jobs += [(os.path.join(src, f), os.path.join(dest, f), sub) for f in os.listdir(src) if f.endswith(".ini")]
    for s, d, sub in jobs:
        if os.path.isfile(d):
            with open(s, "rb") as a, open(d, "rb") as b:
                if a.read() == b.read():
                    print("same     ", os.path.relpath(d, dol))
                    continue
            os.makedirs(os.path.join(bak, sub), exist_ok=True)
            shutil.copy2(d, os.path.join(bak, sub, os.path.basename(d)))
            print("replaced ", os.path.relpath(d, dol), "(old copy in", os.path.relpath(bak, dol) + ")")
        else:
            print("new      ", os.path.relpath(d, dol))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dol")
    ap.add_argument("--tag", default=TAG)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").set_defaults(fn=cmd_build)
    c = sub.add_parser("check")
    c.add_argument("id")
    c.add_argument("--rev", type=int)
    c.set_defaults(fn=cmd_check)
    sub.add_parser("install").set_defaults(fn=cmd_install)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
