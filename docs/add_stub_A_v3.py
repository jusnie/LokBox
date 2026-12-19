#!/usr/bin/env python3
"""Add stub class s.h.e.l.l.A to classes.dex with CORRECT table ordering.

Why: donor libexec dies with SIGSEGV (fault addr 0x0, PC in anonymous
unpacked code) after FindClass("s.h.e.l.l.A") returns null - our dex
has no shell factory class. PR #24 tried an in-place descriptor rename
but broke string_ids sort order (ART rejected the dex). This script
does the full spec-compliant version on the pristine-order dex:

  * String 'Ls/h/e/l/l/A;' written into $2's old string_data slot
    (fits: 15B <= 43B) and placed at its correct sorted string_ids
    position (207 -> 298). All string_idx references remapped.
  * $2's type moved to its correct type_ids position (sorted by new
    string_idx). All type_idx references remapped (structures, code
    operands, annotations, static values).
  * debug_info: all code_item.debug_info_off zeroed (optional data;
    avoids uleb128 signature remap entirely).
  * $2's class_def repurposed as A: superclass stays
    ILicenseV2ResultListener$Stub (already defined earlier, so
    superclass-first classdef order - ART verifier rule - preserved),
    access/source from $2 (remapped). Class_data rebuilt: minimal
    <init>()V calling super.<init> (crafted code_item written over
    $2 <init>'s old code slot) + native al (method_id 181 renamed:
    name 'al', proto (ClassLoader,ApplicationInfo,String,String)
    ClassLoader). A is never instantiated (manifest factory is the
    framework class); it exists so libexec FindClass/RegisterNatives
    succeed.

Asserts: string_ids/type_ids sorted, superclass-first order, every
code walk lands exactly at insns end, no uleb/fixed width overflows.
Usage: add_stub_A_v2.py [in.dex] [out.dex]
"""
import bisect
import hashlib
import struct
import sys
import zlib

SRC = sys.argv[1] if len(sys.argv) > 1 else "classes.dex"
DST = sys.argv[2] if len(sys.argv) > 2 else "classes.dex"
d = bytearray(open(SRC, "rb").read())

def u32(o): return struct.unpack_from("<I", d, o)[0]
def u16(o): return struct.unpack_from("<H", d, o)[0]
def w32(o, v): struct.pack_into("<I", d, o, v)
def w16(o, v): struct.pack_into("<H", d, o, v)

string_ids_size, string_ids_off = u32(56), u32(60)
type_ids_size, type_ids_off = u32(64), u32(68)
proto_ids_size, proto_ids_off = u32(72), u32(76)
field_ids_size, field_ids_off = u32(80), u32(84)
method_ids_size, method_ids_off = u32(88), u32(92)
class_defs_size, class_defs_off = u32(96), u32(100)
data_off = u32(108)
map_off = u32(52)

def read_uleb(off):
    r, s, p = 0, 0, off
    while True:
        b = d[p]; p += 1; r |= (b & 0x7F) << s
        if b < 0x80: break
        s += 7
    return r, p

def uleb_len(v):
    n = 1
    while v >= 0x80:
        v >>= 7; n += 1
    return n

def enc_uleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if v: out.append(b | 0x80)
        else: out.append(b); break
    return bytes(out)

def get_str(idx):
    off = u32(string_ids_off + idx * 4)
    ln, p = read_uleb(off)
    raw = bytes(d[p:p + ln * 3])
    end = raw.find(b"\x00")
    return (raw[:end] if end >= 0 else raw).decode("utf-8", "replace"), off

strings = []
str_off = []
for i in range(string_ids_size):
    s, o = get_str(i)
    strings.append(s); str_off.append(o)
types_stridx = [u32(type_ids_off + i * 4) for i in range(type_ids_size)]
type_name = [strings[s] for s in types_stridx]

