#!/usr/bin/env python3
"""Build classes.dex: pristine shell dex + full donor s.h.e.l.l.A transplant.

Reads the pristine shell dex (PR #39 input) and the donor dex (Tiagomc
YouCine), and emits a fully rebuilt dex in which the victim class
Lcom/pairip/licensecheck/LicenseClient$2; is replaced by donor class
Ls/h/e/l/l/A; (superclass android.app.AppComponentFactory, 6 fields,
10 methods incl. native al) with all indices remapped and every
section relocated. debug_info is dropped (all debug_info_off = 0).
Two donor <init> string constants are localized:
  com.world.youcinemobile      -> com.vector.lokbox
  com.mobile.brasiltv.app.App  -> com.vistavideo.app.VistaVideoApplication
Usage: build_stub_A_v4.py <pristine.dex> <donor.dex> <out.dex>
"""
import struct, sys, hashlib, zlib, bisect

P_PATH = sys.argv[1] if len(sys.argv) > 3 else "/tmp/classes.pr39.dex"
D_PATH = sys.argv[2] if len(sys.argv) > 3 else "/tmp/youcineapk/classes.dex"
OUT_PATH = sys.argv[3] if len(sys.argv) > 3 else "/tmp/classesA4.dex"

VICTIM_DESC = "Lcom/pairip/licensecheck/LicenseClient$2;"
A_DESC = "Ls/h/e/l/l/A;"
STR_SUBST = {
    "com.world.youcinemobile": "com.vector.lokbox",
    "com.mobile.brasiltv.app.App": "com.vistavideo.app.VistaVideoApplication",
}
NO_INDEX = 0xFFFFFFFF

# ---------------- low-level helpers ----------------
def r_uleb(d, off):
    r = 0; s = 0; p = off
    while True:
        b = d[p]; p += 1; r |= (b & 0x7F) << s; s += 7
        if b < 0x80: break
    return r, p

def r_sleb(d, off):
    r = 0; s = 0; p = off
    while True:
        b = d[p]; p += 1; r |= (b & 0x7F) << s; s += 7
        if b < 0x80: break
    if b & 0x40: r -= (1 << s)
    return r, p

def enc_uleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if v: out.append(b | 0x80)
        else: out.append(b); break
    return bytes(out)

def enc_sleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if (v == 0 and not (b & 0x40)) or (v == -1 and (b & 0x40)):
            out.append(b); break
        out.append(b | 0x80)
    return bytes(out)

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

TYPE_OPS = {0x1c, 0x1f, 0x20, 0x22, 0x23, 0x24, 0x25}
METHOD_OPS = set(range(0x6e, 0x73)) | set(range(0x74, 0x79))
FIELD_OPS = set(range(0x52, 0x6e))

def walk_units(units):
    """Yield (unit_index, opcode) for each real instruction."""
    i = 0; n = len(units)
    while i < n:
        u0 = units[i]; op = u0 & 0xFF
        if u0 == 0x0100:
            w = 4 + 2 * units[i + 1]
        elif u0 == 0x0200:
            w = 2 + 4 * units[i + 1]
        elif u0 == 0x0300:
            # fill-array-data payload: ident(u16)+elem_width(u16)+size(u32)+data
            cnt = units[i + 2] | (units[i + 3] << 16)
            w = 4 + (units[i + 1] * cnt + 1) // 2
        else:
            w = WIDTH[op]
        yield i, op
        i += w
    assert i == n, f"walk {i} != {n}"

# ---------------- encoded_value parsing ----------------
# tree forms:
#  ('hdr', byte)                    BOOLEAN / NULL (header only)
#  ('num', hdr_byte, payload)       numeric kinds, verbatim
#  ('idx', vtype, idx, width)       STRING/TYPE/FIELD/METHOD/ENUM index
#  ('array', [tree...])
#  ('annot', type_idx, [(name_idx, tree)...])
def parse_value(d, off):
    hdr = d[off]; vtype = hdr & 0x1F; varg = hdr >> 5; off += 1
    if vtype in (0x1E, 0x1F):
        return ('hdr', hdr), off
    if vtype == 0x1C:
        sz, off = r_uleb(d, off)
        elems = []
        for _ in range(sz):
            t, off = parse_value(d, off); elems.append(t)
        return ('array', elems), off
    if vtype == 0x1D:
        tidx, off = r_uleb(d, off)
        sz, off = r_uleb(d, off)
        elems = []
        for _ in range(sz):
            nidx, off = r_uleb(d, off)
            t, off = parse_value(d, off); elems.append((nidx, t))
        return ('annot', tidx, elems), off
    width = varg + 1
    payload = d[off:off + width]
    if vtype in (0x17, 0x18, 0x19, 0x1A, 0x1B):
        return ('idx', vtype, int.from_bytes(payload, "little"), width), off + width
    assert vtype not in (0x01, 0x05, 0x12, 0x13, 0x14, 0x15, 0x16), f"unsupported value_type {vtype:#x} @{off-1}"
    return ('num', hdr, payload), off + width

