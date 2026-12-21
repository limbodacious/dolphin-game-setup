#!/usr/bin/env python3
"""dolphin_settings.py - settings list, game-file checker and installer for Dolphin.

Standard library only. Run from anywhere; paths come from the repo location.

  build            Download Dolphin's settings source at the installed tag and
                   write ALL-SETTINGS.ini (every setting, commented out).
  verify           Prove the list has no gaps: every setting in the source is
                   parsed, every default and option list is resolved, and every
                   key in every shipped game file is recognised.
  check <ID>       Check DOL/User/GameSettings files for <ID> (e.g. SOME01):
                   unknown keys and sections, wrong or out-of-range values,
                   double lines, missing controller profiles, mistakes inside
                   those profiles, and lines that override a shipped value.
  install          Write each game add-on in games/ (see games.py) into
                   DOL/User/GameSettings and the controller layouts (pads.py),
                   backing up what they replace. --games PATH also adds a game
                   folder to Dolphin's game list.

DOL (the portable Dolphin folder): --dol PATH, or env DOLPHIN_DIR, or the
folder "Dolphin" inside this repo (Install.bat puts it there), or a folder
named "dolphin" next to this repo.
"""
import argparse, datetime, json, os, re, shutil, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import profile_check, setting_info

TAG = "2609b"  # Dolphin version the list is built from (override with --tag)
RAW = "https://raw.githubusercontent.com/dolphin-emu/dolphin/%s/Source/Core/%s"
CFG = "Core/Config/"
# Every file that declares settings (Config::Info). The Session layer is ignored by Dolphin's game loader.
SETTING_SOURCES = [CFG + n for n in ("MainSettings.cpp", "GraphicsSettings.cpp", "NetplaySettings.cpp",
                                      "UISettings.cpp", "FreeLookSettings.cpp", "AchievementSettings.cpp",
                                      "SYSCONFSettings.cpp", "WiimoteSettings.cpp")] + \
                  ["InputCommon/ControllerInterface/DualShockUDPClient/DualShockUDPClient.cpp"]
LOADER = "Core/ConfigLoaders/GameConfigLoader.cpp"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST = os.path.join(REPO, "ALL-SETTINGS.ini")

# Dolphin's own legacy section names (GameConfigLoader.cpp, GetINIToSectionMap).
LEGACY = {("Main", "Core"): "Core", ("Main", "DSP"): "DSP", ("Main", "Display"): "Display",
          ("GFX", "Hardware"): "Video_Hardware", ("GFX", "Settings"): "Video_Settings",
          ("GFX", "Enhancements"): "Video_Enhancements", ("GFX", "Stereoscopy"): "Video_Stereoscopy",
          ("GFX", "Hacks"): "Video_Hacks", ("GFX", "GameSpecific"): "Video"}
# Config.cpp, system_to_name. Written as "[<name>.<section>]" in a game file.
SYSNAME = {"Main": "Dolphin", "GCPad": "GCPad", "WiiPad": "Wiimote", "GCKeyboard": "GCKeyboard",
           "GFX": "Graphics", "Logger": "Logger", "SYSCONF": "SYSCONF",
           "DualShockUDPClient": "DualShockUDPClient", "FreeLook": "FreeLook",
           "Achievements": "Achievements"}
# Sections that hold codes/patches, not settings. check ignores them.
CODE_SECTIONS = re.compile(r"^(ActionReplay|AR_|Gecko|Patches|OnFrame|WC24Patch|EmuState|ControllerInterface)", re.I)
DEAD_SECTIONS = {"speedhacks"}  # still in a few shipped files, but nothing in Dolphin 2609b reads it

# --- Settings left out of the list: tied to this PC or to an account, never for a game file. ---
_NAMES = {k.lower() for k in (
    "BBA_MAC BBA_BUILTIN_IP BBA_BUILTIN_DNS BBA_XLINK_IP BBA_TAPSERVER_DESTINATION "
    "MODEM_TAPSERVER_DESTINATION WiimoteAutoConnectAddresses TriforceIPRedirections BBDumpPort GDBPort "
    "WirelessMac PID VID LinkKeys Devices WiiSpeakMicrophone UpdateTrack ApiToken Username HostUrl "
    "IPAddress Port Entries LogRenderTimeToFile FrameDumpsResolutionType DumpFrames DumpFramesSilent "
    "DumpAudio DumpAudioSilent DumpUCode DumpAsPCAP DumpBBA SavesInRomPath SavesPath ColumnFilePath "
    "PerfMapDir DisguisePlayStationAsWii").split()}
