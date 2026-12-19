#!/usr/bin/env python3
"""Reorder class_defs so every class is defined AFTER its superclass and
interfaces that are present in the dex (ART DexFileVerifier rule:
"Invalid class definition ordering: class with type idx X defined
before superclass with type idx Y"). Stable topological sort (Kahn):
among ready classes, original order is preserved. Records hold only
offsets, so permuting them is safe. Recomputes header SHA-1/Adler32.
Usage: order_classdefs.py [path]
"""
import hashlib
import struct
import sys
import zlib

PATH = sys.argv[1] if len(sys.argv) > 1 else "classes.dex"
d = bytearray(open(PATH, "rb").read())

def u32(o): return struct.unpack_from("<I", d, o)[0]

cds, cdo = u32(96), u32(100)
recs = []
for i in range(cds):
    s = cdo + i * 32
    ti, acc, sup, ioff = struct.unpack_from("<IIII", d, s)
    deps = set()
    if sup != 0xFFFFFFFF:
        deps.add(sup)
    if ioff:
        for k in range(u32(ioff)):
            deps.add(struct.unpack_from("<H", d, ioff + 4 + k * 2)[0])
    recs.append([ti, bytes(d[s:s + 32]), deps])

present = {r[0] for r in recs}
for r in recs:
    r[2] &= present
    r[2].discard(r[0])

done = set()
out = []
remaining = list(range(cds))
while remaining:
    progressed = False
    for idx in list(remaining):
        if recs[idx][2] <= done:
            out.append(idx)
            done.add(recs[idx][0])
            remaining.remove(idx)
            progressed = True
    if not progressed:
        raise SystemExit(f"cycle among remaining classdefs: {remaining}")

if out == list(range(cds)):
    print("already ordered, no change")
else:
    for newpos, oldpos in enumerate(out):
        s = cdo + newpos * 32
        d[s:s + 32] = recs[oldpos][1]
    d[12:32] = hashlib.sha1(bytes(d[32:])).digest()
    struct.pack_into("<I", d, 8, zlib.adler32(bytes(d[12:])) & 0xFFFFFFFF)
    open(PATH, "wb").write(bytes(d))
    print(f"reordered {cds} classdefs; sha256={hashlib.sha256(bytes(d)).hexdigest()}")