# ---------------- generic dex parser ----------------
class Dex:
    def __init__(self, path):
        self.d = d = open(path, "rb").read()
        u = lambda o: struct.unpack_from("<I", d, o)[0]
        self.u = u
        self.string_ids_size, self.string_ids_off = u(56), u(60)
        self.type_ids_size, self.type_ids_off = u(64), u(68)
        self.proto_ids_size, self.proto_ids_off = u(72), u(76)
        self.field_ids_size, self.field_ids_off = u(80), u(84)
        self.method_ids_size, self.method_ids_off = u(88), u(92)
        self.class_defs_size, self.class_defs_off = u(96), u(100)
        # strings
        self.strings = []       # decoded content (surrogateescape)
        self.strings_raw = []   # raw string_data item bytes
        for i in range(self.string_ids_size):
            off = u(self.string_ids_off + i * 4)
            ln, p = r_uleb(d, off)
            end = d.index(b"\x00", p)
            self.strings_raw.append(d[off:end + 1])
            self.strings.append(d[p:end].decode("utf-8", "surrogateescape"))
        self.types = [u(self.type_ids_off + i * 4) for i in range(self.type_ids_size)]
        self.protos = []
        for i in range(self.proto_ids_size):
            b = self.proto_ids_off + i * 12
            shorty, ret, poff = u(b), u(b + 4), u(b + 8)
            params = None
            if poff:
                params = [struct.unpack_from("<H", d, poff + 4 + k * 2)[0] for k in range(u(poff))]
            self.protos.append((shorty, ret, params))
        self.fields = []
        for i in range(self.field_ids_size):
            b = self.field_ids_off + i * 8
            self.fields.append((struct.unpack_from("<HHI", d, b)[0],
                                struct.unpack_from("<HHI", d, b)[1],
                                struct.unpack_from("<HHI", d, b)[2]))
        self.methods = []
        for i in range(self.method_ids_size):
            b = self.method_ids_off + i * 8
            cls, proto, name = struct.unpack_from("<HHI", d, b)
            self.methods.append((cls, proto, name))
        self.classdefs = []
        for i in range(self.class_defs_size):
            b = self.class_defs_off + i * 32
            self.classdefs.append({
                "type": u(b), "access": u(b + 4), "super": u(b + 8),
                "interfaces_off": u(b + 12), "source_file": u(b + 16),
                "annotations_off": u(b + 20), "class_data_off": u(b + 24),
                "static_values_off": u(b + 28)})
        self._tl_cache = {}; self._code_cache = {}; self._cd_cache = {}
        self._annitem_cache = {}; self._annset_cache = {}; self._anndir_cache = {}
        self._encarr_cache = {}

    def desc(self, tidx):
        return self.strings[self.types[tidx]]

    def proto_sig(self, pidx):
        shorty, ret, params = self.protos[pidx]
        return (self.desc(ret), tuple(self.desc(p) for p in params) if params else ())

    def field_sig(self, fidx):
        cls, typ, name = self.fields[fidx]
        return (self.desc(cls), self.strings[name], self.desc(typ))

    def method_sig(self, midx):
        cls, proto, name = self.methods[midx]
        return (self.desc(cls), self.strings[name], self.proto_sig(proto))

    def type_list(self, off):
        if off not in self._tl_cache:
            d = self.d
            sz = self.u(off)
            self._tl_cache[off] = [struct.unpack_from("<H", d, off + 4 + k * 2)[0] for k in range(sz)]
        return self._tl_cache[off]

    def code_item(self, off):
        if off in self._code_cache: return self._code_cache[off]
        d = self.d
        regs, ins, outs, tries = struct.unpack_from("<HHHH", d, off)
        debug_off, insns_size = struct.unpack_from("<II", d, off + 8)
        units = list(struct.unpack_from(f"<{insns_size}H", d, off + 16))
        p = off + 16 + 2 * insns_size
        if insns_size % 2 == 1 and tries > 0: p += 2
        try_list = []
        for _ in range(tries):
            sa, cnt, hoff = struct.unpack_from("<IHH", d, p); p += 8
            try_list.append((sa, cnt, hoff))
        handlers = []
        if tries > 0:
            hsz, p = r_uleb(d, p)
            for _ in range(hsz):
                sz, p = r_sleb(d, p)
                pairs = []
                for _ in range(abs(sz)):
                    tv, p = r_uleb(d, p); addr, p = r_uleb(d, p)
                    pairs.append((tv, addr))
                ca = None
                if sz <= 0:
                    ca, p = r_uleb(d, p)
                handlers.append((sz, pairs, ca))
        item = {"regs": regs, "ins": ins, "outs": outs, "tries": try_list,
                "units": units, "handlers": handlers}
        self._code_cache[off] = item
        return item

    def class_data(self, off):
        if off in self._cd_cache: return self._cd_cache[off]
        d = self.d; p = off
        def rd():
            nonlocal p
            v, p2 = r_uleb(d, p); p = p2; return v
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
                idx += rd(); acc = rd(); co = rd(); lst.append((idx, acc, co))
            meths.append(lst)
        out = ((sf, inf, dm, vm), fields, meths)
        self._cd_cache[off] = out
        return out

    def ann_item(self, off):
        if off in self._annitem_cache: return self._annitem_cache[off]
        vis = self.d[off]
        tidx, p = r_uleb(self.d, off + 1)
        sz, p = r_uleb(self.d, p)
        elems = []
        for _ in range(sz):
            nidx, p = r_uleb(self.d, p)
            tree, p = parse_value(self.d, p)
            elems.append((nidx, tree))
        out = (vis, ('annot', tidx, elems))
        self._annitem_cache[off] = out
        return out

    def ann_set(self, off):
        if off in self._annset_cache: return self._annset_cache[off]
        sz = self.u(off)
        out = [self.u(off + 4 + k * 4) for k in range(sz)]
        self._annset_cache[off] = out
        return out

    def ann_dir(self, off):
        if off in self._anndir_cache: return self._anndir_cache[off]
        d = self.d
        coff, fsz, msz, psz = struct.unpack_from("<IIII", d, off)
        p = off + 16
        fa = []
        for _ in range(fsz):
            fa.append((self.u(p), self.u(p + 4))); p += 8
        ma = []
        for _ in range(msz):
            ma.append((self.u(p), self.u(p + 4))); p += 8
        pa = []
        for _ in range(psz):
            pa.append((self.u(p), self.u(p + 4))); p += 8
        out = (coff, fa, ma, pa)
        self._anndir_cache[off] = out
        return out

    def enc_array(self, off):
        # encoded_array_item = uleb128 size + values (no 0x1C header byte)
        if off in self._encarr_cache: return self._encarr_cache[off]
        sz, p = r_uleb(self.d, off)
        elems = []
        for _ in range(sz):
            t, p = parse_value(self.d, p); elems.append(t)
        tree = ('array', elems)
        self._encarr_cache[off] = tree
        return tree