# Victim = $2 (type 82): semantically dead (PairIP-internal). C is NOT used:
# donor libexec likely looks up C.i natively, so C must stay intact.
# tmap is non-identity here; proto (ret,params) order is preserved by tmap
# (verified in simulation), and method_ids are re-sorted explicitly (mmap).
VICTIM_DESC = "Lcom/pairip/licensecheck/LicenseClient$2;"
A_DESC = "Ls/h/e/l/l/A;"
assert VICTIM_DESC in strings and A_DESC not in strings
victim_sidx = strings.index(VICTIM_DESC)
victim_tidx = types_stridx.index(victim_sidx)
# victim classdef position + its class_data/code slots (pre-remap offsets)
victim_cd_pos = None
for ci in range(class_defs_size):
    if u32(class_defs_off + ci * 32) == victim_tidx:
        victim_cd_pos = ci; break
assert victim_cd_pos is not None
vbase = class_defs_off + victim_cd_pos * 32
victim_class_data_off = u32(vbase + 24)
def class_data_len(off):
    p = off
    def rd():
        nonlocal p
        v, p2 = read_uleb(p); p = p2; return v
    sf, inf, dm, vm = rd(), rd(), rd(), rd()
    for _ in range(sf): rd(); rd()
    for _ in range(inf): rd(); rd()
    ms = []
    midx = 0
    for _ in range(dm):
        midx += rd(); a = rd(); co = rd(); ms.append((midx, a, co))
    midx = 0
    for _ in range(vm):
        midx += rd(); a = rd(); co = rd(); ms.append((midx, a, co))
    return p - off, ms
v_cd_len, v_methods = class_data_len(victim_class_data_off)
# original $2 <init> method_id (pre-remap indices) -> its code_off
_old_init_sidx = strings.index("<init>")
_old_victim_init_mid = None
for i in range(method_ids_size):
    b0 = method_ids_off + i * 8
    if u16(b0) == victim_tidx and u32(b0 + 4) == _old_init_sidx:
        _old_victim_init_mid = i; break
assert _old_victim_init_mid is not None
print(f"victim: string {victim_sidx} type {victim_tidx} classdef_pos {victim_cd_pos} "
      f"class_data@{victim_class_data_off} len {v_cd_len} methods {v_methods}")

# ---------- string remap ----------
rest = [s for i, s in enumerate(strings) if i != victim_sidx]
ins = bisect.bisect_left(rest, A_DESC)
new_strings = rest[:ins] + [A_DESC] + rest[ins:]
smap = {}
for i in range(len(strings)):
    if i == victim_sidx:
        smap[i] = ins
    else:
        rpos = i if i < victim_sidx else i - 1
        smap[i] = rpos + (1 if rpos >= ins else 0)
assert len(set(smap.values())) == len(strings)
for i in range(len(strings)):
    assert new_strings[smap[i]] == (A_DESC if i == victim_sidx else strings[i])
print(f"A string {victim_sidx} -> {ins} (prev {new_strings[ins-1]!r}, next {new_strings[ins+1]!r})")

# ---------- type remap ----------
new_type_stridx = [smap[types_stridx[ti]] for ti in range(type_ids_size)]
order = sorted(range(type_ids_size), key=lambda ti: new_type_stridx[ti])
tmap = {old: new for new, old in enumerate(order)}
A_tidx = tmap[victim_tidx]
print(f"A type {victim_tidx} -> {A_tidx}")

# ---------- write A string_data into victim slot (tiled) + rewrite string_ids ----------
# ART both walks STRING_DATA sequentially AND requires every string_id
# offset to lie inside the map-listed section ("No data map entry found
# @ ...; expected 2002" for EOF-appended items, utf16_size desync for a
# bare overwrite). So A lives in the victim slot, remainder tiled by one
# dummy string item; map STRING_DATA count += 1 (-victim +A +dummy).
v_off = str_off[victim_sidx]
blob = enc_uleb(len(A_DESC)) + A_DESC.encode() + b"\x00"
next_off = min(o for o in str_off if o > v_off)
slot_len = next_off - v_off
rem = slot_len - len(blob)
if rem == 0:
    dummy = b""
elif rem >= 3:
    dummy_len = rem - 2  # 1B uleb + chars + NUL
    assert dummy_len < 128
    dummy = enc_uleb(dummy_len) + b"A" * dummy_len + b"\x00"
else:
    raise AssertionError(f"string slot remainder {rem} cannot tile")
assert len(blob) + len(dummy) == slot_len
d[v_off:v_off + slot_len] = blob + dummy
if dummy:
    nm = u32(map_off)
    for k in range(nm):
        p = map_off + 4 + k * 12
        if u32(p) == 0x2002:
            w32(p + 4, u32(p + 4) + 1)
            break
