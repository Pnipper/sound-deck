"""Sound Deck: a slider panel for Equalizer APO.

Runs a small web server on this PC only (127.0.0.1) and opens the panel in your
browser. Every change is written to Equalizer APO's config folder as
sounddeck.txt, which config.txt includes. Equalizer APO applies it instantly.

Python standard library for everything except the analyzer's spectrum, which
uses PyAudioWPatch and numpy when installed (Start Sound Deck.bat installs them).
Windows for real use; on other systems it runs in demo mode and writes to
./demo-config so the panel can still be tried.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
# The analyzer add-ons live next to Sound Deck (lib/py3XX), so they are found however it is started,
# including the administrator relaunch, and never clash with other Python projects.
LIB_DIR = os.path.join(HERE, "lib", f"py{sys.version_info[0]}{sys.version_info[1]}")
if os.path.isdir(LIB_DIR):
    sys.path.insert(0, LIB_DIR)


def setup_addons():
    """Install PyAudioWPatch and numpy for the analyzer, if they aren't importable yet.
    Run by Start Sound Deck.bat as `sounddeck.py --setup` before the panel starts."""
    if os.name != "nt":
        return 0
    check = [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import pyaudiowpatch, numpy", LIB_DIR]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if subprocess.run(check, capture_output=True, creationflags=flags).returncode == 0:
        return 0
    print("Installing the analyzer add-ons (one time only, about a minute)...")
    os.makedirs(LIB_DIR, exist_ok=True)
    pip = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "--upgrade",
           "--only-binary=:all:", "--target", LIB_DIR, "PyAudioWPatch", "numpy"]
    try:
        subprocess.run(pip, timeout=600)
    except (OSError, subprocess.SubprocessError) as e:
        print("pip could not run:", e)
    if subprocess.run(check, capture_output=True, creationflags=flags).returncode == 0:
        print("Analyzer add-ons installed.")
        return 0
    print("Could not install them. Sound Deck still works; the analyzer will show levels only.")
    return 1


if "--setup" in sys.argv:
    setup_addons()
    sys.exit(0)

import analyzer  # noqa: E402  (after LIB_DIR is on the path, so numpy is found)

STATE_FILE = os.path.join(HERE, "state.json")
PRESETS_FILE = os.path.join(HERE, "my-presets.json")
UI_FILE = os.path.join(HERE, "ui.html")
OUT_NAME = "sounddeck.txt"
ADDON_DIR = "sounddeck-addons"
PORT = 8765
SR = 48000.0

EQ_FREQS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]

# Gaming sliders: name -> (filter type, centre Hz, Q)
GAME_BANDS = {
    "booms": ("LSC", 110, 0.7),      # explosions, engines, thunder
    "thud": ("PK", 320, 1.2),        # body of footsteps, impacts
    "voices": ("PK", 1800, 1.0),     # dialogue and voice chat presence
    "footsteps": ("PK", 3400, 1.1),  # step detail, reloads, small cues
    "harsh": ("PK", 6500, 1.6),      # gunfire crack, sibilance
    "air": ("HSC", 10000, 0.7),      # sparkle and distance cues
}

DEFAULT = {
    "bypass": False,
    "device": "all",
    "master": 0.0,
    "autoHeadroom": True,
    "game": {k: 0.0 for k in GAME_BANDS},
    "eq": [0.0] * len(EQ_FREQS),
    "lowCut": 0,      # Hz, 0 = off
    "highCut": 0,     # Hz, 0 = off
    "width": 100,     # %
    "balance": 0,     # -100 (left) .. 100 (right)
    "mono": False,
    "swap": False,
    "blend": 0,       # % of each side mixed into the other (headphone fatigue)
    "delayL": 0.0,    # ms
    "delayR": 0.0,
    "surround": {"C": 0.0, "LFE": 0.0, "SL": 0.0, "SR": 0.0, "RL": 0.0, "RR": 0.0},
    "mic": {"on": False, "gain": 0.0, "lowCut": 80, "body": 0.0, "presence": 0.0, "deess": 0.0},
    "addons": {},     # file name -> bool
    "custom": "",
    "stepBoost": 0,   # footsteps button: 0 off, 1 low, 2 medium, 3 high
    "enhance": 0.0,   # 0..10 one-knob clarity, air and width
    "widget": {"alpha": 92, "x": 40, "y": 120},
    "preset": "Flat",
    "autoSwitch": False,
    "games": {},      # exe name -> preset name
}


def g(**kw):
    """Build a preset from DEFAULT with overrides."""
    p = json.loads(json.dumps(DEFAULT))
    for k, v in kw.items():
        if k == "game":
            p["game"].update(v)
        else:
            p[k] = v
    return p


BUILTIN = {
    "Flat": g(),
    "Competitive FPS": g(game={"booms": -6, "thud": 2, "voices": 1, "footsteps": 5, "harsh": -3, "air": 1}, lowCut=40),
    "Battle Royale": g(game={"booms": -5, "thud": 3, "voices": 2, "footsteps": 4, "harsh": -2, "air": 2}, lowCut=35),
    "Story / Cinematic": g(game={"booms": 2, "voices": 2, "air": 2}, width=130,
                           eq=[2, 2, 1, 0, 0, 0, 0, 1, 1, 1]),
    "Night mode": g(game={"booms": -10, "thud": -2, "voices": 4, "footsteps": 1, "harsh": -4}, lowCut=80, master=-2),
    "Voice chat focus": g(game={"booms": -5, "voices": 5, "harsh": -1}, lowCut=60),
    "Music": g(eq=[3, 3, 1, 0, -1, -1, 0, 1, 2, 2], width=115),
    "Headphone comfort": g(game={"harsh": -3, "air": -1}, blend=20, eq=[0, 0, 0, 0, 0, 0, -1, -1, -1, 0]),
}


# Footsteps button levels: (impact boost, step boost, step-top boost, booms cut)
STEP_LEVELS = [None, (1.5, 3.0, 2.0, -2.0), (2.5, 5.0, 3.0, -4.0), (3.5, 7.0, 4.0, -6.0)]
STEP_NAMES = ["Off", "Low", "Medium", "High"]


def fnum(x, nd=2):
    s = f"{x:.{nd}f}"
    return "0.00" if s in ("-0.00",) else s


# ---------- filter maths (RBJ biquads), used for the curve and auto headroom ----------

def biquad(kind, f0, gain, q):
    A = 10 ** (gain / 40.0)
    w0 = 2 * math.pi * f0 / SR
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2 * q)
    if kind == "PK":
        b = [1 + alpha * A, -2 * cw, 1 - alpha * A]
        a = [1 + alpha / A, -2 * cw, 1 - alpha / A]
    elif kind in ("LSC", "HSC"):
        s = 2 * math.sqrt(A) * alpha
        if kind == "LSC":
            b = [A * ((A + 1) - (A - 1) * cw + s), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - s)]
            a = [(A + 1) + (A - 1) * cw + s, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - s]
        else:
            b = [A * ((A + 1) + (A - 1) * cw + s), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - s)]
            a = [(A + 1) - (A - 1) * cw + s, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - s]
    elif kind == "HP":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "LP":
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    else:
        return None
    return b, a


def mag_db(coefs, f):
    b, a = coefs
    w = 2 * math.pi * f / SR
    z1 = complex(math.cos(-w), math.sin(-w))
    z2 = z1 * z1
    h = (b[0] + b[1] * z1 + b[2] * z2) / (a[0] + a[1] * z1 + a[2] * z2)
    return 20 * math.log10(max(abs(h), 1e-9))


CURVE_FREQS = [20 * (20000 / 20) ** (i / 119) for i in range(120)]


def curve(filters):
    co = [biquad(*f) for f in filters]
    co = [c for c in co if c]
    return [round(sum(mag_db(c, f) for c in co), 2) for f in CURVE_FREQS]


# ---------- config generation ----------

def clamp(x, lo, hi):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return lo
    return max(lo, min(hi, x))


def output_filters(s):
    """List of (type, Hz, gain dB, Q) for the output tone stages."""
    out = []
    lc = clamp(s["lowCut"], 0, 300)
    if lc >= 20:
        out.append(("HP", lc, 0.0, 0.707))
    hc = clamp(s["highCut"], 0, 20000)
    if 1000 <= hc < 20000:
        out.append(("LP", hc, 0.0, 0.707))
    for k, (kind, fc, q) in GAME_BANDS.items():
        gn = clamp(s["game"].get(k, 0), -15, 15)
        if abs(gn) >= 0.05:
            out.append((kind, fc, gn, q))
    lvl = int(clamp(s.get("stepBoost", 0), 0, 3))
    if STEP_LEVELS[lvl]:
        imp, st, top, boom = STEP_LEVELS[lvl]
        out += [("PK", 300, imp, 1.3), ("PK", 2700, st, 1.0), ("PK", 4800, top, 1.6), ("LSC", 120, boom, 0.7)]
    en = clamp(s.get("enhance", 0), 0, 10)
    if en >= 0.1:
        out += [("PK", 2500, en * 0.25, 0.8), ("HSC", 9000, en * 0.35, 0.7), ("PK", 250, -en * 0.15, 0.9)]
    for fc, gn in zip(EQ_FREQS, s["eq"]):
        gn = clamp(gn, -15, 15)
        if abs(gn) >= 0.05:
            out.append(("PK", fc, gn, 1.41))
    return out


def stereo_matrix(s):
    w = clamp(s["width"], 0, 200) / 100.0 + clamp(s.get("enhance", 0), 0, 10) * 0.02
    if s["mono"]:
        w = 0.0
    a, b = (1 + w) / 2, (1 - w) / 2
    m = [[a, b], [b, a]]
    c = clamp(s["blend"], 0, 50) / 100.0
    blend = [[1 - c, c], [c, 1 - c]]
    m = [[sum(blend[i][k] * m[k][j] for k in range(2)) for j in range(2)] for i in range(2)]
    if s["swap"]:
        m = [m[1], m[0]]
    return m


def copy_line(m):
    def term(f, src):
        return f"{f:.4f}*{src}"
    return f"Copy: L={term(m[0][0], 'L')}+{term(m[0][1], 'R')} R={term(m[1][0], 'L')}+{term(m[1][1], 'R')}"


def build(s, addon_files=()):
    """Return (config text, output filter list, curve, headroom dB)."""
    s = merge(s)
    lines = ["# Sound Deck - written automatically. Changes made here are overwritten.",
             f"# {time.strftime('%Y-%m-%d %H:%M:%S')}"]
    dev = re.sub(r"[\r\n]", " ", str(s.get("device") or "all")).strip() or "all"
    lines.append(f"Device: {dev}")
    filters = [] if s["bypass"] else output_filters(s)
    cv = curve(filters)
    peak = max(cv) if cv else 0.0
    headroom = -round(max(0.0, peak), 1) if s["autoHeadroom"] else 0.0

    lines.append("Stage: post-mix")
    lines.append("Channel: all")
    if s["bypass"]:
        lines.append("# Bypass is on: output is untouched.")
    else:
        pre = clamp(s["master"], -30, 12) + headroom
        lines.append(f"Preamp: {fnum(pre, 1)} dB")
        for kind, fc, gn, q in filters:
            if kind in ("HP", "LP"):
                lines.append(f"Filter: ON {kind} Fc {fc:g} Hz Q {q}")
            else:
                lines.append(f"Filter: ON {kind} Fc {fc:g} Hz Gain {fnum(gn, 1)} dB Q {q}")
        m = stereo_matrix(s)
        if any(abs(m[i][j] - (1 if i == j else 0)) > 1e-4 for i in range(2) for j in range(2)):
            lines.append(copy_line(m))
        bal = clamp(s["balance"], -100, 100)
        if bal > 0:
            lines += ["Channel: L", f"Preamp: {fnum(20 * math.log10(max(1 - bal / 100, 0.001)), 1)} dB"]
        elif bal < 0:
            lines += ["Channel: R", f"Preamp: {fnum(20 * math.log10(max(1 + bal / 100, 0.001)), 1)} dB"]
        for ch, key in (("L", "delayL"), ("R", "delayR")):
            d = clamp(s[key], 0, 50)
            if d > 0:
                lines += [f"Channel: {ch}", f"Delay: {fnum(d, 2)} ms"]
        for ch, gn in s["surround"].items():
            gn = clamp(gn, -30, 12)
            if abs(gn) >= 0.05 and ch in ("C", "LFE", "SL", "SR", "RL", "RR"):
                lines += [f"Channel: {ch}", f"Preamp: {fnum(gn, 1)} dB"]
        lines.append("Channel: all")
        for name in addon_files:
            if s["addons"].get(name):
                lines.append(f"Include: {ADDON_DIR}\\{name}")
        custom = str(s.get("custom") or "").strip()
        if custom:
            lines.append("# Custom lines")
            lines += [ln.rstrip() for ln in custom.splitlines()]

    mic = s["mic"]
    if mic.get("on"):
        lines += ["", "# Microphone (needs Equalizer APO installed on the mic too)", "Stage: capture", "Channel: all",
                  f"Preamp: {fnum(clamp(mic['gain'], -20, 20), 1)} dB"]
        lc = clamp(mic["lowCut"], 0, 300)
        if lc >= 20:
            lines.append(f"Filter: ON HP Fc {lc:g} Hz Q 0.707")
        for kind, fc, key, q in (("PK", 200, "body", 1.0), ("PK", 3500, "presence", 1.0), ("PK", 7000, "deess", 2.0)):
            gn = clamp(mic.get(key, 0), -12, 12)
            if abs(gn) >= 0.05:
                lines.append(f"Filter: ON {kind} Fc {fc} Hz Gain {fnum(gn, 1)} dB Q {q}")
    return "\n".join(lines) + "\n", filters, cv, headroom


def merge(s):
    base = json.loads(json.dumps(DEFAULT))
    if not isinstance(s, dict):
        return base
    for k, v in s.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            base[k].update(v)
        elif k == "eq" and isinstance(v, list):
            base["eq"] = (list(v) + [0.0] * len(EQ_FREQS))[:len(EQ_FREQS)]
        elif k in base:
            base[k] = v
    return base


# ---------- Equalizer APO location and writing ----------

def find_config_dir():
    if "--config-dir" in sys.argv:
        return sys.argv[sys.argv.index("--config-dir") + 1], True
    if os.name == "nt":
        try:
            import winreg
            for view in (winreg.KEY_WOW64_64KEY, 0):
                try:
                    k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\EqualizerAPO", 0, winreg.KEY_READ | view)
                    path, _ = winreg.QueryValueEx(k, "ConfigPath")
                    if path and os.path.isdir(path):
                        return path, True
                except OSError:
                    pass
        except ImportError:
            pass
        guess = r"C:\Program Files\EqualizerAPO\config"
        if os.path.isdir(guess):
            return guess, True
        return guess, False
    demo = os.path.join(HERE, "demo-config")
    os.makedirs(demo, exist_ok=True)
    return demo, True


CONFIG_DIR, APO_FOUND = find_config_dir()


def ensure_include():
    """Make config.txt include sounddeck.txt once, after backing it up."""
    cfg = os.path.join(CONFIG_DIR, "config.txt")
    try:
        text = open(cfg, encoding="utf-8", errors="replace").read() if os.path.exists(cfg) else ""
    except OSError as e:
        return str(e)
    if re.search(r"^\s*Include:\s*sounddeck\.txt\s*$", text, re.M | re.I):
        return None
    try:
        if os.path.exists(cfg):
            bak = os.path.join(CONFIG_DIR, "config.before-sounddeck.txt")
            if not os.path.exists(bak):
                shutil.copy2(cfg, bak)
        with open(cfg, "a", encoding="utf-8") as fh:
            fh.write(("\n" if text and not text.endswith("\n") else "") + "Include: sounddeck.txt\n")
    except OSError as e:
        return str(e)
    return None


def addon_files():
    d = os.path.join(CONFIG_DIR, ADDON_DIR)
    try:
        return sorted(f for f in os.listdir(d) if f.lower().endswith(".txt"))
    except OSError:
        return []


def write_config(text):
    """Write sounddeck.txt in place. Equalizer APO keeps reading the file, so
    Windows refuses to swap in a replacement; overwriting it works, and a busy
    file usually frees up within a moment, so retry briefly."""
    path = os.path.join(CONFIG_DIR, OUT_NAME)
    data = text.encode("utf-8")
    err = None
    for attempt in range(8):
        try:
            with open(path, "r+b" if os.path.exists(path) else "wb") as fh:
                fh.write(data)
                fh.truncate()
            err = None
            break
        except OSError as e:
            err = str(e)
            time.sleep(0.05 * (attempt + 1))
    tmp = path + ".tmp"  # left behind by older versions
    if os.path.exists(tmp):
        try:
            os.remove(tmp)
        except OSError:
            pass
    return err


LOCK = threading.Lock()
STATE = merge(json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else {})
LAST = {"error": None, "written": None, "auto": None, "rev": 0}


def apply(state):
    global STATE
    with LOCK:
        STATE = merge(state)
        text, filters, cv, head = build(STATE, addon_files())
        if not APO_FOUND and os.name == "nt" and "--config-dir" not in sys.argv:
            err = "APO_MISSING"   # nothing to write to yet; the panel explains how to install it
        else:
            err = ensure_include()
        if not err:
            err = write_config(text)
            if not err:
                LAST["written"] = time.strftime("%H:%M:%S")
        LAST["error"] = err
        LAST["rev"] += 1
        try:
            json.dump(STATE, open(STATE_FILE, "w"), indent=1)
        except OSError:
            pass
        return {"text": text, "curve": cv, "freqs": [round(f, 1) for f in CURVE_FREQS],
                "headroom": head, "error": err, "written": LAST["written"], "rev": LAST["rev"]}


def load_presets():
    try:
        return json.load(open(PRESETS_FILE))
    except (OSError, ValueError):
        return {}


# ---------- auto-switch presets when a game is running ----------

def running_exes():
    if os.name != "nt":
        return set()
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {ln.split('","')[0].strip('"').lower() for ln in out.splitlines() if ln.startswith('"')}


def watcher():
    while True:
        time.sleep(4)
        s = STATE
        if not s.get("autoSwitch") or not s.get("games"):
            continue
        procs = running_exes()
        hit = next((exe for exe in s["games"] if exe.lower() in procs), None)
        if not hit:
            LAST["auto"] = None
            continue
        want = s["games"][hit]
        LAST["auto"] = f"{hit} running"
        if want != s.get("preset"):
            src = BUILTIN.get(want) or load_presets().get(want)
            if src:
                new = merge(src)
                for keep in ("autoSwitch", "games", "device", "addons", "custom", "mic", "widget", "stepBoost"):
                    new[keep] = s.get(keep, new[keep])
                new["preset"] = want
                apply(new)


# ---------- microphone mute (Windows Core Audio, no extra installs) ----------

_DEMO_MIC = {"muted": False}


def _mic_endpoints():
    """Return IAudioEndpointVolume pointers for the default recording devices
    (the normal one and the communications one, which can differ)."""
    import ctypes
    from ctypes import wintypes, POINTER, c_void_p, byref

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    def guid(text):
        g = GUID()
        ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), byref(g))
        return g

    def call(obj, idx, argtypes=(), *args, restype=ctypes.HRESULT):
        vt = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        proto = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
        return proto(vt[idx])(obj, *args)

    def release(obj):
        call(obj, 2, restype=ctypes.c_ulong)

    ole = ctypes.oledll.ole32
    try:
        ole.CoInitialize(None)
    except OSError:
        pass
    enum = c_void_p()
    ole.CoCreateInstance(byref(guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None, 23,
                         byref(guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")), byref(enum))
    seen, out = set(), []
    for role in (0, 2):  # eConsole, eCommunications
        dev = c_void_p()
        try:
            call(enum, 4, (ctypes.c_int, ctypes.c_int, POINTER(c_void_p)), 1, role, byref(dev))  # eCapture
        except OSError:
            continue
        dev_id = ctypes.c_wchar_p()
        call(dev, 5, (POINTER(ctypes.c_wchar_p),), byref(dev_id))
        key = dev_id.value
        ctypes.windll.ole32.CoTaskMemFree(dev_id)
        if key in seen:
            release(dev)
            continue
        seen.add(key)
        vol = c_void_p()
        call(dev, 3, (POINTER(GUID), wintypes.DWORD, c_void_p, POINTER(c_void_p)),
             byref(guid("{5CDF2C82-841E-4546-9722-0CF74078229A}")), 23, None, byref(vol))
        release(dev)
        out.append(vol)
    release(enum)
    return out, call, release


def mic_muted():
    if os.name != "nt":
        return _DEMO_MIC["muted"]
    import ctypes
    try:
        vols, call, release = _mic_endpoints()
        result = None
        for v in vols:
            b = ctypes.c_int()
            call(v, 15, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(b))  # GetMute
            result = bool(b.value) if result is None else (result and bool(b.value))
            release(v)
        return result
    except Exception:
        return None


def set_mic_mute(on):
    if os.name != "nt":
        _DEMO_MIC["muted"] = bool(on)
        return True
    import ctypes
    try:
        vols, call, release = _mic_endpoints()
        for v in vols:
            call(v, 14, (ctypes.c_int, ctypes.c_void_p), 1 if on else 0, None)  # SetMute
            release(v)
        return bool(vols)
    except Exception as e:
        print("Mic mute failed:", e)
        return False


def toggle_mic():
    cur = mic_muted()
    set_mic_mute(not cur)
    LAST["rev"] += 1


# ---------- is Equalizer APO active on the device you're listening to? ----------

APO_CLSID = "{EACD2258-FCAC-4FF4-B36D-419E924A6D79}"   # Equalizer APO's audio-processing object
_DEV_CACHE = {"t": 0.0, "v": None}


def _default_output_id():
    """Windows' current default playback device id, e.g. {0.0.0.00000000}.{guid}."""
    import ctypes
    from ctypes import POINTER, c_void_p, byref

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    def guid(text):
        g = GUID()
        ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), byref(g))
        return g

    def call(obj, idx, argtypes=(), *args, restype=ctypes.HRESULT):
        vt = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        return ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)(vt[idx])(obj, *args)

    ole = ctypes.oledll.ole32
    try:
        ole.CoInitialize(None)
    except OSError:
        pass
    enum, dev = c_void_p(), c_void_p()
    ole.CoCreateInstance(byref(guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None, 23,
                         byref(guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")), byref(enum))
    try:
        call(enum, 4, (ctypes.c_int, ctypes.c_int, POINTER(c_void_p)), 0, 0, byref(dev))  # eRender, eConsole
        dev_id = ctypes.c_wchar_p()
        call(dev, 5, (POINTER(ctypes.c_wchar_p),), byref(dev_id))
        out = dev_id.value
        ctypes.windll.ole32.CoTaskMemFree(dev_id)
        call(dev, 2, restype=ctypes.c_ulong)
        return out
    finally:
        call(enum, 2, restype=ctypes.c_ulong)


def _is_equalizer_apo(clsid):
    """True if this COM class is implemented by Equalizer APO's DLL."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\Classes\\CLSID\\" + clsid + "\\InprocServer32",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return "equalizerapo" in str(winreg.QueryValueEx(k, "")[0]).lower()
    except OSError:
        return False


def output_device_status():
    """{"name": ..., "active": True/False} for the default playback device, or None if unknown.
    "active" means Equalizer APO is installed on that device (ticked in its Device Selector)."""
    if os.name != "nt" or not APO_FOUND:
        return None
    now = time.time()
    if now - _DEV_CACHE["t"] < 5:
        return _DEV_CACHE["v"]
    result = None
    try:
        import winreg
        dev_id = _default_output_id()
        endpoint = dev_id.rsplit(".", 1)[-1] if dev_id else None
        if endpoint:
            base = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\MMDevices\\Audio\\Render\\" + endpoint
            view = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
            name = ""
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + r"\Properties", 0, view) as k:
                    parts = []
                    for prop in ("{a45c254e-df1c-4efd-8020-67d146a850e0},2", "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"):
                        try:
                            parts.append(str(winreg.QueryValueEx(k, prop)[0]))
                        except OSError:
                            pass
                    name = " (".join(parts) + (")" if len(parts) > 1 else "")
            except OSError:
                pass
            active, sysfx_off = False, False
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + r"\FxProperties", 0, view) as k:
                    i = 0
                    while True:
                        try:
                            prop, val, _ = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        i += 1
                        if prop.lower() == "{1da5d803-d492-4edd-8c23-e0c0ffee7f0e},5" and val == 1:
                            sysfx_off = True      # Windows "Audio enhancements" switched off
                        for clsid in re.findall(r"\{[0-9A-Fa-f-]{36}\}", str(val)):
                            if clsid.upper() == APO_CLSID or _is_equalizer_apo(clsid):
                                active = True
            except OSError:
                pass
            result = {"name": name or "your current speakers or headphones",
                      "active": active and not sysfx_off, "enhancementsOff": sysfx_off}
    except Exception:
        result = None
    _DEV_CACHE.update(t=now, v=result)
    return result


# ---------- always-on-top widget window and hotkeys (Windows) ----------

WIDGET_TITLE = "Sound Deck Widget"


def _user32():
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    u.FindWindowW.restype = wintypes.HWND
    u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    u.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.IsWindow.argtypes = [wintypes.HWND]
    return u


def find_widget():
    """The widget's window: its title starts with "Sound Deck Widget" (Edge may add to it)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u = _user32()
        hwnd = u.FindWindowW(None, WIDGET_TITLE)
        if hwnd:
            return hwnd
        found = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def each(h, _):
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(h, buf, 256)
            if buf.value.startswith(WIDGET_TITLE):
                found.append(h)
                return False
            return True
        u.EnumWindows(proto(each), 0)
        return found[0] if found else None
    except Exception:
        return None


WIDGET_W, WIDGET_H = 800, 150  # outer size: the strip plus the window's title bar


def remember_widget_place(hwnd):
    """Save where the person left the widget, so it opens there next time."""
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if _user32().GetWindowRect(hwnd, ctypes.byref(r)) and r.right - r.left > 50:
            STATE["widget"].update({"x": r.left, "y": r.top})
            json.dump(STATE, open(STATE_FILE, "w"), indent=1)
    except Exception:
        pass


def pin_widget(hwnd, place=False):
    """Keep the widget above other windows (including borderless games).
    With place=True also set its size and position, since Edge ignores
    --window-size when it is already running."""
    u = _user32()
    HWND_TOPMOST, SWP_NOMOVE, SWP_NOSIZE, SWP_SHOWWINDOW = -1, 0x2, 0x1, 0x40
    from ctypes import wintypes
    if place:
        w = STATE["widget"]
        u.SetWindowPos(hwnd, wintypes.HWND(HWND_TOPMOST), int(w.get("x", 40)), int(w.get("y", 120)),
                       WIDGET_W, WIDGET_H, SWP_SHOWWINDOW)
    else:
        u.SetWindowPos(hwnd, wintypes.HWND(HWND_TOPMOST), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    widget_alpha(STATE["widget"].get("alpha", 92), hwnd)


def widget_alpha(pct, hwnd=None):
    hwnd = hwnd or find_widget()
    if not hwnd:
        return
    u = _user32()
    GWL_EXSTYLE, WS_EX_LAYERED, LWA_ALPHA = -20, 0x80000, 0x2
    u.SetWindowLongW(hwnd, GWL_EXSTYLE, u.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_LAYERED)
    u.SetLayeredWindowAttributes(hwnd, 0, int(255 * max(30, min(100, pct)) / 100), LWA_ALPHA)


def launch_widget():
    url = f"http://127.0.0.1:{PORT}/#widget"
    w = STATE["widget"]
    args = f'--app={url} --window-size={WIDGET_W},{WIDGET_H} --window-position={int(w.get("x", 40))},{int(w.get("y", 120))}'
    for browser in ("msedge", "chrome"):
        try:
            subprocess.run(f'start "" {browser} {args}', shell=True, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        for _ in range(40):
            time.sleep(0.25)
            hwnd = find_widget()
            if hwnd:
                time.sleep(0.4)  # let Edge finish its own sizing first
                pin_widget(hwnd, place=True)
                return True
    webbrowser.open(url)
    return False


def toggle_widget():
    if os.name != "nt":
        webbrowser.open(f"http://127.0.0.1:{PORT}/#widget")
        return
    hwnd = find_widget()
    if not hwnd:
        launch_widget()
        return
    u = _user32()
    if u.IsWindowVisible(hwnd):
        remember_widget_place(hwnd)
        u.ShowWindow(hwnd, 0)  # SW_HIDE
    else:
        pin_widget(hwnd)


def quick(action):
    new = json.loads(json.dumps(STATE))
    if action == "steps":
        new["stepBoost"] = (int(new.get("stepBoost", 0)) + 1) % 4
    elif action == "bypass":
        new["bypass"] = not new.get("bypass")
    apply(new)


HOTKEYS = {1: ("S", toggle_widget), 2: ("F", lambda: quick("steps")), 3: ("B", lambda: quick("bypass")), 4: ("M", toggle_mic)}


def hotkey_loop():
    """Ctrl+Alt+S widget, F footsteps, B bypass, M mic mute. Work while a game has focus."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, WM_HOTKEY = 0x1, 0x2, 0x4000, 0x0312
    for hid, (key, _) in HOTKEYS.items():
        if not u.RegisterHotKey(None, hid, MOD_ALT | MOD_CONTROL | MOD_NOREPEAT, ord(key)):
            print(f"Hotkey Ctrl+Alt+{key} is taken by another program.")
    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == WM_HOTKEY and msg.wParam in HOTKEYS:
            threading.Thread(target=HOTKEYS[msg.wParam][1], daemon=True).start()


# ---------- web server ----------

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local_only(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self.local_only():
            return self.send(403, {"error": "local only"})
        if self.path in ("/", "/index.html"):
            return self.send(200, open(UI_FILE, "rb").read(), "text/html; charset=utf-8")
        if self.path in ("/icon.png", "/favicon.ico"):
            name, ctype = ("icon.png", "image/png") if self.path == "/icon.png" else ("sounddeck.ico", "image/x-icon")
            try:
                return self.send(200, open(os.path.join(HERE, name), "rb").read(), ctype)
            except OSError:
                return self.send(404, {"error": "no icon"})
        if self.path == "/api/state":
            text, _, cv, head = build(STATE, addon_files())
            return self.send(200, {
                "state": STATE, "builtin": list(BUILTIN), "mine": list(load_presets()),
                "eqFreqs": EQ_FREQS, "configDir": CONFIG_DIR, "apoFound": APO_FOUND,
                "demo": os.name != "nt" or "--config-dir" in sys.argv,
                "addons": addon_files(), "text": text, "curve": cv,
                "freqs": [round(f, 1) for f in CURVE_FREQS], "headroom": head,
                "error": LAST["error"], "written": LAST["written"], "auto": LAST["auto"],
                "rev": LAST["rev"], "stepNames": STEP_NAMES, "windows": os.name == "nt",
                "micMuted": mic_muted(), "output": output_device_status()})
        if self.path == "/api/meter":
            # Server-sent events: about 25 analyzer frames a second while a panel is open.
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while True:
                    analyzer.touch()
                    self.wfile.write(b"data: " + json.dumps(analyzer.snapshot()).encode() + b"\n\n")
                    self.wfile.flush()
                    time.sleep(0.04)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return
        if self.path == "/api/status":
            return self.send(200, {"auto": LAST["auto"], "preset": STATE.get("preset"),
                                   "written": LAST["written"], "rev": LAST["rev"], "micMuted": mic_muted()})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if not self.local_only() or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.send(403, {"error": "refused"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        except ValueError:
            return self.send(400, {"error": "bad json"})
        if self.path == "/api/apply":
            return self.send(200, apply(body.get("state", {})))
        if self.path == "/api/preset/load":
            name = body.get("name")
            src = BUILTIN.get(name) or load_presets().get(name)
            if not src:
                return self.send(404, {"error": "no such preset"})
            new = merge(src)
            for keep in ("autoSwitch", "games", "device", "addons", "custom", "mic", "widget", "stepBoost"):
                new[keep] = STATE.get(keep, new[keep])
            new["preset"] = name
            res = apply(new)
            res["state"] = STATE
            return self.send(200, res)
        if self.path == "/api/widget":
            if "alpha" in body:
                STATE["widget"]["alpha"] = int(clamp(body["alpha"], 30, 100))
                widget_alpha(STATE["widget"]["alpha"])
                try:
                    json.dump(STATE, open(STATE_FILE, "w"), indent=1)
                except OSError:
                    pass
            if body.get("toggle"):
                threading.Thread(target=toggle_widget, daemon=True).start()
            return self.send(200, {"ok": True, "windows": os.name == "nt"})
        if self.path == "/api/quick":
            quick(str(body.get("action")))
            text, _, cv, head = build(STATE, addon_files())
            return self.send(200, {"state": STATE, "text": text, "curve": cv, "freqs": [round(f, 1) for f in CURVE_FREQS],
                                   "headroom": head, "error": LAST["error"], "written": LAST["written"], "rev": LAST["rev"]})
        if self.path == "/api/mic":
            if "muted" in body:
                ok = set_mic_mute(bool(body["muted"]))
            else:
                toggle_mic()
                ok = True
            return self.send(200, {"ok": ok, "micMuted": mic_muted()})
        if self.path == "/api/open-sound-settings":
            if os.name == "nt":
                os.startfile("ms-settings:sound")
            return self.send(200, {"ok": os.name == "nt"})
        if self.path == "/api/preset/save":
            name = str(body.get("name") or "").strip()[:40]
            if not name or name in BUILTIN:
                return self.send(400, {"error": "pick a new name"})
            mine = load_presets()
            mine[name] = merge(body.get("state", STATE))
            mine[name]["preset"] = name
            json.dump(mine, open(PRESETS_FILE, "w"), indent=1)
            return self.send(200, {"mine": list(mine)})
        if self.path == "/api/preset/delete":
            mine = load_presets()
            mine.pop(str(body.get("name")), None)
            json.dump(mine, open(PRESETS_FILE, "w"), indent=1)
            return self.send(200, {"mine": list(mine)})
        self.send(404, {"error": "not found"})


def relaunch_as_admin():
    """Ask Windows for administrator rights and start again, if writing was refused."""
    if os.name != "nt" or "--elevated" in sys.argv:
        return False
    try:
        import ctypes
        if ctypes.windll.shell32.IsUserAnAdmin():
            return False
        args = " ".join(f'"{a}"' for a in [os.path.abspath(__file__)] + sys.argv[1:] + ["--elevated"])
        return ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, args, HERE, 1) > 32
    except Exception:
        return False


def main():
    apply(STATE)
    if LAST["error"] and LAST["error"] != "APO_MISSING" and relaunch_as_admin():
        print("Asking Windows for permission to write Equalizer APO's config...")
        return
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        print("Sound Deck is already running. Opening it.")
        webbrowser.open(f"http://127.0.0.1:{PORT}/")
        return
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=hotkey_loop, daemon=True).start()
    analyzer.start()
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Sound Deck running at {url}")
    print(f"Writing to: {os.path.join(CONFIG_DIR, OUT_NAME)}")
    if LAST["error"] == "APO_MISSING":
        print("Equalizer APO is not installed yet, so Sound Deck can't change any sound.")
        print("Install it from https://sourceforge.net/projects/equalizerapo/ , tick your headphones, restart the PC, then start Sound Deck again.")
    elif LAST["error"]:
        print("Could not write the config:", LAST["error"])
        print("Try right-clicking 'Start Sound Deck.bat' and choosing 'Run as administrator'.")
    dev = output_device_status()
    if dev and not dev["active"]:
        print()
        print(f"Heads up: Equalizer APO is not switched on for {dev['name']}, the device Windows is playing through.")
        print("Sound Deck's sliders won't change anything you hear until it is. To fix it: Start menu > Equalizer APO >")
        if dev.get("enhancementsOff"):
            print("Windows has 'Audio enhancements' switched off for it. Settings > System > Sound > that device >")
            print("turn Audio enhancements on (Device default effects), then start Sound Deck again.")
        else:
            print("Device Selector, tick that device, click OK and restart your PC.")
        print()
    print("Hotkeys: Ctrl+Alt+S widget, Ctrl+Alt+F footsteps, Ctrl+Alt+B bypass, Ctrl+Alt+M mic mute")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
        if "--widget" in sys.argv:
            threading.Thread(target=toggle_widget, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
