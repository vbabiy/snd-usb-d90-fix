"""Model of snd_usb_handle_sync_urb() feedback handling (snap_fb_quirk device), to compare versions.
v1 = the first series, v2 = range check before snap + early return, v3 = snap first (never resets a good format),
shift committed only with an accepted value, re-detect after MAX_REJECTS ignored values in a row.
Self-check: python3 fbsim.py"""
INT_MIN = None

class Ep:
    def __init__(self, freqn, freqmax=None):
        self.freqn, self.freqm, self.freqshift = freqn, freqn, INT_MIN
        self.freqmax = freqmax or freqn + (freqn >> 1)
        self.fb_rejects = 0

def shifted(ep, f):
    detected = False
    if ep.freqshift is INT_MIN:
        shift = 0
        while f < ep.freqn - ep.freqn // 4: f <<= 1; shift += 1
        while f > ep.freqn + ep.freqn // 2: f >>= 1; shift -= 1
        ep.freqshift, detected = shift, True
    elif ep.freqshift >= 0: f <<= ep.freqshift
    else: f >>= -ep.freqshift
    return f, detected

def implausible(ep, f): return f < ep.freqn - ep.freqn // 128 or f > ep.freqn + ep.freqn // 128
def in_range(ep, f): return ep.freqn - ep.freqn // 8 <= f <= ep.freqmax

def v1(ep, f):
    if f == 0: return
    f, detected = shifted(ep, f)
    if implausible(ep, f):
        f = ep.freqm
        if detected: ep.freqshift = INT_MIN
    if in_range(ep, f): ep.freqm = f
    else: ep.freqshift = INT_MIN

def v2(ep, f):
    if f == 0: return
    f, _ = shifted(ep, f)
    if not in_range(ep, f):          # wrong shift (or garbage): re-detect from the next value
        ep.freqshift = INT_MIN
        return
    if implausible(ep, f): return    # keep the last accepted rate
    ep.freqm = f

MAX_REJECTS = 256

def v3(ep, f):
    if f == 0: return
    if ep.freqshift is INT_MIN:          # detect, but commit only if the value is accepted
        shift = 0
        while f < ep.freqn - ep.freqn // 4: f <<= 1; shift += 1
        while f > ep.freqn + ep.freqn // 2: f >>= 1; shift -= 1
    else:
        shift = ep.freqshift
        f = f << shift if shift >= 0 else f >> -shift
    if implausible(ep, f):
        ep.fb_rejects += 1
        if ep.fb_rejects >= MAX_REJECTS:  # a long run: the format itself must be wrong
            ep.fb_rejects, ep.freqshift = 0, INT_MIN
        return
    if in_range(ep, f):
        ep.fb_rejects, ep.freqshift, ep.freqm = 0, shift, f
    else:
        ep.freqshift = INT_MIN

def run(handler, freqn, seq):
    ep = Ep(freqn)
    for f in seq: handler(ep, f)
    return ep

if __name__ == "__main__":
    N48 = 6 << 16  # 48 kHz, high speed: 6 samples per microframe, feedback in 16.16
    good = 0x00060008
    # Sashiko's case: the first value is bogus but lands inside the snap window once shifted
    wedge = [0x0000c100] + [good] * 1000
    e1, e2 = run(v1, N48, wedge), run(v2, N48, wedge)
    print(f"bogus-first-in-window: v1 freqm {e1.freqm:#x} shift {e1.freqshift}   v2 freqm {e2.freqm:#x} shift {e2.freqshift}")
    assert e2.freqm == good and e2.freqshift == 0
    # bursts of the bogus values seen on the D90, between good values, starting with a bogus one
    bogus = [0xd15b, 0x5040, 0x247f, 0x144f, 0x06d9, 0x20e7, 0xa541, 0xc100, 0x0001, 0xffff]
    import random
    random.seed(1)
    for start_bogus in (False, True):
        seq = ([random.choice(bogus)] if start_bogus else []) + [good] * 5
        for _ in range(2000):
            seq += [random.randrange(1, 0x10000) for _ in range(random.randint(1, 8))] + [good] * random.randint(1, 50)
        e = run(v2, N48, seq)
        assert e.freqm == good and e.freqshift == 0, (start_bogus, hex(e.freqm), e.freqshift)
        # never accept a value off by more than 1/128 from nominal
        ep, worst = Ep(N48), 0
        for f in seq:
            v2(ep, f); worst = max(worst, abs(ep.freqm - N48))
        assert worst <= N48 // 128, hex(worst)
    print("v2: 4000 random bogus bursts, both starts: recovers to the true rate, never off by more than 1/128")

    # v2 review: a mid-stream burst resets a good shift, then a bogus value is accepted with a new one
    mid = [good] * 100 + [0xd15b, 0xc100]
    e2, e3 = run(v2, N48, mid), run(v3, N48, mid)
    print(f"mid-stream 0x0.d15b, 0x0.c100: v2 freqm {e2.freqm:#x} shift {e2.freqshift}   v3 freqm {e3.freqm:#x} shift {e3.freqshift}")
    assert e2.freqm != good and e3.freqm == good and e3.freqshift == 0

    # v3, random bursts on a running stream (48 and 192 kHz, random and repeated bogus values):
    # once the first good value is in, freqm never leaves it
    for freqn, good_v in ((N48, good), (24 << 16, 0x00180020)):
        for rep_bogus in (False, True):
            seq = [good_v] * 5
            for _ in range(3000):
                n = random.randint(1, 40)
                burst = [random.randrange(1, 0x10000)] * n if rep_bogus else [random.randrange(1, 0x10000) for _ in range(n)]
                seq += burst + [good_v] * random.randint(1, 50)
            ep, off = Ep(freqn), 0
            for f in seq:
                v3(ep, f); off += ep.freqm != good_v
            assert off == 0, (hex(freqn), rep_bogus, off)
    print("v3: 12000 mid-stream bursts (48/192 kHz, random and repeated values): freqm never moves off the true rate")

    # v3, bogus first value inside the window: wrong for at most MAX_REJECTS values, then recovers
    ep, wrong = Ep(N48), 0
    for f in wedge:
        v3(ep, f); wrong += ep.freqm != good
    print(f"v3 bogus-first-in-window: freqm wrong for {wrong} values, then {ep.freqm:#x} shift {ep.freqshift}")
    assert ep.freqm == good and ep.freqshift == 0 and wrong <= MAX_REJECTS + 1

    # v3, firmware stuck at nominal+1 sample (the Mayflower case) for a long time: ignored, then recovers
    stuck = [good] * 10 + [good + 0x10000] * 5000 + [good] * 10
    e3 = run(v3, N48, stuck)
    assert e3.freqm == good and e3.freqshift == 0
    print("v3: 5000 stuck nominal+1 values ignored, good values picked up again after")
