import struct, sys
src, dst = "AndroidManifest.xml", "/tmp/AndroidManifest.splitpatched.xml"
data = bytearray(open(src,"rb").read())
orig_len = len(data)
assert struct.unpack_from("<H", data, 0)[0] == 0x0003, "not binary XML"
# --- locate string pool chunk ---
off = 8
pool = None; pool_off = None
while off < len(data):
    ctype, hsize, csize = struct.unpack_from("<HHI", data, off)
    if csize == 0: break
    if ctype == 0x0001: pool_off = off; pool = (hsize, csize); break
    off += csize
assert pool, "no string pool"
hsize, csize = pool
str_count, style_count, flags, strings_start, styles_start = struct.unpack_from("<IIIII", data, pool_off+8)
utf8 = bool(flags & 0x100)
offsets = struct.unpack_from("<%dI" % str_count, data, pool_off+28)
base = pool_off + strings_start
def utf8_prefix_len(p):
    n=0
    # Android UTF-8 string: charlen then bytelen, each 1-2 bytes (0x80 continuation)
    for _ in range(2):
        b=data[p+n]; n+=1
        if b & 0x80: n+=1
    return n
def decode_at(abs_off):
    if utf8:
        p = abs_off + utf8_prefix_len(abs_off)
        # bytelen is second field; recompute end by scanning to NUL
        end = data.find(b"\x00", p)
        return data[p:end].decode("utf-8", "replace"), p, end-p
    else:
        ln = struct.unpack_from("<H", data, abs_off)[0]; p = abs_off+2
        if ln & 0x8000:
            ln = ((ln & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]; p+=2
        chars=[]
        for i in range(ln): chars.append(struct.unpack_from("<H", data, p+2*i)[0])
        return "".join(chr(c) for c in chars), p, ln*2
strings=[]; spans=[]
for o in offsets:
    s, content_off, blen = decode_at(base+o)
    strings.append(s); spans.append((content_off, blen))
# --- 1) requiredSplitTypes value -> commas (same length; splits into empty entries = none required) ---
target_idx = [i for i,s in enumerate(strings) if s == "base__abi,base__density"]
assert target_idx, "requiredSplitTypes value not found"
for i in target_idx:
    co, blen = spans[i]
    if utf8:
        for k in range(blen): data[co+k] = 0x2C  # ','
    else:
        for k in range(blen//2): struct.pack_into("<H", data, co+2*k, 0x2C)
    print(f"patched string pool idx {i}: 'base__abi,base__density' -> commas (utf8={utf8}, content_off={co}, bytes={blen})")
# --- 2) meta-data com.android.vending.splits.required true -> false ---
def sname(idx): return strings[idx] if 0 <= idx < len(strings) else "?"
patched_meta = 0; saw_root_split_attr = False
off = 8
while off < len(data):
    ctype, hs, cs = struct.unpack_from("<HHI", data, off)
    if cs == 0: break
    if ctype == 0x0102:  # start element
        ns, name_idx, attr_start, attr_size, attr_count = struct.unpack_from("<IIHHH", data, off+16)
        elem = sname(name_idx)
        attr_base = off + 16 + attr_start
        attrs=[]
        for a in range(attr_count):
            ao = attr_base + a*attr_size
            ans, aname, raw = struct.unpack_from("<III", data, ao)
            tsize, res0, dtype, dval = struct.unpack_from("<HBBI", data, ao+12)
            attrs.append((sname(aname), ao, dtype, dval))
        if elem == "manifest":
            saw_root_split_attr = any(n=="requiredSplitTypes" for n,_,_,_ in attrs)
        if elem == "meta-data":
            names = {n:(ao,dt,dv) for n,ao,dt,dv in attrs}
            meta_name = strings[names["name"][2]] if "name" in names and names["name"][1]==0x03 else None
            if meta_name == "com.android.vending.splits.required" and "value" in names:
                ao, dt, dv = names["value"]
                assert dt == 0x12 and dv in (1, 0xFFFFFFFF), (dt, dv)
                struct.pack_into("<I", data, ao+16, 0)  # data field of typedValue (ao+12 header 4B + 4B)
                patched_meta += 1
                print(f"patched meta-data com.android.vending.splits.required true->false at attr offset {ao}")
    off += cs
assert saw_root_split_attr, "requiredSplitTypes attr not seen on <manifest>"
assert patched_meta == 1, patched_meta
assert len(data) == orig_len
open(dst,"wb").write(data)
print(f"written {dst} ({len(data)} bytes, same size)")