_PATHISH = re.compile(r"(Path|Paths|Dir|Folder)(Override)?$|^(Dump|SWDump|SSLDump)|^(Rom\d|Logitech.*Microphone)$|"
                      r"^ISOPath\d*$", re.I)
_SECTIONS = {"dolphin.netplay"}  # server addresses, ports, chat: network only
WHY = "path, address, device id, account or dump option"


def machine_reason(section, key):
    if section.lower() in _SECTIONS:
        return "network (NetPlay)"
    if key.lower() in _NAMES or _PATHISH.search(key):
        return WHY
    return None


# --- Defaults that the source computes in code, resolved by reading that code (2609b, desktop x64). ---
RESOLVED = {
    ("core", "cpucore"): ("1  (JIT64 on x64; 4 = JITARM64 on ARM64)", "PowerPC.cpp DefaultCPUCore()"),
    ("core", "cputhread"): ("False  (True only on Android)", "MainSettings.cpp DEFAULT_CPU_THREAD"),
    ("core", "precisionframetiming"): ("True  (False only on Android)", "MainSettings.cpp"),
    ("core", "dpl2quality"): ("2  (High)", "AudioCommon.cpp GetDefaultDPL2Quality()"),
    ("core", "fallbackregion"): ("from your system locale: country first, else language "
                                 "(Japanese 0 = NTSC_J, Korean 4 = NTSC_K, otherwise 2 = PAL)",
                                 "DefaultLocale.cpp ComputeDefaultRegion()"),
    ("core", "gfxbackend"): ("D3D  (first available backend: Direct3D 11 on Windows)",
                             "VideoBackendBase.cpp GetDefaultVideoBackend()"),
    ("core", "customrtcvalue"): ("946684800  (2000-01-01 00:00:00)", "MainSettings.cpp (30*365+7)*24*60*60"),
    ("dsp", "backend"): ("Cubeb  (No Audio Output if Cubeb is unavailable)", "AudioCommon.cpp GetDefaultSoundBackend()"),
    ("wii", "language"): ("from your system locale (one of the Wii language numbers)",
                          "DefaultLocale.cpp GetDefaultLanguage()"),
    ("video_settings", "widescreenheuristicwidescreenratio"): ("1.3333333", "(16/9)/(4/3)"),
    ("sysconf.ipl", "lng"): ("from your system locale (Wii language number)", "DefaultLocale.cpp GetDefaultLanguage()"),
    ("sysconf.ipl", "sadr"): ("from your system country; 108 (0x6c, Switzerland) if unknown",
                              "DefaultLocale.cpp GetDefaultCountry()"),
    ("dolphin.interface", "themename"): ("Clean", "CommonPaths.h DEFAULT_THEME_DIR"),
}
# String settings whose valid values the source lists. (section, key) -> options.
TEXT_OPTIONS = {
    ("core", "gfxbackend"): ["D3D", "D3D12", "OGL", "Vulkan", "Metal", "Null", "Software Renderer"],
    ("dsp", "backend"): ["Cubeb", "OpenAL", "ALSA", "Pulse", "OpenSLES", "WASAPI (Exclusive Mode)", "No Audio Output"],
}

# Headers that define the named-option (enum) types used by settings.
ENUM_HEADERS = ["VideoCommon/VideoConfig.h", "Core/PowerPC/PowerPC.h", "AudioCommon/Enums.h",
                "Core/HW/EXI/EXI_Device.h", "Core/HW/HSP/HSP_Device.h", "DiscIO/Enums.h",
                "Core/HW/SI/SI_Device.h", "Core/Config/MainSettings.h", "Core/HW/Wiimote.h",
                "Core/Config/FreeLookSettings.h"]
