"""Add stub shell class s.h.e.l.l.A to classes.dex by repurposing a dead class.

Why: donor iJiami libexec.so (JNI_OnLoad) is built for shells that
also contain class `s.h.e.l.l.A` with `public static native al(...)`
(present in Tiagomc/mfcapp stub dexes; their packed manifests use
appComponentFactory="s.h.e.l.l.A"). Our stub dex has no A at all, so
FindClass("s/h/e/l/l/A")/RegisterNatives in the donor loader can
fail load -> natives for N never register -> UnsatisfiedLinkError
in S.attachBaseContext. There is no Java/smali tooling in the CI
sandbox, so this performs a surgical same-count dex edit (no index
shifts anywhere):

- Victim: com.pairip.licensecheck.LicenseClient$2 (dead PairIP
  inner class; LicenseClient entry points are patched out, so it
  is never instantiated). Its type descriptor string in the pool
  is shortened in place to "Ls/h/e/l/l/A;".
- Its verifyLicense(I,Bundle)V method_id slot is renamed in place
  to al(Ljava/lang/ClassLoader;Landroid/content/pm/ApplicationInfo;
  Ljava/lang/String;Ljava/lang/String;)Ljava/lang/ClassLoader;
  (name/proto indices patched) and moved to the direct-methods
  list as public static native (access 0x109, code_off 0) in a
  rebuilt class_data appended at EOF.
- Class access flags: FINAL cleared, ABSTRACT set (the repurposed
  class is never instantiated; abstract avoids any missing-
  abstract-implementation issue from the donor superclass chain).
- Header file_size/data_size and dex checksum+SHA-1 signature are
  recomputed; string/type/proto/field/method/class_def counts and
  all existing indices are unchanged.

Known trade-off (simulated with ART-style lower_bound search over
type_ids): renaming at LicenseClient$2's slot makes
"Ls/h/e/l/l/A;" findable, while by-name search for the dead
LicenseClient inner-class family (loaded by index, never by name,
on any live path) may miss. Shell classes N/C/S and the PairIP
Application remain findable.
"""
import hashlib
import struct
import zlib

SRC = "classes.dex"
DST = "/tmp/classesA.dex"
OLD_DESC = "Lcom/pairip/licensecheck/LicenseClient$2;"
NEW_DESC = "Ls/h/e/l/l/A;"
ORPHAN_METHOD = "verifyLicense"
AL_SIG = (
    "Ljava/lang/ClassLoader;",
    [
        "Ljava/lang/ClassLoader;",
        "Landroid/content/pm/ApplicationInfo;",
        "Ljava/lang/String;",
        "Ljava/lang/String;",
    ],
)

data = bytearray(open(SRC, "rb").read())
assert data[:4] == b"dex\n"
vals = struct.unpack_from("<20I", data, 32)
(
    file_size, header_size, endian, link_size, link_off, map_off,
    str_size, str_off, typ_size, typ_off, proto_size, proto_off,
    field_size, field_off, meth_size, meth_off, cdef_size, cdef_off,
    data_size, data_off,
) = vals


def read_uleb(p):
    r = 0
    s = 0
    start = p
    while True:
        b = data[p]
        p += 1
        r |= (b & 0x7F) << s
        s += 7
        if not (b & 0x80):
            break
    return r, p, p - start


def enc_uleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def get_string(off):
    ln, p, n = read_uleb(off)
    end = data.find(b"\x00", p)
    return data[p:end].decode("utf-8", "replace"), p, n


str_offs = struct.unpack_from("<%dI" % str_size, data, str_off)
strings = []
string_content_off = []
for o in str_offs:
    s, content_off, prefix_len = get_string(o)
    strings.append(s)
    string_content_off.append((content_off, prefix_len))
typ_stridx = struct.unpack_from("<%dI" % typ_size, data, typ_off)
descs = [strings[i] for i in typ_stridx]

victim_type = descs.index(OLD_DESC)
victim_string = typ_stridx[victim_type]
print(f"victim type_idx={victim_type} string_idx={victim_string} len={len(OLD_DESC)}")

# --- locate victim class_def ---
victim_def = None
victim_def_off = None
for i in range(cdef_size):
    off = cdef_off + i * 32
    class_idx = struct.unpack_from("<I", data, off)[0]
    if class_idx == victim_type:
        victim_def = struct.unpack_from("<8I", data, off)
        victim_def_off = off
        break
assert victim_def is not None
(
    _ci, orig_access, _super, _ifaces, _src, _ann, orig_cdata, _sv,
) = victim_def
print(f"victim class_def idx={i} access={orig_access:#x} class_data_off={orig_cdata}")

# --- parse victim class_data ---
p = orig_cdata
n_static, p, _ = read_uleb(p)
n_inst, p, _ = read_uleb(p)
n_direct, p, _ = read_uleb(p)
n_virtual, p, _ = read_uleb(p)


def read_encoded(p, count, with_code):
    out = []
    idx = 0
    for _ in range(count):
        diff, p, _ = read_uleb(p)
        idx += diff
        access, p, _ = read_uleb(p)
        code = 0
        if with_code:
            code, p, _ = read_uleb(p)
        out.append([idx, access, code])
    return out, p


