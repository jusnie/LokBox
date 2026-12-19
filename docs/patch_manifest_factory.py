#!/usr/bin/env python3
"""Point android:appComponentFactory at s.h.e.l.l.A in AndroidManifest.xml.

The manifest is binary AXML with a UTF-16 string pool. Replaces the pool
string "android.app.AppComponentFactory" (set by PR #23 when class A was
missing) with "s.h.e.l.l.A", fixing pool offsets, chunk size and file size.
Usage: patch_manifest_factory.py [AndroidManifest.xml]
"""
import struct, sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "AndroidManifest.xml"
OLD = "android.app.AppComponentFactory"
NEW = "s.h.e.l.l.A"

d = bytearray(open(PATH, "rb").read())
u = lambda o: struct.unpack_from("<I", d, o)[0]
u16 = lambda o: struct.unpack_from("<H", d, o)[0]

assert u(0) == 0x00080003, "not an AXML file"
off = 8
ty, hs, sz = u16(off), u16(off + 2), u(off + 4)
assert ty == 0x0001 and hs == 28, "first chunk is not the string pool"
sc, stc, flags, sstart, ststart = struct.unpack_from("<IIIII", d, off + 8)
assert not (flags & 0x100), "expected UTF-16 pool"
assert stc == 0, "styles present: refusing to patch"

def getstr(i):
    so = u(off + 28 + i * 4)
    base = off + sstart + so
    ln = u16(base)
    if ln & 0x8000:
        ln = ((ln & 0x7FFF) << 16) | u16(base + 2); hdr = 4
    else:
        hdr = 2
    return d[base + hdr:base + hdr + 2 * ln].decode("utf-16-le"), so, hdr + 2 * ln + 2

idx = None
for i in range(sc):
    s, so, rawlen = getstr(i)
    if s == OLD:
        assert idx is None, "duplicate target string"
        idx, target_off, target_len = i, so, rawlen
    elif s == NEW:
        print(f"pool already contains {NEW!r} at idx {i} (unused?)")
assert idx is not None, f"{OLD!r} not in pool"

def enc(s):
    b = s.encode("utf-16-le")
    return struct.pack("<H", len(s)) + b + b"\x00\x00"

new_raw = enc(NEW)
old_raw_len = target_len
delta = len(new_raw) - old_raw_len
data_base = off + sstart
start = data_base + target_off
assert d[start:start + old_raw_len] == enc(OLD), "pool bytes mismatch"

# adjust offsets of strings stored after the target
for i in range(sc):
    p = off + 28 + i * 4
    so = u(p)
    if i == idx:
        continue
    if so > target_off:
        struct.pack_into("<I", d, p, so + delta)
    else:
        assert so != target_off, f"string {i} shares target data"

d[start:start + old_raw_len] = new_raw
struct.pack_into("<I", d, off + 4, sz + delta)          # pool chunk size
struct.pack_into("<I", d, 4, len(d))                    # file size
open(PATH, "wb").write(bytes(d))
print(f"patched {PATH}: {OLD!r} -> {NEW!r} at pool idx {idx} (delta {delta:+d}B), new size {len(d)}")