ENUM_RE = re.compile(r"enum\s+(?:class\s+)?(\w+)\s*(?::\s*[\w ]+?)?\s*\{([^}]*)\}", re.S)
LOC = r'\{\s*\{(?:Config::)?System::(?P<sys>\w+)\s*,\s*"(?P<sec>[^"]*)"\s*,\s*"(?P<key>[^"]*)"\s*\}\s*,\s*'
DECL_RE = re.compile(r"Info<(?P<type>[^;{]+?)>\s+(?P<name>\w+)\s*" + LOC + r"(?P<def>.*?)\}\s*;", re.S)
INLINE_RE = re.compile(r"Info<(?P<type>[^;{}]+?)>\s*" + LOC + r"(?P<def>[^{}]*?)\}", re.S)
LEG_RE = re.compile(r'\{\{"(?P<sec>\w+)",\s*"(?P<key>\w+)"\},\s*\{Config::(?P<name>\w+)\.GetLocation')
LEG_FN_RE = re.compile(r'\{\{"Controls",\s*"(PadType(\d))"\},\s*\{Config::GetInfoForSIDevice\(\d\)')
PRIMS = ("bool", "int", "u32", "u16", "u8", "s32", "s16", "u64", "float", "double", "size_t",
         "std::string", "string", "option")
LITERAL = re.compile(r'true|false|-?[\d.]+f?|-?0x[0-9a-fA-F]+|"[^"]*"|[\w:]+')


def die(msg):
    sys.exit("ERROR: " + msg)


_cache = {}