def subst_desc(desc):
    return A_DESC if desc == VICTIM_DESC else desc

def shorty_of(sig):
    ret, params = sig
    def ch(t):
        return t if t in ("V", "Z", "B", "C", "S", "I", "J", "F", "D") else "L"
    return ch(ret) + "".join(ch(p) for p in params)

P = Dex(P_PATH)
D = Dex(D_PATH)

victim_str_idx = P.strings.index(VICTIM_DESC)
victim_type_idx = P.types.index(victim_str_idx)
victim_cd_pos = next(i for i, c in enumerate(P.classdefs) if c["type"] == victim_type_idx)
A_donor_pos = next(i for i, c in enumerate(D.classdefs) if D.desc(c["type"]) == A_DESC)
A_cd = D.classdefs[A_donor_pos]

# victim members (by pristine indices)
_, _, victim_meths = P.class_data(P.classdefs[victim_cd_pos]["class_data_off"])
victim_mids = set()
for lst in victim_meths:
    for midx, acc, co in lst: victim_mids.add(midx)
victim_init_mid = min(victim_mids)
assert len(victim_mids) == 2
# victim field: the only field whose class is victim type
victim_fidx = next(i for i, (c, t, n) in enumerate(P.fields) if c == victim_type_idx)
assert sum(1 for c, t, n in P.fields if c == victim_type_idx) == 1
assert sum(1 for c, pr, n in P.methods if c == victim_type_idx) == len(victim_mids) == 2
for i, cd in enumerate(P.classdefs):
    if i != victim_cd_pos:
        assert cd["super"] != victim_type_idx, f"classdef {i} extends victim"
print(f"victim: str {victim_str_idx} type {victim_type_idx} cdpos {victim_cd_pos} mids {sorted(victim_mids)} field {victim_fidx}")
print(f"donor A classdef pos {A_donor_pos}")

# ---- collect donor-A referenced contents (strings/descs/sigs) ----
donor_strings = set()   # contents (post-substitution) needed as strings
donor_descs = set()     # type descriptors needed
donor_field_sigs = set()
donor_method_sigs = set()

def note_desc(desc):
    donor_descs.add(desc); donor_strings.add(desc)

def note_field_sig(sig):
    donor_field_sigs.add(sig)
    note_desc(sig[0]); note_desc(sig[2]); donor_strings.add(sig[1])

def note_method_sig(sig):
    donor_method_sigs.add(sig)
    note_desc(sig[0]); donor_strings.add(sig[1])
    note_desc(sig[2][0])
    for p in sig[2][1]: note_desc(p)

def note_value_refs(tree):
    k = tree[0]
    if k == 'array':
        for t in tree[1]: note_value_refs(t)
    elif k == 'annot':
        note_desc(D.desc(tree[1]))
        for nidx, t in tree[2]:
            donor_strings.add(D.strings[nidx]); note_value_refs(t)
    elif k == 'idx':
        vt, idx = tree[1], tree[2]
        if vt == 0x17: donor_strings.add(STR_SUBST.get(D.strings[idx], D.strings[idx]))
        elif vt == 0x18: note_desc(D.desc(idx))
        elif vt in (0x19, 0x1B): note_field_sig(D.field_sig(idx))
        elif vt == 0x1A: note_method_sig(D.method_sig(idx))

# donor A signatures
note_desc(D.desc(A_cd["super"]))
if A_cd["source_file"] != NO_INDEX: donor_strings.add(D.strings[A_cd["source_file"]])
_, A_fields, A_meths = D.class_data(A_cd["class_data_off"])
for lst in A_fields:
    for fidx, acc in lst: note_field_sig(D.field_sig(fidx))
for lst in A_meths:
    for midx, acc, co in lst: note_method_sig(D.method_sig(midx))
