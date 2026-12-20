#!/usr/bin/env python3
"""dolphin_settings.py - settings list, game-file checker and installer for Dolphin.

Standard library only. Run from anywhere; paths come from the repo location.

  build            Download Dolphin's settings source at the installed tag and
                   write ALL-SETTINGS.ini (every setting, commented out).
  verify           Prove the list has no gaps: every setting in the source is
                   parsed, every default and option list is resolved, and every
                   key in every shipped game file is recognised.
  check <ID>       Check DOL/User/GameSettings files for <ID> (e.g. SOME01):
                   keys missing from the list, keys in the wrong section,
                   values that are not valid options, missing controller
                   profiles, and lines that override a shipped value.
  install          Copy GameSettings/ and Profiles/ from this repo into
                   DOL/User, backing up whatever they replace.

DOL (the portable Dolphin folder): --dol PATH, or env DOLPHIN_DIR, or the
folder named "dolphin" next to this repo.
"""
import argparse, datetime, os, re, shutil, sys, urllib.request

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
CODE_SECTIONS = re.compile(r"^(ActionReplay|AR_|Gecko|Patches|OnFrame|WC24Patch|EmuState|Speedhacks|"
                           r"ControllerInterface)", re.I)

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
# Values Dolphin accepts in the file but that do not mean what they look like.
BAD_VALUES = {("video_settings", "msaa"): (lambda v: v.strip() == "0",
              "MSAA = 0 is not a valid level; 1 means off")}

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
    if (tag, path) not in _cache:
        try:
            with urllib.request.urlopen(RAW % (tag, path), timeout=30) as r:
                _cache[(tag, path)] = r.read().decode("utf-8", "replace")
        except Exception as e:
            die("download failed for %s at tag %s: %s" % (path, tag, e))
    return _cache[(tag, path)]


def dol_dir(args):
    d = args.dol or os.environ.get("DOLPHIN_DIR") or os.path.join(os.path.dirname(REPO), "dolphin")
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
        return t.replace("std::", "")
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
           "# Format: '# Key = default'  then  '#   allowed: ...  | shipped files using it: N'.",
           "# Numbers for named options are what Dolphin writes to the file.",
           "# Dolphin ignores a right key in a wrong section without any error: check the [Section].",
           "# Defaults are for a Windows x64 desktop build.",
           "# Controller profiles: Dolphin's source reads them under the pad's own section, so a game file",
           "# should hold both [Controls] and [Wiimote.Controls] (or [GCPad.Controls]) lines. See README.",
           "# %d settings listed; %d left out (list at the bottom: paths, addresses, accounts, dumps)." % (n, len(left)), ""]
    for sec in sorted(secs, key=lambda s: (("." in s), s.lower())):
        out.append("[%s]" % sec)
        for key, r, u, k in sorted(secs[sec], key=lambda x: x[0].lower()):
            out.append("# %s = %s" % (key, default_text(r, enums)))
            out.append("#   allowed: %s  | shipped files using it: %d" % (allowed(r, enums, k), u))
        out.append("")
    out.append("# LEFT OUT: tied to this PC or an account, never for a game file")
    for sec, key, why in sorted(left, key=lambda x: (x[0].lower(), x[1].lower())):
        out.append("#   [%s] %s  (%s)" % (sec, key, why))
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
            if CODE_SECTIONS.match(sec):
                continue
            nkeys += 1
            sl, kl = sec.lower(), key.lower()
            r = settings.get((sl, kl))
            if sl not in valid or r is None:
                bad("%s: [%s] %s is not in the list" % (fn, sec, key))
                continue
            items = enums.get(r["type"].split("::")[-1])
            if items and all(v is not None for _, v in items) and val.strip() not in {str(v) for _, v in items}:
                nvals += 1
                print("   note: %s: [%s] %s = %r is not a listed option (quirk in Dolphin's own file)" % (fn, sec, key, val))
    print("   %d files, %d keys checked, %d odd values" % (nfiles, nkeys, nvals))
    print("RESULT:", "PASS, no gaps found" if not fail else "FAIL, %d gap(s)" % fail)
    sys.exit(1 if fail else 0)


def game_files(gid, rev, base):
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
    problems, notes, profiles = 0, 0, {}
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
            if rec.get("machine"):
                print("  MACHINE-ONLY   [%s] %s belongs in your own Dolphin settings, not a game file" % (sec, key))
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
            if (sl, kl) in TEXT_OPTIONS and val not in TEXT_OPTIONS[(sl, kl)]:
                print("  BAD VALUE      [%s] %s = %s: must be one of %s" % (sec, key, val, " | ".join(TEXT_OPTIONS[(sl, kl)])))
                problems += 1
            if rec["type"] == "profile" and val:
                kind = re.match(r"(pad|gba|wiimote)", kl)[1]
                sub = {"pad": "GCPad", "gba": "GBA", "wiimote": "Wiimote"}[kind]
                prof = os.path.join(dol, "User", "Config", "Profiles", sub, val + ".ini")
                profiles[(key, sl != "controls")] = val
                if not os.path.isfile(prof):
                    print("  MISSING PROFILE  %s = %s: no %s" % (key, val, os.path.relpath(prof, dol)))
                    problems += 1
            sh = shipped.get((sl, kl))
            if sh and sh[0].strip().lower() != val.strip().lower():
                print("  overrides shipped  [%s] %s = %s (Dolphin ships %s in %s)" % (sec, key, val, sh[0], sh[1]))
                notes += 1
    for (kl, dotted), val in list(profiles.items()):
        if not dotted and (kl, True) not in profiles:
            sysname = "GCPad" if kl.lower()[:3] in ("pad", "gba") else "Wiimote"
            print("  ADD LINE  [%s.Controls] %s = %s (Dolphin's source reads the profile under that section)" % (sysname, kl, val))
            problems += 1
    print("%d problem(s), %d override(s) of shipped values" % (problems, notes))
    sys.exit(1 if problems else 0)


def cmd_install(args):
    dol = dol_dir(args)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = os.path.join(dol, "User", "Backup-dolphin-game-setup", stamp)
    jobs = []
    for sub, dest in (("GameSettings", os.path.join(dol, "User", "GameSettings")),
                      (os.path.join("Profiles", "Wiimote"), os.path.join(dol, "User", "Config", "Profiles", "Wiimote")),
                      (os.path.join("Profiles", "GCPad"), os.path.join(dol, "User", "Config", "Profiles", "GCPad")),
                      (os.path.join("Profiles", "GBA"), os.path.join(dol, "User", "Config", "Profiles", "GBA"))):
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
    sub.add_parser("verify").set_defaults(fn=cmd_verify)
    c = sub.add_parser("check")
    c.add_argument("id")
    c.add_argument("--rev", type=int)
    c.set_defaults(fn=cmd_check)
    sub.add_parser("install").set_defaults(fn=cmd_install)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