def fetch(tag, path) -> str:
    """One Dolphin source file. Kept in .cache/<tag>/ because a release tag never changes."""
    if (tag, path) not in _cache:
        local = os.path.join(REPO, ".cache", tag, *path.split("/"))
        if os.path.isfile(local):
            with open(local, encoding="utf-8") as f:
                _cache[(tag, path)] = f.read()
            return _cache[(tag, path)]
        try:
            with urllib.request.urlopen(RAW % (tag, path), timeout=30) as r:
                text = r.read().decode("utf-8", "replace")
        except Exception as e:
            die("download failed for %s at tag %s: %s" % (path, tag, e))
        os.makedirs(os.path.dirname(local), exist_ok=True)
        with open(local + ".part", "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(local + ".part", local)
        _cache[(tag, path)] = text
    return _cache[(tag, path)]


def default_dol_dir(repo):
    """Portable Dolphin inside the repo (Install.bat), else beside the main repo, including for .worktrees/<branch>."""
    parent = os.path.dirname(repo)
    if os.path.basename(parent) == ".worktrees":
        repo = os.path.dirname(parent)
        parent = os.path.dirname(repo)
    inside = os.path.join(repo, "Dolphin")
    return inside if os.path.isdir(os.path.join(inside, "Sys")) else os.path.join(parent, "dolphin")


def dol_dir(args):
    d = args.dol or os.environ.get("DOLPHIN_DIR") or default_dol_dir(REPO)
    if not os.path.isdir(os.path.join(d, "Sys")):
        die("DOL not found at %s (use --dol or DOLPHIN_DIR)" % d)
    return d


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
                if not name.endswith("_COUNT"):  # only marks the end of the list, not an option
                    items.append((name, nxt))
                nxt = nxt + 1 if nxt is not None else None
            if items:
                out.setdefault(m[1], items)
    return out


def load_settings(tag):
    """Download and parse the source. -> (settings, report).
    settings: (section_lower, key_lower) -> record. report: coverage numbers for verify."""
    settings, names, report = {}, {}, {"files": {}, "unresolved": []}
    for path in SETTING_SOURCES:
        text = fetch(tag, path)
        found = {}
        for rx in (INLINE_RE, DECL_RE):  # named declaration wins over the inline form
            for m in rx.finditer(text):
                found[m.start("sys")] = m
        report["files"][path] = (len(re.findall(r"\{\s*\{(?:Config::)?System::\w+\s*,\s*\"[^\"]*\"\s*,\s*\"", text)), len(found))
        for m in sorted(found.values(), key=lambda m: m.start()):
            if m["sys"] == "Session":
                continue
            sec = ini_name(m["sys"], m["sec"])
            rec = dict(section=sec, key=m["key"], type=" ".join(m["type"].split()),
                       default=" ".join(m["def"].split()), name=m.groupdict().get("name") or "",
                       file=os.path.basename(path))
            reason = machine_reason(sec, m["key"])
            if reason:
                rec["machine"] = reason
            k = (sec.lower(), m["key"].lower())
            if k in settings and settings[k]["default"] != rec["default"]:
                settings[k]["default"] += "  (platform varies: %s)" % rec["default"]
            settings.setdefault(k, rec)
            if rec["name"]:
                names[rec["name"]] = rec
    # Keys built with fmt (ISOPath0, ISOPath1, ...) that the regex cannot see.
    settings[("dolphin.general", "isopath<n>")] = dict(
        section="Dolphin.General", key="ISOPath<n>", type="string", default="", name="",
        file="MainSettings.cpp", machine=WHY)
    # Legacy keys Dolphin maps by hand, e.g. [Core] HLE_BS2, [Controls] WiimoteSource0.
    ltext = fetch(tag, LOADER)
    n_legacy = 0
    for m in LEG_RE.finditer(ltext):
        src = names.get(m["name"])
        if src is None:
            report["unresolved"].append("legacy [%s] %s -> %s not found" % (m["sec"], m["key"], m["name"]))
            continue
        n_legacy += 1
        settings.setdefault((m["sec"].lower(), m["key"].lower()),
                            dict(src, section=m["sec"], key=m["key"], file="GameConfigLoader.cpp"))
    for m in LEG_FN_RE.finditer(ltext):
        src = settings.get(("core", "sidevice" + m[2]))
        if src is None:
            report["unresolved"].append("legacy PadType%s -> SIDevice%s not found" % (m[2], m[2]))
            continue
        n_legacy += 1
        settings[("controls", m[1].lower())] = dict(src, section="Controls", key=m[1], file="GameConfigLoader.cpp")
    report["legacy"] = (len(re.findall(r'\{\{"\w+",\s*"\w+"\},\s*\{Config::\w+\.GetLocation', ltext))
                        + len(LEG_FN_RE.findall(ltext)), n_legacy)
    # Controller profiles per game (LoadControllerConfig). Dolphin looks them up under the pad's own
    # system, so the [<Pad>.Controls] spelling is listed too; see README "Profiles".
    for kind, folder, sysname in (("Pad", "GCPad", "GCPad"), ("GBA", "GBA", "GCPad"), ("Wiimote", "Wiimote", "Wiimote")):
        for i in range(1, 5):
            for sec in ("Controls", sysname + ".Controls"):
                key = "%sProfile%d" % (kind, i)
                settings[(sec.lower(), key.lower())] = dict(
                    section=sec, key=key, type="profile", default="(none)", name=key,
                    file="profile file name without .ini, in User/Config/Profiles/" + folder)
    for k, r in settings.items():
        if r.get("machine") or r["type"] == "profile":
            continue
        if k in RESOLVED:
            r["default"] = RESOLVED[k][0]
        elif not LITERAL.fullmatch(r["default"].split("  (")[0].strip()):
            report["unresolved"].append("default of [%s] %s = %s" % (r["section"], r["key"], r["default"][:60]))
    return settings, report


def shipped_usage(dol):
    """-> dict (section_lower, key_lower) -> number of shipped game files using it."""
    use, d = {}, os.path.join(dol, "Sys", "GameSettings")
    for fn in os.listdir(d):
        if not fn.lower().endswith(".ini"):
            continue
        for k in {(s.lower(), key.lower()) for s, key, _ in parse_ini(os.path.join(d, fn))}:
            use[k] = use.get(k, 0) + 1
    return use


INFO = setting_info.load()


def enum_items(rec, enums):
    return enums.get(rec["type"].split("::")[-1])


def fmt_enum(items):
    return " | ".join("%s = %s" % (v, n) if v is not None else n for n, v in items)


def allowed(rec, enums, key):
    t = rec["type"]
    if t == "bool":
        return "True | False"
    if t == "profile":
        return "name of a profile file (no .ini)"
    if key in TEXT_OPTIONS:
        return "text: " + " | ".join(TEXT_OPTIONS[key])
    items = enum_items(rec, enums)
    if items:
        return "number: " + fmt_enum(items)
    if t in PRIMS:
        text, info = t.replace("std::", ""), setting_info.find(INFO, rec["section"], rec["key"])
        if info and info[2]:
            text += " %s (range from: %s)" % (info[2].replace("..", " to ").replace(",", " or "), setting_info.MARK[info[3]])
        return text
    return "%s (options not found in the source)" % t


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
    settings, report = load_settings(args.tag)
    use, enums = shipped_usage(dol), parse_enums(args.tag)
    secs, left = {}, []
    for k, r in settings.items():
        if r.get("machine"):
            left.append((r["section"], r["key"], r["machine"]))
            continue
        secs.setdefault(r["section"], []).append((r["key"], r, use.get(k, 0), k))
    n = sum(len(v) for v in secs.values())
    out = ["# ALL-SETTINGS.ini - every Dolphin %s setting a game file can set." % args.tag,
           "# Made by scripts/dolphin_settings.py build. Do not edit by hand.",
           "# Every line is commented out. Remove the '#' only for a line that must differ.",
           "# Format: '# Key = default', what it does, then '#   allowed: ...  | shipped files using it: N'.",
           "# (unverified) = written from the name and general knowledge, not from Dolphin's menu or source.",
           "# Numbers for named options are what Dolphin writes to the file.",
           "# Dolphin ignores a right key in a wrong section without any error: check the [Section].",
           "# Defaults are for a Windows x64 desktop build.",
           "# Controller profiles: the [Controls] line loads the buttons. The same line under [Wiimote.Controls]",
           "# only passes on the profile's Source line (is there a Wii Remote). Use both, for all 4 players.",
           "# %d settings listed; %d left out (list at the bottom: paths, addresses, accounts, dumps)." % (n, len(left)), ""]
    for sec in sorted(secs, key=lambda s: (("." in s), s.lower())):
        out.append("[%s]" % sec)
        for key, r, u, k in sorted(secs[sec], key=lambda x: x[0].lower()):
            out.append("# %s = %s" % (key, default_text(r, enums)))
            info = setting_info.find(INFO, r["section"], r["key"])
            if info:
                out.append("#   %s%s" % (info[4], " (unverified)" if info[1] == "?" else ""))
            out.append("#   allowed: %s  | shipped files using it: %d" % (allowed(r, enums, k), u))
        out.append("")
    out.append("# LEFT OUT: tied to this PC or an account, never for a game file")
    for sec, key, why in sorted(left, key=lambda x: (x[0].lower(), x[1].lower())):
        out.append("#   [%s] %s  (%s)" % (sec, key, why))
    if n < 150:
        die("only %d settings found, so the source was not read properly; the old list is kept" % n)
    with open(LIST, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("wrote %s: %d settings in %d sections, %d left out" % (LIST, n, len(secs), len(left)))
    if report["unresolved"]:
        print("WARNING: %d unresolved item(s); run verify" % len(report["unresolved"]))


def cmd_verify(args):
    dol = dol_dir(args)
    settings, report = load_settings(args.tag)
    enums, fail = parse_enums(args.tag), 0

    def bad(msg):
        nonlocal fail
        fail += 1
        print("  FAIL", msg)

    print("1. every setting declaration in the source is parsed")
    for path, (expected, got) in report["files"].items():
        if expected != got:
            bad("%s: %d declared, %d parsed" % (path, expected, got))
    print("   %d files, %d declarations" % (len(report["files"]), sum(g for _, g in report["files"].values())))
    print("2. legacy keys Dolphin maps by hand: %d in the source, %d resolved" % report["legacy"])
    if report["legacy"][0] != report["legacy"][1]:
        bad("legacy keys: %d in the source, %d resolved" % report["legacy"])
    print("3. every default and option list is resolved")
    for u in report["unresolved"]:
        bad(u)
    for r in settings.values():
        if r.get("machine") or r["type"] == "profile":
            continue
        t = r["type"].split("::")[-1]
        if t in PRIMS:
            continue
        items = enums.get(t)
        if not items:
            bad("[%s] %s: no option list for type %s" % (r["section"], r["key"], r["type"]))
        elif any(v is None for _, v in items):
            bad("[%s] %s: option values of %s are not plain numbers" % (r["section"], r["key"], r["type"]))
    print("4. every key in every shipped game file is recognised")
    valid = {s for s, _ in settings}
    d, nfiles, nkeys, nvals = os.path.join(dol, "Sys", "GameSettings"), 0, 0, 0
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".ini"):
            continue
        nfiles += 1
        for sec, key, val in parse_ini(os.path.join(d, fn)):
            if CODE_SECTIONS.match(sec) or sec.lower() in DEAD_SECTIONS:
                continue
            nkeys += 1
            sl, kl = sec.lower(), key.lower()
            r = settings.get((sl, kl))
            if sl not in valid or r is None:
                bad("%s: [%s] %s is not in the list" % (fn, sec, key))
                continue
            wrong = wrong_value(r, val, enums, (sl, kl))
            if wrong:
                nvals += 1
                print("   note: %s: [%s] %s = %r %s (quirk in Dolphin's own file)" % (fn, sec, key, val, wrong))
    print("   %d files, %d keys checked, %d odd values" % (nfiles, nkeys, nvals))
    print("5. every listed setting has a description, every number a range")
    marks = {"menu": 0, "code": 0, "?": 0}
    for r in settings.values():
        if r.get("machine"):
            continue
        info = setting_info.find(INFO, r["section"], r["key"])
        if info is None:
            bad("[%s] %s has no line in setting_info.txt" % (r["section"], r["key"]))
            continue
        marks[info[1]] += 1
        if r["type"] in setting_info.INTS | setting_info.FLOATS and not info[2]:
            bad("[%s] %s is a number without a range" % (r["section"], r["key"]))
    names = ["%s/%s" % (r["section"], r["key"]) for r in settings.values()]
    for line in INFO:
        if not any(setting_info.find([line], *x.rsplit("/", 1)) for x in names):
            bad("setting_info.txt describes %s, which does not exist" % line[0])
    print("   %d from Dolphin's menu, %d from its source, %d unverified" % tuple(marks.values()))
    print("RESULT:", "PASS, no gaps found" if not fail else "FAIL, %d gap(s)" % fail)
    sys.exit(1 if fail else 0)


def game_files(gid, rev, base):
    """Files Dolphin loads for this ID, in order (later wins). Mirrors GetGameIniFilenames."""
    names = [gid[0] + ".ini", gid[:3] + ".ini", gid + ".ini"]
    if rev is not None:
        names.append("%sr%d.ini" % (gid, rev))
    return [os.path.join(base, n) for n in names]


def wrong_value(rec, val, enums, key):
    """What is wrong with a value, or None."""
    if key in TEXT_OPTIONS:
        return None if val in TEXT_OPTIONS[key] else "must be one of %s" % " | ".join(TEXT_OPTIONS[key])
    items = enum_items(rec, enums)
    if items and all(v is not None for _, v in items):
        return None if val in {str(v) for _, v in items} else "must be one of %s" % fmt_enum(items)
    info = setting_info.find(INFO, rec["section"], rec["key"])
    return setting_info.wrong_value(rec["type"], val, info[2] if info else "")


def read_lines(path):
    """-> list of (line number, section, key or None, value or the raw line). Reads a file the way Dolphin does."""
    out, sec = [], ""
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line[0] == "#":
                continue
            if line[0] == "[":
                if "]" in line:
                    sec = line[1:line.index("]")]
                else:
                    out.append((n, sec, None, line))
            elif "=" in line:
                k, v = (x.strip() for x in line.split("=", 1))
                out.append((n, sec, k, v[1:-1] if len(v) > 1 and v[0] == v[-1] == '"' else v))
            else:
                out.append((n, sec, None, line))
    return out


def version_warning(dol, tag):
    """Dolphin.exe holds its own version as text, so a changed Dolphin is noticed."""
    exe = os.path.join(dol, "Dolphin.exe")
    if os.path.isfile(exe):
        with open(exe, "rb") as f:
            if ("Dolphin %s\0" % tag).encode() not in f.read():
                return ("Dolphin.exe is not version %s, so this list may be wrong. Run: dolphin_settings.py --tag <its version> "
                        "verify, then build" % tag)
    return None


def cmd_check(args):
    dol = dol_dir(args)
    gid = args.id
    if not re.fullmatch(r"[A-Z0-9]{4,6}", gid):
        die("ID looks wrong: %s (expected like SOME01)" % gid)
    settings, _ = load_settings(args.tag)
    enums = parse_enums(args.tag)
    by_key = {}
    for (_s, k), r in settings.items():
        by_key.setdefault(k, []).append(r["section"])
    valid_secs = {s for s, _ in settings}
    user = [p for p in game_files(gid, args.rev, os.path.join(dol, "User", "GameSettings")) if os.path.isfile(p)]
    shipped = {}
    for p in game_files(gid, args.rev, os.path.join(dol, "Sys", "GameSettings")):
        if os.path.isfile(p):
            for s, k, v in parse_ini(p):
                shipped[(s.lower(), k.lower())] = (v, os.path.basename(p))
    if not user:
        die("no game file for %s in DOL/User/GameSettings" % gid)
    problems, notes, profiles, unchecked = 0, 0, {}, 0

    def problem(kind, text):
        nonlocal problems
        problems += 1
        print("  %-15s %s" % (kind, text))

    warn = version_warning(dol, args.tag)
    if warn:
        print("WARNING:", warn)
    for p in user:
        print("file:", os.path.basename(p))
        seen = {}
        for n, sec, key, val in read_lines(p):
            if CODE_SECTIONS.match(sec):
                continue
            if key is None:
                problem("BROKEN LINE", "line %d: %r is not 'Key = value' or '[Section]'" % (n, val))
                continue
            sl, kl = sec.lower(), key.lower()
            here = "line %d: [%s] %s" % (n, sec, key)
            if sl not in valid_secs:
                problem("WRONG SECTION", "%s: Dolphin does not know this section" % here)
                continue
            rec = settings.get((sl, kl))
            if rec is None:
                where = by_key.get(kl)
                if where:
                    problem("WRONG SECTION", "%s belongs under [%s]" % (here, "] or [".join(where)))
                else:
                    problem("UNKNOWN KEY", "%s is not a setting in Dolphin %s" % (here, args.tag))
                continue
            if rec.get("machine"):
                problem("MACHINE-ONLY", "%s belongs in your own Dolphin settings, not a game file" % here)
                continue
            if (sl, kl) in seen:
                problem("DOUBLE LINE", "%s is already on line %d; only the last one counts" % (here, seen[(sl, kl)]))
            seen[(sl, kl)] = n
            if rec["type"] == "profile":
                if val:
                    profiles[(kl, sl != "controls")] = (key, val)
                continue
            wrong = wrong_value(rec, val, enums, (sl, kl))
            if wrong:
                problem("BAD VALUE", "%s = %s: %s" % (here, val, wrong))
            sh = shipped.get((sl, kl))
            if sh and sh[0].strip().lower() != val.strip().lower():
                print("  overrides shipped  [%s] %s = %s (Dolphin ships %s in %s)" % (sec, key, val, sh[0], sh[1]))
                notes += 1

    import pads  # here, because pads.py uses this file too
    names, memo = list(pads.OFFICIAL.values()) + pads.LATE, os.path.join(dol, "User", "dolphin-game-setup-pads.json")
    if os.path.isfile(memo):
        with open(memo, encoding="utf-8") as f:
            names += json.load(f).values()
    folder = {"pad": "GCPad", "gba": "GBA", "wiimote": "Wiimote"}
    has_source, done = {}, set()
    for (kl, _dotted), (key, val) in profiles.items():
        sub = folder[re.match("pad|gba|wiimote", kl)[0]]
        path = os.path.join(dol, "User", "Config", "Profiles", sub, val + ".ini")
        if (sub, val) in done:
            continue
        done.add((sub, val))
        if not os.path.isfile(path):
            problem("MISSING PROFILE", "%s = %s: there is no %s" % (key, val, os.path.relpath(path, dol)))
            continue
        lines = [(k, v) for _, s, k, v in read_lines(path) if s == "Profile" and k]
        if not lines:
            problem("BAD PROFILE", "%s.ini: no settings under [Profile]" % val)
            continue
        has_source[(sub, val)] = any(k == "Source" for k, _ in lines)
        wrong, skipped = profile_check.check_profile(lines, sub, names)
        unchecked += skipped
        for w in wrong:
            problem("BAD PROFILE", "%s.ini: %s" % (val, w))
    for (kl, dotted), (key, val) in profiles.items():
        kind = re.match("pad|gba|wiimote", kl)[0]
        if dotted and (kl, False) not in profiles:
            problem("ADD LINE", "[Controls] %s = %s (without it the buttons are not loaded)" % (key, val))
        if not dotted and kind == "wiimote" and (kl, True) not in profiles and has_source.get(("Wiimote", val)):
            problem("ADD LINE", "[Wiimote.Controls] %s = %s (without it the profile's Source line is not read)" % (key, val))
    for kind in ("Pad", "Wiimote"):
        have = [i for i in range(1, 5) if ("%sprofile%d" % (kind.lower(), i), False) in profiles]
        if have and len(have) < 4:
            problem("ADD LINE", "[Controls] %s: one profile line empties the buttons of every player without one"
                    % ", ".join("%sProfile%d" % (kind, i) for i in range(1, 5) if i not in have))
    if unchecked:
        print("  not checked: %d profile line(s) for a keyboard or a rare attachment" % unchecked)
    print("%d problem(s), %d override(s) of shipped values" % (problems, notes))
    sys.exit(1 if problems else 0)


def cmd_install(args):
    dol = dol_dir(args)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = os.path.join(dol, "User", "Backup-dolphin-game-setup", stamp)
    import pads
    if pads.running():
        die("close Dolphin first: it writes its own settings files when it closes")
    import games
    dest = os.path.join(dol, "User", "GameSettings")
    addons = games.load()
    for g in addons:
        d, text = os.path.join(dest, g["id"] + ".ini"), games.game_ini(g)
        if os.path.isfile(d):
            with open(d, encoding="utf-8") as f:
                if f.read() == text:
                    continue
            os.makedirs(os.path.join(bak, "GameSettings"), exist_ok=True)
            shutil.copy2(d, os.path.join(bak, "GameSettings", os.path.basename(d)))
        os.makedirs(dest, exist_ok=True)
        with open(d, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if args.games:
        add_game_folder(dol, args.games)
    pads.apply(dol, args.pointer, ask=not args.no_ask and sys.stdin is not None and sys.stdin.isatty())  # the game files name profiles that only exist after this
    print("Game add-ons: %s" % (", ".join(g["name"] for g in addons) or "none"))


def add_game_folder(dol, folder):
    """Add a folder to Dolphin's game list ([General] ISOPaths / ISOPath<n> in Dolphin.ini), once."""
    import pads
    path = os.path.join(dol, "User", "Config", "Dolphin.ini")
    old = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    have = dict(parse_ini_text(old).get("General", {}))
    count = int(have.get("isopaths", "0") or 0)
    paths = [have.get("isopath%d" % i, "") for i in range(count)]
    folder = os.path.abspath(folder).replace("\\", "/")
    if folder.lower() in (p.lower() for p in paths):
        return
    lines = [("ISOPaths", str(count + 1)), ("ISOPath%d" % count, folder)]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(pads.merge(old, {"General": lines}, whole=False))
    print("Games folder added:", folder)


def parse_ini_text(text):
    """-> {section: [(lowercase key, value)]}"""
    out, sec = {}, None
    for line in text.splitlines():
        m = re.match(r"\s*\[([^\]]+)\]", line)
        if m:
            sec = m[1]
        elif sec and "=" in line and line.lstrip()[:1] not in "#;":
            k, v = line.split("=", 1)
            out.setdefault(sec, []).append((k.strip().lower(), v.strip()))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dol")
    ap.add_argument("--tag", default=TAG)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").set_defaults(fn=cmd_build)
    sub.add_parser("verify").set_defaults(fn=cmd_verify)
    c = sub.add_parser("check")
    c.add_argument("id")
    c.add_argument("--rev", type=int)
    c.set_defaults(fn=cmd_check)
    install = sub.add_parser("install")
    install.add_argument("--pointer", choices=("travel", "position"), default="travel")
    install.add_argument("--games", help="folder with your games, added to Dolphin's game list")
    install.add_argument("--no-ask", action="store_true", help="skip the 'Press the A button' question (for scripts and AI agents)")
    install.set_defaults(fn=cmd_install)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