# donor A code operands
A_code_offs = []
for lst in A_meths:
    for midx, acc, co in lst:
        if co: A_code_offs.append(co)
for co in A_code_offs:
    item = D.code_item(co)
    units = item["units"]
    for i, op in walk_units(units):
        if op == 0x1a:
            c = D.strings[units[i + 1]]; donor_strings.add(STR_SUBST.get(c, c))
        elif op == 0x1b:
            c = D.strings[units[i + 1] | (units[i + 2] << 16)]; donor_strings.add(STR_SUBST.get(c, c))
        elif op in TYPE_OPS:
            note_desc(D.desc(units[i + 1]))
    # operands with 16-bit index in unit i+1 need per-op handling below
    for i, op in walk_units(units):
        if op in FIELD_OPS:
            note_field_sig(D.field_sig(units[i + 1]))
        elif op in METHOD_OPS:
            note_method_sig(D.method_sig(units[i + 1]))
    for sz, pairs, ca in item["handlers"]:
        for tv, addr in pairs: note_desc(D.desc(tv))
# donor A annotations
if A_cd["annotations_off"]:
    coff, fa, ma, pa = D.ann_dir(A_cd["annotations_off"])
    set_offs = [coff] + [s for _, s in fa + ma + pa]
    for so in set_offs:
        if not so: continue
        for ioff in D.ann_set(so):
            if ioff:
                vis, tree = D.ann_item(ioff)
                note_value_refs(tree)
if A_cd["static_values_off"]:
    note_value_refs(D.enc_array(A_cd["static_values_off"]))

# ---- final content-level signature sets ----
def p_field_sig(i):
    c, t, n = P.fields[i]
    return (subst_desc(P.desc(c)), P.strings[n], subst_desc(P.desc(t)))

def p_method_sig(i):
    c, pr, n = P.methods[i]
    ret, params = P.proto_sig(pr)
    return (subst_desc(P.desc(c)), P.strings[n],
            (subst_desc(ret), tuple(subst_desc(x) for x in params)))

def d_field_sig(i):
    return D.field_sig(i)

def d_method_sig(i):
    return D.method_sig(i)

final_field_sigs = set()
for i in range(P.field_ids_size):
    if i == victim_fidx: continue
    final_field_sigs.add(p_field_sig(i))
final_field_sigs |= donor_field_sigs

final_method_sigs = set()
for i in range(P.method_ids_size):
    if i in victim_mids: continue
    final_method_sigs.add(p_method_sig(i))
final_method_sigs |= donor_method_sigs

final_proto_sigs = {sig[2] for sig in final_method_sigs}
shorties = {shorty_of(s) for s in final_proto_sigs}

# ---- new string table (pristine order preserved, extras insorted) ----
base_strings = [s for s in P.strings if s != VICTIM_DESC]
extras = set()
extras |= {A_DESC} | donor_strings | donor_descs | shorties
extras |= {s[1] for s in final_field_sigs} | {s[1] for s in final_method_sigs}
for sig in final_field_sigs:
    extras |= {sig[0], sig[2]}
for sig in final_method_sigs:
    extras |= {sig[0], sig[2][0]} | set(sig[2][1])
extras -= set(base_strings)
new_strings = list(base_strings)
for c in sorted(extras):
    bisect.insort(new_strings, c)
sidx_by_content = {c: i for i, c in enumerate(new_strings)}
assert len(sidx_by_content) == len(new_strings)
# raw bytes per content (pristine first, then donor)
raw_by_content = {}
for c, raw in zip(P.strings, P.strings_raw):
    raw_by_content.setdefault(c, raw)
for c, raw in zip(D.strings, D.strings_raw):
    raw_by_content.setdefault(c, raw)
for c in [STR_SUBST[k] for k in STR_SUBST]:
    assert c in raw_by_content, c

def smapP(i):
    if i == victim_str_idx: return sidx_by_content[A_DESC]
    return sidx_by_content[P.strings[i]]

def smapD(i):
    c = STR_SUBST.get(D.strings[i], D.strings[i])
    return sidx_by_content[c]

# ---- new type table ----
type_descs = {subst_desc(P.desc(i)) for i in range(P.type_ids_size)}
type_descs |= donor_descs | {A_DESC}
for sig in final_field_sigs: type_descs |= {sig[0], sig[2]}
for sig in final_method_sigs:
    type_descs |= {sig[0], sig[2][0]} | set(sig[2][1])
new_types = sorted(type_descs, key=lambda dc: sidx_by_content[dc])
tidx_by_desc = {dc: i for i, dc in enumerate(new_types)}

def tmapP(i): return tidx_by_desc[subst_desc(P.desc(i))]
def tmapD(i): return tidx_by_desc[D.desc(i)]

# ---- new proto table ----
def proto_key(sig):
    ret, params = sig
    return (tidx_by_desc[ret], tuple(tidx_by_desc[p] for p in params))

new_protos = sorted(final_proto_sigs, key=proto_key)
pidx_by_sig = {s: i for i, s in enumerate(new_protos)}

def pmapP(i): return pidx_by_sig[p_method_sig(i)[2]]
def pmapD(i): return pidx_by_sig[D.proto_sig(i)]