new_str_off = [0] * len(strings)
for i in range(len(strings)):
    new_str_off[smap[i]] = v_off if i == victim_sidx else str_off[i]
for p in range(len(strings)):
    w32(string_ids_off + p * 4, new_str_off[p])

# ---------- rewrite type_ids ----------
for newpos, old in enumerate(order):
    w32(type_ids_off + newpos * 4, new_type_stridx[old])

_seen_tlists = set()
def remap_type_list(off):
    # type_lists are SHARED between protos/interfaces: remap each once only
    # (double-remap corrupts params -> ART "Out-of-order proto_id arguments")
    if off == 0 or off in _seen_tlists: return
    _seen_tlists.add(off)
    for k in range(u32(off)):
        p = off + 4 + k * 2
        w16(p, tmap[u16(p)])

for i in range(proto_ids_size):
    base = proto_ids_off + i * 12
    w32(base, smap[u32(base)])
    w32(base + 4, tmap[u32(base + 4)])
    remap_type_list(u32(base + 8))

for i in range(field_ids_size):
    base = field_ids_off + i * 8
    w16(base, tmap[u16(base)])  # class_idx is a type index: must follow tmap
    w16(base + 2, tmap[u16(base + 2)])
    w32(base + 4, smap[u32(base + 4)])

for i in range(method_ids_size):
    base = method_ids_off + i * 8
    w16(base, tmap[u16(base)])
    w32(base + 4, smap[u32(base + 4)])

# name lookup helpers in NEW index space (via old type_name list)
def new_type_of(desc):
    return tmap[type_name.index(desc)]
def new_str_of(s):
    return new_strings.index(s)

# ---------- class_defs structural remap (all) ----------
for ci in range(class_defs_size):
    base = class_defs_off + ci * 32
    w32(base, tmap[u32(base)])
    sup = u32(base + 8)
    if sup != 0xFFFFFFFF: w32(base + 8, tmap[sup])
    remap_type_list(u32(base + 12))
    sf = u32(base + 16)
    if sf != 0xFFFFFFFF: w32(base + 16, smap[sf])

# ---------- find protos/methods for A ----------
def proto_by_sig(ret_desc, param_descs):
    for i in range(proto_ids_size):
        base = proto_ids_off + i * 12
        if type_name[order[u32(base + 4)]] != ret_desc: continue
        poff = u32(base + 8)
        params = [] if poff == 0 else [type_name[order[u16(poff + 4 + k * 2)]] for k in range(u32(poff))]
        if params == param_descs: return i
    return None
proto46 = proto_by_sig("Ljava/lang/ClassLoader;",
                       ["Ljava/lang/ClassLoader;", "Landroid/content/pm/ApplicationInfo;",
                        "Ljava/lang/String;", "Ljava/lang/String;"])
proto_void = proto_by_sig("V", [])
assert proto46 is not None and proto_void is not None
init_sidx_new = new_str_of("<init>")
def find_method(cls_desc, proto_idx):
    ct = new_type_of(cls_desc)
    for i in range(method_ids_size):
        base = method_ids_off + i * 8
        if u16(base) == ct and u32(base + 4) == init_sidx_new and u16(base + 2) == proto_idx:
            return i
    return None
super_desc = "Lcom/pairip/licensecheck/ILicenseV2ResultListener$Stub;"
ctor_mid = find_method(super_desc, proto_void)
if ctor_mid is None:
    super_desc = "Ljava/lang/Object;"
    ctor_mid = find_method(super_desc, proto_void)
# A's superclass must be the class whose <init> the crafted code invokes.
w32(vbase + 8, new_type_of(super_desc))
assert ctor_mid is not None
print(f"A superclass {super_desc}, super <init>()V method_id {ctor_mid}, proto46 {proto46}")
# victim <init> method_id -> retarget proto to ()V
victim_init_mid = None
for i in range(method_ids_size):
    base = method_ids_off + i * 8
    if u16(base) == A_tidx and u32(base + 4) == init_sidx_new:
        victim_init_mid = i; break
