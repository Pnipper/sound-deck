"""Live audio analyzer for Sound Deck.

Listens to what Windows is playing (WASAPI loopback, via the free PyAudioWPatch
package) and turns it into spectrum bands and left/right levels. numpy makes the
maths fast; without it a slower pure-Python FFT is used.

If PyAudioWPatch isn't installed, the left/right levels still come from Windows'
own peak meter (no spectrum). Off Windows it produces moving demo data so the
panel can be tried anywhere.
"""
import cmath
import math
import os
import random
import threading
import time

N = 2048                      # samples per analysis block
BANDS = 28                    # spectrum bands, log-spaced
LO_HZ, HI_HZ = 25.0, 18000.0
FLOOR = -72.0                 # dBFS shown as an empty bar

STATE = {"bands": [FLOOR] * BANDS, "l": FLOOR, "r": FLOOR, "lr": FLOOR, "rr": FLOOR,
         "clip": 0.0, "source": "starting", "error": None, "t": 0.0}
_clients = {"last": 0.0}
_lock = threading.Lock()


def edges(rate):
    f = [LO_HZ * (HI_HZ / LO_HZ) ** (i / BANDS) for i in range(BANDS + 1)]
    return [max(1, min(N // 2 - 1, int(round(x * N / rate)))) for x in f]


def db(x):
    return 20 * math.log10(x) if x > 1e-9 else -180.0


def touch():
    """A panel is watching: keep capturing for a few more seconds."""
    _clients["last"] = time.time()


def watching():
    return time.time() - _clients["last"] < 5


def publish(bands, l, r, lr, rr, source):
    with _lock:
        old = STATE["bands"]
        # fast rise, gentle fall, like a real analyzer
        STATE["bands"] = [round(max(b, o - 1.8), 1) for b, o in zip(bands, old)] if bands else STATE["bands"]
        STATE["l"], STATE["r"] = round(max(l, STATE["l"] - 3), 1), round(max(r, STATE["r"] - 3), 1)
        STATE["lr"], STATE["rr"] = round(lr, 1), round(rr, 1)
        if max(l, r) >= -0.3:
            STATE["clip"] = time.time()
        STATE["source"], STATE["t"] = source, time.time()


def snapshot():
    with _lock:
        out = dict(STATE)
    out["clip"] = time.time() - out["clip"] < 1.5
    out["bands"] = [max(FLOOR, b) for b in out["bands"]]
    for k in ("l", "r", "lr", "rr"):
        out[k] = max(FLOOR, out[k])
    return out


# ---------- spectrum maths ----------

try:
    import numpy as np
except ImportError:
    np = None

_WIN = [0.5 - 0.5 * math.cos(2 * math.pi * i / (N - 1)) for i in range(N)]
_WSUM = sum(_WIN)


def _fft(x):
    n = len(x)
    if n == 1:
        return x
    even, odd = _fft(x[0::2]), _fft(x[1::2])
    tw = [cmath.exp(-2j * math.pi * k / n) * odd[k] for k in range(n // 2)]
    return [even[k] + tw[k] for k in range(n // 2)] + [even[k] - tw[k] for k in range(n // 2)]


def spectrum(mono, rate):
    """Amplitude per band in dBFS (a full-scale sine reads about 0 dB)."""
    e = edges(rate)
    if np is not None:
        a = np.abs(np.fft.rfft(np.asarray(mono, dtype=np.float32) * np.hanning(N))) * 2 / (np.hanning(N).sum())
        return [db(float(a[e[i]:max(e[i + 1], e[i] + 1)].max())) for i in range(BANDS)]
    step = 2  # pure Python: analyse every other sample to keep CPU low
    xs = [mono[i] * _WIN[i] for i in range(0, N, step)]
    spec = _fft([complex(v) for v in xs])
    scale = 2 / (_WSUM / step)
    out = []
    for i in range(BANDS):
        a0, a1 = e[i] // step, max(e[i + 1] // step, e[i] // step + 1)
        out.append(db(max(abs(spec[k]) for k in range(a0, min(a1, len(spec) // 2))) * scale) if a0 < len(spec) // 2 else FLOOR)
    return out


def levels(left, right):
    pk = lambda s: max((abs(v) for v in s), default=0.0)
    rms = lambda s: math.sqrt(sum(v * v for v in s) / len(s)) if s else 0.0
    return db(pk(left)), db(pk(right)), db(rms(left)), db(rms(right))


# ---------- sources ----------

def run_loopback():
    """Capture the default output device with PyAudioWPatch. Returns when it stops."""
    import pyaudiowpatch as pyaudio
    import struct
    p = pyaudio.PyAudio()
    try:
        wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        spk = p.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if not spk.get("isLoopbackDevice"):
            for lb in p.get_loopback_device_info_generator():
                if spk["name"] in lb["name"]:
                    spk = lb
                    break
            else:
                raise RuntimeError("No loopback device for " + spk["name"])
        ch = max(1, int(spk["maxInputChannels"]))
        rate = int(spk["defaultSampleRate"])
        stream = p.open(format=pyaudio.paFloat32, channels=ch, rate=rate, input=True,
                        input_device_index=spk["index"], frames_per_buffer=N // 2)
        buf = []
        name = spk["name"]
        blk = 0
        try:
            while watching():
                blk += 1
                raw = stream.read(N // 2, exception_on_overflow=False)
                frames = struct.unpack(f"<{len(raw) // 4}f", raw)
                left = frames[0::ch]
                right = frames[1::ch] if ch > 1 else left
                buf = (buf + [(a + b) / 2 for a, b in zip(left, right)])[-N:]
                l, r, lr, rr = levels(left, right)
                # pure-Python FFT is slower: do it on every third block only
                bands = spectrum(buf, rate) if len(buf) == N and (np is not None or blk % 3 == 0) else None
                publish(bands, l, r, lr, rr, "spectrum: " + name)
        finally:
            stream.stop_stream()
            stream.close()
    finally:
        p.terminate()


def run_windows_meter():
    """Left/right peak levels from Windows' own meter (no spectrum)."""
    import ctypes
    from ctypes import POINTER, byref, c_void_p, wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    def guid(text):
        g = GUID()
        ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), byref(g))
        return g

    def call(obj, idx, argtypes=(), *args, restype=ctypes.HRESULT):
        vt = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        return ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)(vt[idx])(obj, *args)

    try:
        ctypes.oledll.ole32.CoInitialize(None)
    except OSError:
        pass
    enum, dev, meter = c_void_p(), c_void_p(), c_void_p()
    ctypes.oledll.ole32.CoCreateInstance(byref(guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None, 23,
                                         byref(guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")), byref(enum))
    call(enum, 4, (ctypes.c_int, ctypes.c_int, POINTER(c_void_p)), 0, 0, byref(dev))  # eRender, eConsole
    call(dev, 3, (POINTER(GUID), wintypes.DWORD, c_void_p, POINTER(c_void_p)),
         byref(guid("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")), 23, None, byref(meter))
    count = wintypes.UINT()
    call(meter, 4, (POINTER(wintypes.UINT),), byref(count))
    n = max(1, count.value)
    vals = (ctypes.c_float * n)()
    try:
        while watching():
            call(meter, 5, (wintypes.UINT, POINTER(ctypes.c_float)), n, vals)
            l = db(vals[0])
            r = db(vals[1]) if n > 1 else l
            publish(None, l, r, l - 3, r - 3, "levels only")
            time.sleep(0.04)
    finally:
        for o in (meter, dev, enum):
            if o:
                call(o, 2, restype=ctypes.c_ulong)


def run_demo():
    t0 = time.time()
    while watching():
        t = time.time() - t0
        beat = max(0.0, math.sin(t * 2 * math.pi * 1.6)) ** 6
        bands = []
        for i in range(BANDS):
            x = i / (BANDS - 1)
            base = -18 - 22 * x + 10 * beat * (1 - x) ** 3 + 6 * math.sin(t * 3 + i * 0.7) + random.uniform(-3, 3)
            if 0.55 < x < 0.72:
                base += 8 * max(0.0, math.sin(t * 5)) ** 4  # "footsteps"
            bands.append(base)
        l = -9 + 7 * beat + random.uniform(-2, 1)
        r = l + random.uniform(-2, 2)
        publish(bands, l, r, l - 6, r - 6, "demo")
        time.sleep(0.04)


def worker():
    while True:
        if not watching():
            time.sleep(0.25)
            continue
        try:
            if os.name != "nt":
                run_demo()
                continue
            try:
                import pyaudiowpatch  # noqa: F401
                has_lb = True
            except ImportError:
                has_lb = False
            if has_lb:
                run_loopback()
            else:
                STATE["error"] = "Spectrum add-on not installed (levels only)."
                run_windows_meter()
        except Exception as e:  # device changed, Bluetooth reconnect, etc.
            STATE["error"] = str(e)
            STATE["source"] = "reconnecting"
            time.sleep(2)


def start():
    threading.Thread(target=worker, daemon=True).start()