# ---- new field table ----
new_fields = sorted(final_field_sigs,
                    key=lambda s: (tidx_by_desc[s[0]], sidx_by_content[s[1]], tidx_by_desc[s[2]]))
fidx_by_sig = {s: i for i, s in enumerate(new_fields)}

def fmapP(i):
    if i == victim_fidx: return None
    return fidx_by_sig[p_field_sig(i)]

def fmapD(i): return fidx_by_sig[D.field_sig(i)]

# ---- new method table ----
new_methods = sorted(final_method_sigs,
                     key=lambda s: (tidx_by_desc[s[0]], sidx_by_content[s[1]], pidx_by_sig[s[2]]))
midx_by_sig = {s: i for i, s in enumerate(new_methods)}
A_init_new = midx_by_sig[(A_DESC, "<init>", ("V", ()))]

def mmapP(i):
    if i == victim_init_mid: return A_init_new
    if i in victim_mids: return None
    return midx_by_sig[p_method_sig(i)]

def mmapD(i): return midx_by_sig[D.method_sig(i)]

MAPS = {
    "P": {"s": smapP, "t": tmapP, "f": fmapP, "m": mmapP},
    "D": {"s": smapD, "t": tmapD, "f": fmapD, "m": mmapD},
}
print(f"strings {len(new_strings)} types {len(new_types)} protos {len(new_protos)} "
      f"fields {len(new_fields)} methods {len(new_methods)}")
print(f"A: string {sidx_by_content[A_DESC]} type {tidx_by_desc[A_DESC]} init mid {A_init_new}")

# ---- closure of items to emit ----
def class_data_offs(dex, cd):
    return cd["class_data_off"]

# final classdef descriptors: list of (tag, dex_index)
final_cds = []
for i, cd in enumerate(P.classdefs):
    if i == victim_cd_pos:
        final_cds.append(("D", A_donor_pos))
    else:
        final_cds.append(("P", i))
DEXX = {"P": P, "D": D}

code_keys = []          # (tag, old_off) emission order: P by off, then D by off
seen_code = set()
def add_code(tag, off):
    if off and (tag, off) not in seen_code:
        seen_code.add((tag, off)); code_keys.append((tag, off))

tl_keys = []; seen_tl = set()
def add_tl(tag, off):
    if off and (tag, off) not in seen_tl:
        seen_tl.add((tag, off)); tl_keys.append((tag, off))

dir_keys = []; seen_dir = set()
set_keys = []; seen_set = set()
item_keys = []; seen_item = set()
encarr_keys = []; seen_enc = set()
cd_keys = []; seen_cd = set()

def add_set(tag, off):
    if off and (tag, off) not in seen_set:
        seen_set.add((tag, off)); set_keys.append((tag, off))
        for ioff in DEXX[tag].ann_set(off):
            if ioff and (tag, ioff) not in seen_item:
                seen_item.add((tag, ioff)); item_keys.append((tag, ioff))

for tag, ci in final_cds:
    dex = DEXX[tag]; cd = dex.classdefs[ci]
    if cd["interfaces_off"]: add_tl(tag, cd["interfaces_off"])
    if cd["class_data_off"] and (tag, cd["class_data_off"]) not in seen_cd:
        seen_cd.add((tag, cd["class_data_off"])); cd_keys.append((tag, cd["class_data_off"]))
        _, _, meths = dex.class_data(cd["class_data_off"])
        for lst in meths:
            for midx, acc, co in lst: add_code(tag, co)
    if cd["annotations_off"] and (tag, cd["annotations_off"]) not in seen_dir:
        seen_dir.add((tag, cd["annotations_off"])); dir_keys.append((tag, cd["annotations_off"]))
        coff, fa, ma, pa = dex.ann_dir(cd["annotations_off"])
        for so in [coff] + [s for _, s in fa + ma + pa]: add_set(tag, so)
    if cd["static_values_off"] and (tag, cd["static_values_off"]) not in seen_enc:
        seen_enc.add((tag, cd["static_values_off"])); encarr_keys.append((tag, cd["static_values_off"]))

# type_lists for final protos: from the dex that contributed the proto sig
# (prefer pristine). Record sig -> (tag, off) for header emission.
def proto_params_off(dex, pidx):
    return dex.u(dex.proto_ids_off + pidx * 12 + 8)

def p_proto_sig(i):
    shorty, ret, params = P.protos[i]
    return (subst_desc(P.desc(ret)),
            tuple(subst_desc(P.desc(p)) for p in params) if params else ())

proto_tl_key = {}
for sig in final_proto_sigs:
    done = False
    for i in range(P.proto_ids_size):
        if p_proto_sig(i) == sig:
            po = proto_params_off(P, i)
            if po:
                add_tl("P", po); proto_tl_key[sig] = ("P", po)
            done = True; break
    if not done:
        for i in range(D.proto_ids_size):
            if D.proto_sig(i) == sig:
                po = proto_params_off(D, i)
                if po:
                    add_tl("D", po); proto_tl_key[sig] = ("D", po)
                done = True; break
    assert done, sig

# order groups: pristine by old offset, then donor by old offset
def order_group(keys):
    return sorted([k for k in keys if k[0] == "P"], key=lambda k: k[1]) + \
           sorted([k for k in keys if k[0] == "D"], key=lambda k: k[1])