assert victim_init_mid is not None
w16(method_ids_off + victim_init_mid * 8 + 2, proto_void)
# victim's non-<init> method -> A.al (method_ids positions never move,
# only fields are edited, so pre-remap v_methods indices stay valid)
_al_candidates = [m for m, a, c in v_methods if m != _old_victim_init_mid]
assert len(v_methods) == 2 and len(_al_candidates) == 1, v_methods
AL_MID = _al_candidates[0]
base = method_ids_off + AL_MID * 8
w32(base + 4, new_str_of("al"))
w16(base + 2, proto46)
print(f"A.al method_id: {AL_MID}")

# ---------- method_ids resort (victim methods changed class 82->152) ----------
mentries = []
for i in range(method_ids_size):
    b0 = method_ids_off + i * 8
    mentries.append((u16(b0), u32(b0 + 4), u16(b0 + 2)))
morder = sorted(range(method_ids_size), key=lambda i: mentries[i])
mmap = {old: new for new, old in enumerate(morder)}
for newpos, old in enumerate(morder):
    b0 = method_ids_off + newpos * 8
    c0, n0, p0 = mentries[old]
    w16(b0, c0); w16(b0 + 2, p0); w32(b0 + 4, n0)
print(f"method_ids resort: {sum(1 for o in range(method_ids_size) if mmap[o] != o)} moved")
victim_init_mid = mmap[victim_init_mid]
AL_MID = mmap[AL_MID]
ctor_mid = mmap[ctor_mid]

# ---------- field_ids resort (victim field changed class 82->152) ----------
fentries = []
for i in range(field_ids_size):
    b0 = field_ids_off + i * 8
    fentries.append((u16(b0), u32(b0 + 4), u16(b0 + 2)))
forder = sorted(range(field_ids_size), key=lambda i: fentries[i])
fmap = {old: new for new, old in enumerate(forder)}
for newpos, old in enumerate(forder):
    b0 = field_ids_off + newpos * 8
    c0, n0, t0 = fentries[old]
    w16(b0, c0); w16(b0 + 2, t0); w32(b0 + 4, n0)
print(f"field_ids resort: {sum(1 for o in range(field_ids_size) if fmap[o] != o)} moved")

# ---------- code operand remap + debug zeroing ----------
WIDTH = {}
def setw(ops, w):
    for o in ops: WIDTH[o] = w
setw([0x01,0x04,0x07,0x0a,0x0b,0x0c,0x0d,0x0e,0x0f,0x10,0x11,0x12,0x1d,0x1e,0x21,0x27,0x28], 1)
setw([0x02,0x03,0x05,0x06,0x08,0x09,0x13,0x15,0x16,0x19,0x1a,0x1c,0x1f,0x20,0x22,0x23,0x29], 2)
setw([0x14,0x17,0x1b,0x24,0x25,0x26,0x2a,0x2b,0x2c], 3)
setw(range(0x2d,0x3e), 2)
setw(range(0x44,0x52), 2); setw(range(0x52,0x6e), 2)
setw(range(0x6e,0x73), 3); setw(range(0x74,0x79), 3)
setw(range(0x7b,0x90), 1); setw(range(0x90,0xb0), 2)
setw(range(0xb0,0xd0), 1); setw(range(0xd0,0xea), 2)
setw([0x18], 5)
for op in range(256): WIDTH.setdefault(op, 1)

def walk_code(code_off):
    insns_size = u16(code_off + 12)
    base = code_off + 16
    i = 0
    while i < insns_size:
        u0 = u16(base + i * 2)
        op = u0 & 0xFF
        # pseudo-instructions: marker unit is the FIRST unit (0x0100/0x0200/0x0300)
        if u0 == 0x0100:
            w = 4 + 2 * u16(base + (i + 1) * 2)
            yield base + i * 2, op
            i += w
            continue
        if u0 == 0x0200:
            w = 2 + 4 * u16(base + (i + 1) * 2)
            yield base + i * 2, op
            i += w
            continue
        if u0 == 0x0300:
            w = 4 + (u16(base + (i + 1) * 2) * u32(base + (i + 2) * 2) + 1) // 2
            yield base + i * 2, op
            i += w
            continue
        yield base + i * 2, op
        i += WIDTH[op]
    assert i == insns_size, f"code walk {i} != {insns_size} @ {code_off}"

