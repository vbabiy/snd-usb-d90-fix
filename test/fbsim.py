"""Model of snd_usb_handle_sync_urb() feedback handling (snap_fb_quirk device), to compare versions.
v1 = the sent series, v2 = range check before snap + early return.  Self-check: python3 fbsim.py"""
INT_MIN = None

class Ep:
    def __init__(self, freqn, freqmax=None):
        self.freqn, self.freqm, self.freqshift = freqn, freqn, INT_MIN
        self.freqmax = freqmax or freqn + (freqn >> 1)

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