code_keys = order_group(code_keys)
tl_keys = order_group(tl_keys)
dir_keys = order_group(dir_keys)
set_keys = order_group(set_keys)
item_keys = order_group(item_keys)
encarr_keys = order_group(encarr_keys)
cd_keys = order_group(cd_keys)
print(f"items: code {len(code_keys)} type_lists {len(tl_keys)} dirs {len(dir_keys)} "
      f"sets {len(set_keys)} ann_items {len(item_keys)} enc_arrays {len(encarr_keys)} class_data {len(cd_keys)}")

# ---- encoders ----
def encode_value(tree, maps):
    k = tree[0]
    if k == 'hdr':
        return bytes([tree[1]])
    if k == 'num':
        return bytes([tree[1]]) + tree[2]
    if k == 'array':
        return bytes([0x1C]) + enc_uleb(len(tree[1])) + b"".join(encode_value(t, maps) for t in tree[1])
    if k == 'annot':
        return bytes([0x1D]) + encode_annotation_body(tree, maps)
    if k == 'idx':
        _, vt, idx, width = tree
        mp = {0x17: maps["s"], 0x18: maps["t"], 0x19: maps["f"], 0x1A: maps["m"], 0x1B: maps["f"]}[vt]
        nv = mp(idx)
        assert nv is not None, (vt, idx)
        w = width
        while nv >= (1 << (8 * w)): w += 1
        return bytes([((w - 1) << 5) | vt]) + nv.to_bytes(w, "little")
    raise AssertionError(k)

def encode_code(tag, old_off, patch_callsite=False):
    dex = DEXX[tag]; maps = MAPS[tag]
    item = dex.code_item(old_off)
    units = list(item["units"])
    for i, op in walk_units(units):
        if op == 0x1a:
            units[i + 1] = maps["s"](units[i + 1])
        elif op == 0x1b:
            v = maps["s"](units[i + 1] | (units[i + 2] << 16))
            units[i + 1] = v & 0xFFFF; units[i + 2] = (v >> 16) & 0xFFFF
        elif op in TYPE_OPS:
            units[i + 1] = maps["t"](units[i + 1])
        elif op in FIELD_OPS:
            nv = maps["f"](units[i + 1])
            assert nv is not None, (tag, old_off, i)
            units[i + 1] = nv
        elif op in METHOD_OPS:
            oldm = units[i + 1]
            nv = maps["m"](oldm)
            assert nv is not None, (tag, old_off, i, oldm)
            units[i + 1] = nv
            if patch_callsite and tag == "P" and oldm == victim_init_mid:
                units[i] = (units[i] & 0x0FFF) | (1 << 12)  # invoke count 2 -> 1 (drop LicenseClient arg)
    out = bytearray()
    out += struct.pack("<HHHHII", item["regs"], item["ins"], item["outs"],
                       len(item["tries"]), 0, len(units))
    out += struct.pack(f"<{len(units)}H", *units)
    if len(item["tries"]) > 0 and len(units) % 2 == 1:
        out += b"\x00\x00"
    # handler list first (to know entry offsets), then tries
    hl = bytearray()
    hl += enc_uleb(len(item["handlers"]))
    entry_offs = []
    for sz, pairs, ca in item["handlers"]:
        entry_offs.append(len(hl))
        hl += enc_sleb(sz)
        for tv, addr in pairs:
            hl += enc_uleb(maps["t"](tv)); hl += enc_uleb(addr)
        if sz <= 0:
            hl += enc_uleb(ca)
    # map each old handler_off -> new entry offset (old entries laid out identically except uleb widths)
    def new_hoff(old_hoff, item=item):
        # walk old entries accumulating old offsets
        pos = len(enc_uleb(len(item["handlers"])))
        for (sz, pairs, ca), noff in zip(item["handlers"], entry_offs):
            if pos == old_hoff: return noff
            pos += len(enc_sleb(sz))
            for tv, addr in pairs:
                pos += len(enc_uleb(tv)) + len(enc_uleb(addr))
            if sz <= 0: pos += len(enc_uleb(ca))
        raise AssertionError(f"handler_off {old_hoff} not an entry boundary")
    for sa, cnt, hoff in item["tries"]:
        out += struct.pack("<IHH", sa, cnt, new_hoff(hoff))
    if item["tries"]:
        out += hl
    blob = bytes(out)
    if len(blob) % 4: blob += b"\x00" * (4 - len(blob) % 4)  # code_items are 4-byte aligned (padded)
    return blob

def encode_type_list(tag, old_off):
    maps = MAPS[tag]
    lst = DEXX[tag].type_list(old_off)
    blob = struct.pack("<I", len(lst)) + b"".join(struct.pack("<H", maps["t"](t)) for t in lst)
    if len(blob) % 4: blob += b"\x00" * (4 - len(blob) % 4)
    return blob

def encode_annotation_body(tree, maps):
    out = bytearray()
    out += enc_uleb(maps["t"](tree[1]))
    out += enc_uleb(len(tree[2]))
    for nidx, t in tree[2]:
        out += enc_uleb(maps["s"](nidx)); out += encode_value(t, maps)
    return bytes(out)

def encode_ann_item(tag, old_off):
    dex = DEXX[tag]; maps = MAPS[tag]
    vis, tree = dex.ann_item(old_off)
    return bytes([vis]) + encode_annotation_body(tree, maps)