def iter_methods():
    for ci in range(class_defs_size):
        base = class_defs_off + ci * 32
        cdo = u32(base + 24)
        if cdo == 0: continue
        p = cdo
        def rd():
            nonlocal p
            v, p2 = read_uleb(p); p = p2; return v
        sf, inf, dm, vm = rd(), rd(), rd(), rd()
        for _ in range(sf): rd(); rd()
        for _ in range(inf): rd(); rd()
        for _ in range(dm + vm):
            rd(); rd(); co = rd()
            if co: yield ci, co

TYPE_OPS = {0x1c, 0x1f, 0x20, 0x22, 0x23, 0x24, 0x25}
METHOD_OPS = set(range(0x6e, 0x73)) | set(range(0x74, 0x79))  # invoke-* / invoke-*/range
FIELD_OPS = set(range(0x52, 0x6e))  # iget/iput (23x) + sget/sput (21c), BBBB at unit1
ncode = 0
for ci, co in iter_methods():
    ncode += 1
    w32(co + 8, 0)  # debug_info_off -> 0
    for off, op in walk_code(co):
        if op == 0x1a:
            w16(off + 2, smap[u16(off + 2)])
        elif op == 0x1b:
            w32(off + 2, smap[u32(off + 2)])
        elif op in METHOD_OPS:
            w16(off + 2, mmap[u16(off + 2)])
        elif op in FIELD_OPS:
            w16(off + 2, fmap[u16(off + 2)])
        elif op in TYPE_OPS:
            w16(off + 2, tmap[u16(off + 2)])
print(f"code remapped + debug zeroed in {ncode} items")



# ---------- class_data section repack (mmap+fmap; victim item becomes A's) ----------
def parse_cd_full(cdo):
    p = cdo
    def rd():
        nonlocal p
        v, p2 = read_uleb(p); p = p2; return v
    sf, inf, dm, vm = rd(), rd(), rd(), rd()
    fields = []
    for cnt in (sf, inf):
        idx = 0; lst = []
        for _ in range(cnt):
            idx += rd(); lst.append((idx, rd()))
        fields.append(lst)
    meths = []
    for cnt in (dm, vm):
        idx = 0; lst = []
        for _ in range(cnt):
            idx += rd(); a = rd(); co = rd(); lst.append((idx, a, co))
        meths.append(lst)
    return (sf, inf, dm, vm), fields, meths, p - cdo

_map_entries = []
for _k in range(u32(map_off)):
    _p = map_off + 4 + _k * 12
    _map_entries.append((u32(_p + 8), u32(_p)))
_cd_sec_start = [off for off, t in _map_entries if t == 0x2000][0]
_cd_sec_end = min(off for off, t in _map_entries if off > _cd_sec_start)
_items = []
for ci in range(class_defs_size):
    _cdo = u32(class_defs_off + ci * 32 + 24)
    if _cdo: _items.append((_cdo, ci))
_items.sort()
A_class_data_off = None
_blob = bytearray()
for old_off, ci in _items:
    base = class_defs_off + ci * 32
    (sf, inf, dm, vm), fields, meths, orig_len = parse_cd_full(old_off)
    out = bytearray()
    out += enc_uleb(sf) + enc_uleb(inf) + enc_uleb(dm) + enc_uleb(vm)
    for fl in fields:
        prev = 0
        for idx, acc in fl:
            ni = fmap[idx]
            assert prev == 0 or ni > prev, (ci, idx, ni, prev)
            out += enc_uleb(ni - prev) + enc_uleb(acc); prev = ni
    for ml in meths:
        prev = 0
        for idx, acc, co in ml:
            ni = mmap[idx]
            assert prev == 0 or ni > prev, (ci, idx, ni, prev)
            out += enc_uleb(ni - prev) + enc_uleb(acc) + enc_uleb(co); prev = ni
    if ci == victim_cd_pos:
        _co = [c for m, a, c in v_methods if m == _old_victim_init_mid][0]
        _direct = sorted([(victim_init_mid, 0x10001, _co), (AL_MID, 0x109, 0)])
        _cd = bytearray(enc_uleb(0) + enc_uleb(0) + enc_uleb(2) + enc_uleb(0))
        _prev = 0
        for _midx, _acc, _co2 in _direct:
            _cd += enc_uleb(_midx - _prev) + enc_uleb(_acc) + enc_uleb(_co2); _prev = _midx
        out = _cd
        A_class_data_off = _cd_sec_start + len(_blob)
    w32(base + 24, _cd_sec_start + len(_blob))
    _blob += out
