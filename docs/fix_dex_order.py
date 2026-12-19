#!/usr/bin/env python3
"""Fix dex ordering violations that break ART binary search.

Emulator (API 33) crash on the PR #24 build:
  RuntimeException: Unable to instantiate application
  com.pairip.application.Application ...
  ClassNotFoundException: Didn't find class "com.pairip.application.Application"

Root causes found by auditing classes.dex tables (androguard tolerates
both; ART binary-searches them):
  1. string_ids out of order at idx 207: PR #24 shortened the
     LicenseClient$2 descriptor in place to 'Ls/h/e/l/l/A;', which
     alphabetically belongs at idx ~298. ART's FindTypeId binary
     search over string_ids/type_ids then fails for other strings
     (e.g. Lcom/pairip/application/Application;).
  2. class_defs not sorted by type_idx (shell S, type 155, sits at
     position 0). Dex spec requires ascending type_idx order.

Fix (keeps every index/offset stable, no remapping needed):
  1. Rewrite string 207's string_data back to its original content
     'Lcom/pairip/licensecheck/LicenseClient$2;' (41 chars; the
     original bytes occupy exactly the same slot). This removes the
     stub class s.h.e.l.l.A again - the manifest factory is the
     framework class (PR #23), so A is not needed by the framework;
     whether donor libexec requires A at JNI_OnLoad is the next
     emulator-staged question.
  2. Permute the 52 class_def records into ascending type_idx order
     (records hold only offsets; nothing references class_defs by
     index, so permuting is safe).
  3. Recompute header SHA-1 signature + Adler32 checksum.

File size unchanged (53,130 B). Run audits after: string_ids and
class_defs must both show 0 order violations.
"""
import hashlib
import struct
import sys
import zlib

PATH = sys.argv[1] if len(sys.argv) > 1 else "classes.dex"
d = bytearray(open(PATH, "rb").read())

def u32(off):
    return struct.unpack_from("<I", d, off)[0]

string_ids_size, string_ids_off = u32(56), u32(60)
type_ids_off = u32(68)
class_defs_size, class_defs_off = u32(96), u32(100)

def read_str(idx):
    off = u32(string_ids_off + idx * 4)
    # uleb128 length
    r, s, p = 0, 0, off
    while True:
        b = d[p]; p += 1; r |= (b & 0x7F) << s
        if b < 0x80: break
        s += 7
    raw = bytes(d[p:p + r * 3])
    end = raw.find(b"\x00")
    return (raw[:end] if end >= 0 else raw).decode("utf-8", "replace"), off, r

# --- 1. restore string 207 ---
cur, off207, ln207 = read_str(207)
assert cur == "Ls/h/e/l/l/A;", f"unexpected string207: {cur!r}"
_, off208, _ = read_str(208)
orig = b"Lcom/pairip/licensecheck/LicenseClient$2;"
assert len(orig) == 41
blob = bytes([41]) + orig + b"\x00"
assert off207 + len(blob) == off208, (off207, len(blob), off208)
d[off207:off207 + len(blob)] = blob
print(f"string207 restored at data off {off207} ({len(blob)}B)")

# --- 2. sort class_defs by type_idx ---
records = []
for i in range(class_defs_size):
    start = class_defs_off + i * 32
    records.append((u32(start), bytes(d[start:start + 32])))
assert [r[0] for r in records] != sorted(r[0] for r in records), "already sorted?"
records.sort(key=lambda r: r[0])
for i, (_, rec) in enumerate(records):
    start = class_defs_off + i * 32
    d[start:start + 32] = rec
print(f"sorted {class_defs_size} class_def records by type_idx")

# --- 3. header signature + checksum ---
d[12:32] = hashlib.sha1(bytes(d[32:])).digest()
struct.pack_into("<I", d, 8, zlib.adler32(bytes(d[12:])) & 0xFFFFFFFF)

open(PATH, "wb").write(d)
print(f"wrote {PATH}: {len(d)}B sha256={hashlib.sha256(bytes(d)).hexdigest()}")