def encode_ann_set(tag, old_off, item_off_new):
    dex = DEXX[tag]
    entries = []
    for ioff in dex.ann_set(old_off):
        assert ioff, "zero annotation_set entry"
        _, tree = dex.ann_item(ioff)
        entries.append((MAPS[tag]["t"](tree[1]), item_off_new[(tag, ioff)]))
    entries.sort(key=lambda e: e[0])
    return struct.pack("<I", len(entries)) + b"".join(struct.pack("<I", o) for _, o in entries)

def encode_ann_dir(tag, old_off, set_off_new):
    dex = DEXX[tag]; maps = MAPS[tag]
    coff, fa, ma, pa = dex.ann_dir(old_off)
    out = bytearray()
    out += struct.pack("<IIII", set_off_new.get((tag, coff), 0) if coff else 0, len(fa), len(ma), len(pa))
    for fidx, soff in fa:
        nv = maps["f"](fidx); assert nv is not None
        out += struct.pack("<II", nv, set_off_new[(tag, soff)] if soff else 0)
    for midx, soff in ma:
        nv = maps["m"](midx); assert nv is not None
        out += struct.pack("<II", nv, set_off_new[(tag, soff)] if soff else 0)
    for midx, soff in pa:
        nv = maps["m"](midx); assert nv is not None
        out += struct.pack("<II", nv, set_off_new[(tag, soff)] if soff else 0)
    return bytes(out)

def encode_class_data(tag, old_off, code_off_new):
    dex = DEXX[tag]; maps = MAPS[tag]
    (sf, inf, dm, vm), fields, meths = dex.class_data(old_off)
    out = bytearray(enc_uleb(sf) + enc_uleb(inf) + enc_uleb(dm) + enc_uleb(vm))
    for lst in fields:
        prev = 0
        for idx, acc in lst:
            ni = maps["f"](idx)
            assert ni is not None and (prev == 0 or ni > prev)
            out += enc_uleb(ni - prev) + enc_uleb(acc); prev = ni
    for lst in meths:
        prev = 0
        for idx, acc, co in lst:
            ni = maps["m"](idx)
            assert ni is not None and (prev == 0 or ni > prev)
            out += enc_uleb(ni - prev) + enc_uleb(acc)
            out += enc_uleb(code_off_new[(tag, co)] if co else 0); prev = ni
    return bytes(out)

# ---- layout ----
HEADER_SIZE = 0x70
off = HEADER_SIZE
string_ids_off = off; off += 4 * len(new_strings)
type_ids_off = off; off += 4 * len(new_types)
proto_ids_off = off; off += 12 * len(new_protos)
field_ids_off = off; off += 8 * len(new_fields)
method_ids_off = off; off += 8 * len(new_methods)
class_defs_off = off; off += 32 * len(final_cds)
data_off = off

sections = []  # (type_code, count, start, bytes)
def align4():
    global off
    off += (-off) % 4
def emit_section(type_code, blobs):
    global off
    start = off
    blob = b"".join(blobs)
    sections.append((type_code, len(blobs), start, blob))
    off += len(blob)
    return start

# pre-encode code items (offsets assigned in emission order)
align4()
data_off = off
code_blobs = {}
code_off_new = {}
cur = off
for tag, o in code_keys:
    b = encode_code(tag, o, patch_callsite=True)
    code_blobs[(tag, o)] = b; code_off_new[(tag, o)] = cur; cur += len(b)
emit_section(0x2001, [code_blobs[k] for k in code_keys])  # CODE_ITEM

tl_blobs = {k: encode_type_list(k[0], k[1]) for k in tl_keys}
align4()
tl_off_new = {}
cur = off
for k in tl_keys:
    tl_off_new[k] = cur; cur += len(tl_blobs[k])
emit_section(0x1001, [tl_blobs[k] for k in tl_keys])  # TYPE_LIST

str_blobs = [raw_by_content[c] for c in new_strings]
str_off_new = {}
cur = off
for c, b in zip(new_strings, str_blobs):
    str_off_new[sidx_by_content[c]] = cur; cur += len(b)
emit_section(0x2002, str_blobs)  # STRING_DATA

item_blobs = {k: encode_ann_item(k[0], k[1]) for k in item_keys}
item_off_new = {}
cur = off
for k in item_keys:
    item_off_new[k] = cur; cur += len(item_blobs[k])
emit_section(0x2004, [item_blobs[k] for k in item_keys])  # ANNOTATION_ITEM

cd_blobs = {k: encode_class_data(k[0], k[1], code_off_new) for k in cd_keys}
cd_off_new = {}
cur = off
for k in cd_keys:
    cd_off_new[k] = cur; cur += len(cd_blobs[k])
emit_section(0x2000, [cd_blobs[k] for k in cd_keys])  # CLASS_DATA

def encode_enc_array(tree, maps):
    # top-level encoded_array_item: uleb size + elements (no 0x1C byte)
    assert tree[0] == 'array'
    return enc_uleb(len(tree[1])) + b"".join(encode_value(t, maps) for t in tree[1])