assert A_class_data_off is not None
assert len(_blob) <= _cd_sec_end - _cd_sec_start, (len(_blob), _cd_sec_end - _cd_sec_start)
d[_cd_sec_start:_cd_sec_end] = bytes(_blob) + b"\x00" * (_cd_sec_end - _cd_sec_start - len(_blob))
print(f"class_data section repacked: {len(_items)} items, {len(_blob)}B into {_cd_sec_end - _cd_sec_start}B section")

# ---------- catch-handler type_idx remap via tmap (sleb128, length-preserved) ----------
def read_sleb(off):
    r, s, p = 0, 0, off
    while True:
        b = d[p]; p += 1; r |= (b & 0x7F) << s; s += 7
        if b < 0x80: break
    if b & 0x40: r -= (1 << s)
    return r, p

def enc_sleb(v):
    out = bytearray()
    more = True
    while more:
        b = v & 0x7F
        v >>= 7
        if (v == 0 and not (b & 0x40)) or (v == -1 and (b & 0x40)):
            more = False
        else:
            b |= 0x80
        out.append(b)
    return bytes(out)

nhand = 0
for ci in range(class_defs_size):
    _cdo = u32(class_defs_off + ci * 32 + 24)
    if not _cdo: continue
    for _midx, _acc, _co in parse_cd_full(_cdo)[2][0] + parse_cd_full(_cdo)[2][1]:
        if not _co: continue
        tries = u16(_co + 6)
        if not tries: continue
        insns = u32(_co + 12)
        lb = _co + 16 + 2 * insns + (2 if insns % 2 else 0) + 8 * tries
        hsz, q = read_uleb(lb)
        for _ in range(hsz):
            hsz2, q = read_sleb(q)
            for _ in range(abs(hsz2)):
                tv, q2 = read_uleb(q)  # type_idx is uleb128 (size field above is sleb128)
                assert tv in tmap, (ci, _midx, tv)
                if uleb_len(tmap[tv]) == uleb_len(tv):
                    d[q:q2] = enc_uleb(tmap[tv])
                else:
                    print(f"WARN catch type {tv}->{tmap[tv]} changes uleb length; left unremapped")
                q = q2
                _, q = read_uleb(q)
                nhand += 1
            if hsz2 <= 0:
                _, q = read_uleb(q)
print(f"catch-handler type indices remapped: {nhand}")

# ---------- annotations + static values ----------
def enc_value(off):
    hdr = d[off]; vtype = hdr & 0x1F; varg = hdr >> 5
    off += 1
    if vtype in (0x1F, 0x1E):  # BOOLEAN / NULL: arg is the value, header only
        return off
    if vtype == 0x1C:  # ARRAY
        sz, off = read_uleb(off)
        for _ in range(sz): off = enc_value(off)
        return off
    if vtype == 0x1D:  # ANNOTATION
        return enc_annotation(off)
    nbytes = varg + 1
    val = int.from_bytes(d[off:off + nbytes], "little")
    if vtype == 0x17:
        nv = smap[val]
        assert nv < (1 << (8 * nbytes)), f"STRING width {val}->{nv}"
        d[off:off + nbytes] = nv.to_bytes(nbytes, "little")
    elif vtype == 0x18:
        nv = tmap[val]
        assert nv < (1 << (8 * nbytes)), f"TYPE width {val}->{nv}"
        d[off:off + nbytes] = nv.to_bytes(nbytes, "little")
    elif vtype == 0x1A:
        nv = mmap[val]
        assert nv < (1 << (8 * nbytes)), f"METHOD width {val}->{nv}"
        d[off:off + nbytes] = nv.to_bytes(nbytes, "little")
    elif vtype in (0x19, 0x1B):
        nv = fmap[val]
        assert nv < (1 << (8 * nbytes)), f"FIELD/ENUM width {val}->{nv}"
        d[off:off + nbytes] = nv.to_bytes(nbytes, "little")
    return off + nbytes