static_fields, p = read_encoded(p, n_static, False)
inst_fields, p = read_encoded(p, n_inst, False)
direct_methods, p = read_encoded(p, n_direct, True)
virtual_methods, p = read_encoded(p, n_virtual, True)
print(f"class_data: static={static_fields} inst={inst_fields}")
print(f"  direct={direct_methods} virtual={virtual_methods}")


def method_id(mid):
    class_idx, proto_idx = struct.unpack_from("<HH", data, meth_off + mid * 8)
    name_idx = struct.unpack_from("<I", data, meth_off + mid * 8 + 4)[0]
    return class_idx, proto_idx, strings[name_idx]


for entry in direct_methods + virtual_methods:
    entry.append(method_id(entry[0]))
    print("  method:", entry[0], entry[3], "access=", entry[1])

orphan = [e for e in direct_methods + virtual_methods if e[3][2] == ORPHAN_METHOD]
assert len(orphan) == 1 and orphan[0][3][0] == victim_type
orphan_mid = orphan[0][0]

# --- find "al" string and al proto ---
al_name_idx = strings.index("al")


def proto_sig(pi):
    _shorty, ret, params = struct.unpack_from("<III", data, proto_off + pi * 12)
    ps = []
    if params:
        n = struct.unpack_from("<I", data, params)[0]
        ps = [descs[struct.unpack_from("<H", data, params + 4 + 2 * j)[0]] for j in range(n)]
    return descs[ret], ps


al_proto = [pi for pi in range(proto_size) if proto_sig(pi) == AL_SIG]
assert len(al_proto) == 1
al_proto = al_proto[0]
print(f"orphan method_idx={orphan_mid} 'al' name_idx={al_name_idx} al proto_idx={al_proto}")

# --- 1) rename descriptor string in place ---
content_off, prefix_len = string_content_off[victim_string]
assert prefix_len == 1 and len(OLD_DESC) < 128 and len(NEW_DESC) < 128
nb = NEW_DESC.encode()
data[content_off - 1] = len(nb)
data[content_off:content_off + len(nb)] = nb
data[content_off + len(nb)] = 0
print(f"renamed descriptor string -> {NEW_DESC!r}")

# --- 2) repurpose orphan method_id -> al(...) ---
moff = meth_off + orphan_mid * 8
struct.pack_into("<H", data, moff + 2, al_proto)
struct.pack_into("<I", data, moff + 4, al_name_idx)
print("patched method_id -> al signature")

# --- 3) class access: clear FINAL, set ABSTRACT ---
new_access = (orig_access & ~0x10) | 0x400
struct.pack_into("<I", data, victim_def_off + 4, new_access)
print(f"class access {orig_access:#x} -> {new_access:#x}")

# --- 4) rebuild class_data appended at EOF ---
while len(data) % 4:
    data.append(0)
new_cdata_off = len(data)


def encode_list(entries, with_code):
    out = bytearray()
    prev = 0
    for e in entries:
        out += enc_uleb(e[0] - prev)
        prev = e[0]
        out += enc_uleb(e[1])
        if with_code:
            out += enc_uleb(e[2])
    return bytes(out)


new_direct = sorted(
    [e[:3] for e in direct_methods] + [[orphan_mid, 0x109, 0]], key=lambda e: e[0]
)
new_virtual = sorted(
    [e[:3] for e in virtual_methods if e[0] != orphan_mid], key=lambda e: e[0]
)
cdata = bytearray()
cdata += enc_uleb(len(static_fields))
cdata += enc_uleb(len(inst_fields))
cdata += enc_uleb(len(new_direct))
cdata += enc_uleb(len(new_virtual))
cdata += encode_list(static_fields, False)
cdata += encode_list(inst_fields, False)
cdata += encode_list(new_direct, True)
cdata += encode_list(new_virtual, True)
data += cdata
print(f"new class_data at {new_cdata_off} ({len(cdata)} bytes) direct={[e[0] for e in new_direct]} virtual={[e[0] for e in new_virtual]}")

# --- 5) point class_def at new class_data ---
# NOTE: deliberately do NOT bump the CLASS_DATA_ITEM map count: the
# new item is appended at EOF (non-contiguous), and sequential dex
# parsers walk that map range item-by-item. ART itself loads
# class_data via class_def.class_data_off, which we patch here.
struct.pack_into("<I", data, victim_def_off + 24, new_cdata_off)

# --- 6) header sizes + signature + checksum ---
struct.pack_into("<I", data, 32, len(data))                       # file_size
struct.pack_into("<I", data, 32 + 18 * 4, len(data) - data_off)   # data_size
data[12:32] = hashlib.sha1(bytes(data[32:])).digest()
struct.pack_into("<I", data, 8, zlib.adler32(bytes(data[12:])) & 0xFFFFFFFF)

open(DST, "wb").write(data)
print(f"wrote {DST}: {len(data)} bytes")
