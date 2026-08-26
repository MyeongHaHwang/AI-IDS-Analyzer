#!/usr/bin/env python3
"""Generate a tiny synthetic pcap (RFC5737 addresses) for exercising the
causal builder and open-loop scheduler without any restricted data."""
import struct, random, sys
random.seed(7)
GH = struct.pack("<IHHiIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1)
def pkt(ts, sport, dport, size=60):
    eth = b"\x00"*12 + b"\x08\x00"
    ip = bytes([0x45,0,0,40,0,0,0,0,64,6,0,0,192,0,2,1,192,0,2,2])
    tcp = struct.pack(">HHIIBBHHH", sport, dport, 0,0, 5<<4, 0x10, 1024,0,0)
    d = eth+ip+tcp
    sec, usec = int(ts), int((ts-int(ts))*1e6)
    return struct.pack("<IIII", sec, usec, len(d), len(d)) + d
with open(sys.argv[1] if len(sys.argv)>1 else "synth.pcap","wb") as f:
    f.write(GH)
    t=0.0
    for i in range(2000):
        t += random.expovariate(200)
        f.write(pkt(t, 1000+(i%7), 80))
print("wrote synth.pcap")
