"""Decode a usbmon pcap (USB_LINUX_MMAPPED): D90 feedback values (iso IN 0x81), audio packet sizes (iso OUT 0x01),
HID writes (intr OUT 0x02). Usage: pcapfb.py file.pcap devnum"""
import struct, sys
data = open(sys.argv[1], "rb").read(); dev = int(sys.argv[2])
off = 24
fb, out_sizes, writes = [], {}, []
while off + 16 <= len(data):
    ts_s, ts_us, incl, orig = struct.unpack_from("<IIII", data, off); off += 16
    pkt = data[off:off + incl]; off += incl
    if len(pkt) < 64: continue
    typ, xfer, ep, devnum = chr(pkt[8]), pkt[9], pkt[10], pkt[11]
    if devnum != dev: continue
    t = ts_s + ts_us / 1e6
    data_len = struct.unpack_from("<I", pkt, 36)[0]
    ndesc = struct.unpack_from("<I", pkt, 60)[0]
    if xfer == 1 and ep == 0x02 and typ == "S": writes.append(t)
    if xfer != 0: continue
    descs = [struct.unpack_from("<iIII", pkt, 64 + 16 * i) for i in range(ndesc)]
    body = pkt[64 + 16 * ndesc:]
    if ep == 0x81 and typ == "C":
        n = len(descs)
        for i, (st, o, ln, _) in enumerate(descs):
            if st == 0 and ln >= 3 and o + 4 <= len(body):
                v = struct.unpack_from("<I", body, o)[0] & (0xFFFFFF if ln == 3 else 0x0FFFFFFF)
                fb.append((t - (n - 1 - i) * 0.001, v))
    elif ep == 0x01 and typ == "S":
        for st, o, ln, _ in descs: out_sizes[ln] = out_sizes.get(ln, 0) + 1
good = [v for _, v in fb if v >> 16]
bad = [(t, v) for t, v in fb if v and not v >> 16]
print(f"HID writes: {len(writes)}   feedback packets: {len(fb)}   normal: {len(good)} (median {sorted(good)[len(good)//2]/65536:.4f})   garbage (top 16 bits 0): {len(bad)}")
print("garbage examples:", [hex(v) for _, v in bad[:8]])
near = [t for t, _ in bad if any(0 <= t - w <= 0.025 for w in writes)]
print(f"garbage within 25 ms after a HID write: {len(near)} of {len(bad)}")
print("audio OUT packet sizes (bytes: count):", dict(sorted(out_sizes.items())))
