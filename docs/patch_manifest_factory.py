"""Patch AndroidManifest.xml (binary) in place, same file size:

1) android:appComponentFactory value
   "androidx.core.app.CoreComponentFactory" (a class that exists only
   in the still-encrypted real dex, NOT in the stub classes.dex)
   -> "android.app.AppComponentFactory" (framework class, always
   loadable at process start).
   Why: Packed donor apps (Tiagomc YouCine, mfcapp) instead use
   android:appComponentFactory="s.h.e.l.l.A" with class A present in
   their stub dex. Our stub dex has no A and no CoreComponentFactory
   (verified: zero ComponentFactory strings/classes in classes.dex),
   but the manifest still names CoreComponentFactory. Android
   instantiates the factory class BEFORE creating the Application
   (LoadedApk.makeApplication -> instantiateAppComponentFactory),
   so launch dies instantly with ClassNotFoundException /
   "Unable to instantiate appComponentFactory" before any shell
   code runs. The plain framework factory is the no-A iJiami
   configuration: Application (PairIP->S) is created from the stub
   dex, attachBaseContext unpacks and swaps in the decrypted dex,
   and later components are instantiated by reflective loading
   through the updated classloader.

2) android:extractNativeLibs false -> true (typed boolean).
   Matches the packed-donor profile (Tiagomc packed manifest:
   extractNativeLibs="true") and makes the installer extract
   lib/<abi>/*.so for the loadLibrary fallback paths on sideloaded
   universal APKs.

Both edits are same-size: pool strings are rewritten in place
(length prefixes adjusted, terminator moved, trailing old bytes
left unreachable), and the boolean is a 4-byte typed-value change.
"""
import struct

SRC = "AndroidManifest.xml"
DST = "/tmp/AndroidManifest.factorypatched.xml"
OLD_FACTORY = "androidx.core.app.CoreComponentFactory"
NEW_FACTORY = "android.app.AppComponentFactory"  # 31 chars, framework boot-classpath class

data = bytearray(open(SRC, "rb").read())
orig_len = len(data)
assert struct.unpack_from("<H", data, 0)[0] == 0x0003, "not binary XML"

# --- locate string pool chunk ---
off = 8
pool_off = None
while off < len(data):
    ctype, hsize, csize = struct.unpack_from("<HHI", data, off)
    if csize == 0:
        break
    if ctype == 0x0001:
        pool_off = off
        break
    off += csize
assert pool_off is not None, "no string pool"
str_count, style_count, flags, strings_start, styles_start = struct.unpack_from(
    "<IIIII", data, pool_off + 8
)
utf8 = bool(flags & 0x100)
offsets = struct.unpack_from("<%dI" % str_count, data, pool_off + 28)
base = pool_off + strings_start


def read_len8(p):
    """Android string-pool UTF-8 length varint -> (value, nbytes)."""
    b0 = data[p]
    if b0 & 0x80:
        return ((b0 & 0x7F) << 8) | data[p + 1], 2
    return b0, 1


def decode_entry(abs_off):
    """-> (text, content_off, byte_len_of_content, prefix_len)"""
    if utf8:
        charlen, n1 = read_len8(abs_off)
        bytelen, n2 = read_len8(abs_off + n1)
        content = abs_off + n1 + n2
        return data[content:content + bytelen].decode("utf-8", "replace"), content, bytelen, n1 + n2
    ln = struct.unpack_from("<H", data, abs_off)[0]
    p = abs_off + 2
    if ln & 0x8000:
        ln = ((ln & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
        p += 2
    chars = [struct.unpack_from("<H", data, p + 2 * i)[0] for i in range(ln)]
    return "".join(chr(c) for c in chars), p, ln * 2, p - abs_off


entries = []
for idx, o in enumerate(offsets):
    text, content_off, blen, plen = decode_entry(base + o)
    entries.append((idx, text, content_off, blen, plen))
strings = [e[1] for e in entries]

targets = [e for e in entries if e[1] == OLD_FACTORY]
assert targets, f"factory string {OLD_FACTORY!r} not found in pool"
new_bytes = NEW_FACTORY.encode("utf-8")
for idx, text, content_off, blen, plen in targets:
    assert len(new_bytes) < blen, "replacement must fit in place"
    if utf8:
        # both length prefixes are single bytes for lengths < 128 here
        assert plen == 2 and len(new_bytes) < 128, "unexpected prefix layout"
        data[content_off - 2] = len(NEW_FACTORY)   # utf16 char count
        data[content_off - 1] = len(new_bytes)     # utf8 byte count
        data[content_off:content_off + len(new_bytes)] = new_bytes
        data[content_off + len(new_bytes)] = 0     # NUL terminator
    else:
        ln_off = content_off - plen
        assert plen == 2, "unexpected utf16 prefix layout"
        struct.pack_into("<H", data, ln_off, len(NEW_FACTORY))
        for i, ch in enumerate(NEW_FACTORY):
            struct.pack_into("<H", data, content_off + 2 * i, ord(ch))
        struct.pack_into("<H", data, content_off + 2 * len(NEW_FACTORY), 0)
    print(f"patched pool idx {idx}: {OLD_FACTORY!r} -> {NEW_FACTORY!r} (utf8={utf8})")

# --- extractNativeLibs false -> true on <application> ---
def sname(i):
    return strings[i] if 0 <= i < len(strings) else "?"


patched = 0
off = 8
while off < len(data):
    ctype, hs, cs = struct.unpack_from("<HHI", data, off)
    if cs == 0:
        break
    if ctype == 0x0102:  # start element
        ns, name_idx, attr_start, attr_size, attr_count = struct.unpack_from(
            "<IIHHH", data, off + 16
        )
        if sname(name_idx) == "application":
            attr_base = off + 16 + attr_start
            for a in range(attr_count):
                ao = attr_base + a * attr_size
                ans, aname, raw = struct.unpack_from("<III", data, ao)
                tsize, res0, dtype, dval = struct.unpack_from("<HBBI", data, ao + 12)
                if sname(aname) == "extractNativeLibs":
                    assert dtype == 0x12 and dval == 0, (dtype, dval)
                    struct.pack_into("<I", data, ao + 16, 0xFFFFFFFF)
                    patched += 1
                    print("patched extractNativeLibs false -> true")
    off += cs
assert patched == 1, f"extractNativeLibs patches: {patched}"

assert len(data) == orig_len
open(DST, "wb").write(data)
print(f"wrote {DST}: {len(data)} bytes (unchanged size)")