encarr_blobs = {k: encode_enc_array(DEXX[k[0]].enc_array(k[1]), MAPS[k[0]]) for k in encarr_keys}
encarr_off_new = {}
cur = off
for k in encarr_keys:
    encarr_off_new[k] = cur; cur += len(encarr_blobs[k])
emit_section(0x2005, [encarr_blobs[k] for k in encarr_keys])  # ENCODED_ARRAY

set_blobs = {k: encode_ann_set(k[0], k[1], item_off_new) for k in set_keys}
align4()
set_off_new = {}
cur = off
for k in set_keys:
    set_off_new[k] = cur; cur += len(set_blobs[k])
emit_section(0x1003, [set_blobs[k] for k in set_keys])  # ANNOTATION_SET

dir_blobs = {k: encode_ann_dir(k[0], k[1], set_off_new) for k in dir_keys}
align4()
dir_off_new = {}
cur = off
for k in dir_keys:
    dir_off_new[k] = cur; cur += len(dir_blobs[k])
emit_section(0x2006, [dir_blobs[k] for k in dir_keys])  # ANNOTATIONS_DIRECTORY

align4()
map_off = off
map_entries = [
    (0x0000, 1, 0),
    (0x0001, len(new_strings), string_ids_off),
    (0x0002, len(new_types), type_ids_off),
    (0x0003, len(new_protos), proto_ids_off),
    (0x0004, len(new_fields), field_ids_off),
    (0x0005, len(new_methods), method_ids_off),
    (0x0006, len(final_cds), class_defs_off),
]
for tc, cnt, start, blob in sections:
    if cnt: map_entries.append((tc, cnt, start))
map_entries.append((0x1000, 1, map_off))
map_entries.sort(key=lambda e: e[2])
map_blob = struct.pack("<I", len(map_entries)) + b"".join(struct.pack("<III", *e) for e in map_entries)
file_size = map_off + len(map_blob)

# ---- assemble ----
out = bytearray(file_size)
def w32(o, v): struct.pack_into("<I", out, o, v)
def w16(o, v): struct.pack_into("<H", out, o, v)

out[0:8] = P.d[0:8]  # magic + version, copied from pristine
w32(32, file_size)
w32(36, HEADER_SIZE)
w32(40, 0x12345678)   # endian tag
w32(44, 0)            # link_size
w32(48, 0)            # link_off
w32(52, map_off)
w32(56, len(new_strings)); w32(60, string_ids_off)
w32(64, len(new_types));   w32(68, type_ids_off)
w32(72, len(new_protos));  w32(76, proto_ids_off)
w32(80, len(new_fields));  w32(84, field_ids_off)
w32(88, len(new_methods)); w32(92, method_ids_off)
w32(96, len(final_cds));   w32(100, class_defs_off)
w32(104, file_size - data_off); w32(108, data_off)

for i, c in enumerate(new_strings):
    w32(string_ids_off + i * 4, str_off_new[i])
for i, dc in enumerate(new_types):
    w32(type_ids_off + i * 4, sidx_by_content[dc])
for i, sig in enumerate(new_protos):
    b = proto_ids_off + i * 12
    w32(b, sidx_by_content[shorty_of(sig)])
    w32(b + 4, tidx_by_desc[sig[0]])
    key = proto_tl_key.get(sig)
    w32(b + 8, tl_off_new[key] if key else 0)
for i, sig in enumerate(new_fields):
    struct.pack_into("<HHI", out, field_ids_off + i * 8,
                     tidx_by_desc[sig[0]], tidx_by_desc[sig[2]], sidx_by_content[sig[1]])
for i, sig in enumerate(new_methods):
    struct.pack_into("<HHI", out, method_ids_off + i * 8,
                     tidx_by_desc[sig[0]], pidx_by_sig[sig[2]], sidx_by_content[sig[1]])
for i, (tag, ci) in enumerate(final_cds):
    dex = DEXX[tag]; maps = MAPS[tag]; cd = dex.classdefs[ci]
    b = class_defs_off + i * 32
    w32(b, maps["t"](cd["type"]))
    w32(b + 4, cd["access"])
    w32(b + 8, maps["t"](cd["super"]) if cd["super"] != NO_INDEX else NO_INDEX)
    w32(b + 12, tl_off_new[(tag, cd["interfaces_off"])] if cd["interfaces_off"] else 0)
    w32(b + 16, maps["s"](cd["source_file"]) if cd["source_file"] != NO_INDEX else NO_INDEX)
    w32(b + 20, dir_off_new[(tag, cd["annotations_off"])] if cd["annotations_off"] else 0)
    w32(b + 24, cd_off_new[(tag, cd["class_data_off"])] if cd["class_data_off"] else 0)
    w32(b + 28, encarr_off_new[(tag, cd["static_values_off"])] if cd["static_values_off"] else 0)

for tc, cnt, start_off, blob in sections:
    if cnt:
        out[start_off:start_off + len(blob)] = blob
out[map_off:map_off + len(map_blob)] = map_blob

out[12:32] = hashlib.sha1(bytes(out[32:])).digest()
struct.pack_into("<I", out, 8, zlib.adler32(bytes(out[12:])) & 0xFFFFFFFF)

open(OUT_PATH, "wb").write(bytes(out))
print(f"wrote {OUT_PATH}: {len(out)}B sha256={hashlib.sha256(bytes(out)).hexdigest()}")
