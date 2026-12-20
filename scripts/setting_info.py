"""setting_info.py - reads setting_info.txt (descriptions and ranges) and checks one value. Used by dolphin_settings.py."""
import fnmatch, os, re

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "setting_info.txt")
MARK = {"menu": "Dolphin's menu", "code": "Dolphin's source", "?": "unverified"}
INTS = {"int", "u32", "u16", "u8", "s32", "s16", "u64", "size_t"}
FLOATS = {"float", "double"}
BOOL = re.compile(r"(?i)true|false|0|1")


def load(path=FILE):
    """-> list of (pattern, source, range text, range source, description)"""
    out = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.startswith("#") or not line.strip():
                continue
            parts = [p.strip() for p in line.split("|", 3)]
            m = re.fullmatch(r"(?:(\S+) \[(menu|code|\?)\])?", parts[2]) if len(parts) == 4 else None
            if not m or parts[1] not in MARK:
                raise ValueError("setting_info.txt line %d is not 'Section/Key | source | range | text'" % n)
            out.append((parts[0].lower(), parts[1], m[1] or "", m[2] or "", parts[3]))
    return out


def find(info, section, key):
    """First line that fits, or None."""
    name = ("%s/%s" % (section, key)).lower()
    return next((r for r in info if fnmatch.fnmatchcase(name, r[0])), None)


def number(text, whole):
    """The number Dolphin reads from this text, or None."""
    try:
        if whole:
            return int(text, 0) if not re.fullmatch(r"-?0\d+", text) else int(text, 8)
        return float(text.replace(",", "."))
    except ValueError:
        return None


def limits(rng):
    """"0..5" -> (0, 5, None); "1,2,4" -> (None, None, [1, 2, 4])"""
    if "," in rng:
        return None, None, [float(x) for x in rng.split(",")]
    lo, hi = rng.split("..")
    return float(int(lo, 0) if "x" in lo else lo), float(int(hi, 0) if "x" in hi else hi), None


def wrong_value(kind, val, rng):
    """What is wrong with a True/False or number value, or None. kind: the type name in Dolphin's source."""
    if kind == "bool":
        return None if BOOL.fullmatch(val) else "must be True or False"
    if kind not in INTS | FLOATS:
        return None
    n = number(val, kind in INTS)
    if n is None or n != n:
        return "must be a %snumber" % ("whole " if kind in INTS else "")
    if rng:
        lo, hi, options = limits(rng)
        if options is not None and n not in options:
            return "must be one of %s" % rng.replace(",", ", ")
        if lo is not None and hi is not None and not lo <= n <= hi:
            return "must be from %s to %s" % tuple(rng.split(".."))
    return None