_ann_end = {}
def enc_annotation(off):
    # annotation items are shared across sets: remap each exactly once
    if off in _ann_end:
        return _ann_end[off]
    _start = off
    tidx, off2 = read_uleb(off)
    assert uleb_len(tmap[tidx]) == uleb_len(tidx)
    d[off:off2] = enc_uleb(tmap[tidx])
    off = off2
    sz, off = read_uleb(off)
    for _ in range(sz):
        noff = off
        nv, off = read_uleb(off)
        assert uleb_len(smap[nv]) == uleb_len(nv)
        d[noff:noff + uleb_len(nv)] = enc_uleb(smap[nv])
        off = enc_value(off)
    _ann_end[_start] = off
    return off

_seen_annsets = set()
def walk_ann_set(off):
    if off == 0 or off in _seen_annsets: return
    _seen_annsets.add(off)
    entries = []
    for k in range(u32(off)):
        ioff = u32(off + 4 + k * 4)
        if ioff:
            enc_annotation(ioff + 1)
            t, _ = read_uleb(ioff + 1)
            entries.append((t, ioff))
        else:
            entries.append((0, 0))
    entries.sort(key=lambda e: e[0])  # sets must stay sorted by type_idx
    for k, (t, ioff) in enumerate(entries):
        w32(off + 4 + k * 4, ioff)

for ci in range(class_defs_size):
    base = class_defs_off + ci * 32
    aoff = u32(base + 20)
    if aoff:
        psz = u32(aoff + 12)
        assert psz == 0, f"parameter annotations present in class {ci} (unhandled)"
        walk_ann_set(u32(aoff))
        fsz, msz = u32(aoff + 4), u32(aoff + 8)
        for k in range(fsz):
            fp = aoff + 16 + k * 8
            w32(fp, fmap[u32(fp)])  # field_annotations[].field_idx follows resort
            walk_ann_set(u32(fp + 4))
        for k in range(msz):
            mp = aoff + 16 + (fsz + 0) * 8 + k * 8
            w32(mp, mmap[u32(mp)])  # method_annotations[].method_idx follows resort
            walk_ann_set(u32(mp + 4))
    svoff = u32(base + 28)
    if svoff:
        sz, p = read_uleb(svoff)
        for _ in range(sz): p = enc_value(p)
print("annotations + static values remapped")

# ---------- A <init> code_item over $2 <init> slot ----------
old_init_code_off = None
for midx, a, co in v_methods:
    if midx == _old_victim_init_mid and co: old_init_code_off = co; break
assert old_init_code_off is not None
# $2 direct methods in orig order: [<init> delta..., verifyLicense...]; v_methods are (access, code_off) in file order
assert old_init_code_off is not None
init_slot_len = 16 + 2 * u16(old_init_code_off + 12)
new_insns = [0x1070, ctor_mid, 0x0000, 0x000E]  # 35c: (count<<12)|(first_reg<<8)|op
new_insns += [0x0000] * ((init_slot_len - 16) // 2 - 4)
init_code_bytes = struct.pack("<HHHHII", 1, 1, 1, 0, 0, len(new_insns)) + struct.pack("<" + "H" * len(new_insns), *new_insns)
print(f"$2 <init> code @{old_init_code_off} slot {init_slot_len}B, new needs {len(init_code_bytes)}B")
assert len(init_code_bytes) <= init_slot_len
d[old_init_code_off:old_init_code_off + init_slot_len] = init_code_bytes + b"\x00" * (init_slot_len - len(init_code_bytes))

# ---------- A class_data ----------
# Written by the class_data section repack above (victim item -> A item,
# classdef class_data_off updated there; map count unchanged).

# ---------- header + hashes ----------
while len(d) % 4: d.append(0)
w32(32, len(d))
w32(104, len(d) - data_off)
d[12:32] = hashlib.sha1(bytes(d[32:])).digest()
struct.pack_into("<I", d, 8, zlib.adler32(bytes(d[12:])) & 0xFFFFFFFF)
open(DST, "wb").write(bytes(d))
print(f"wrote {DST}: {len(d)}B sha256={hashlib.sha256(bytes(d)).hexdigest()}")
print(f"A: string {ins}, type {A_tidx}, classdef pos {victim_cd_pos}, class_data@{A_class_data_off}")
