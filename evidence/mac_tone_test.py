"""Mac tone test: the same benchmark that clicks on Linux. A 440 Hz -20 dBFS tone plays through the D90 (afplay) while
the band 1 enable switch (91 05 = 1) is re-sent 20 times, 0.4 s apart. Count the clicks you hear on the tone.
Linux score: 2-3/20 behind hubs with lowlatency=Y, 20/20 on a rear port with lowlatency=N.

Setup: Topping Tune quit; D90 selected as the Mac's output; nothing else playing.
Needs: python3 -m venv /tmp/hidtest && /tmp/hidtest/bin/pip install hidapi
Run:   /tmp/hidtest/bin/python mac_tone_test.py
Note: if band 1 happens to be off, the first write turns it on (one audible change); the other 19 are no-ops.
"""
import math, struct, subprocess, sys, tempfile, time, wave
import hid

VID, PID = 0x152A, 0x8750

def frame(cmd, sub, val):
    return bytes([0x22, 0x33, 0x20, 1, 1, cmd, sub]) + struct.pack(">i", val) + bytes([0, 0, 0x66, 0x77, 0])

def echoed(dev, f, timeout=0.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = bytes(dev.read(64))
        if len(r) >= 11 and r[:2] == b"\x22\x33" and r[2:11] == f[2:11]:
            return True
        time.sleep(0.001)
    return False

d = next((d for d in hid.enumerate(VID, PID)), None) or sys.exit("no D90 found")
dev = hid.device(); dev.open_path(d["path"]); dev.set_nonblocking(True)
dev.write(b"\x00" + frame(0x11, 0x01, 1))  # open a session; the DAC answers with ~3.2 s of preset dump
last, t0 = time.time(), time.time()
while time.time() - last < 0.5 and time.time() - t0 < 6:
    r = bytes(dev.read(64))
    if r[:2] == b"\x22\x33": last = time.time()
    else: time.sleep(0.002)

rate = 48000
wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
with wave.open(wav, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
    amp = int(32767 * 0.1)
    w.writeframes(b"".join(struct.pack("<hh", s, s) for s in (int(amp * math.sin(2 * math.pi * 440 * n / rate)) for n in range(rate * 12))))
tone = subprocess.Popen(["afplay", wav])
time.sleep(1.5)
f, ok = frame(0x91, 0x05, 1), 0
for _ in range(20):
    dev.write(b"\x00" + f)
    ok += echoed(dev, f)
    time.sleep(0.4)
tone.wait()
print(f"{ok}/20 echoed; now count the clicks you heard")
