#!/usr/bin/env python3
"""Rewrite a repacked APK zip the way aapt2 would leave it.

Android's installer/PackageManager expects `resources.arsc` STORED
(uncompressed, then zipaligned) so it can mmap it; a plain `zip -r`
deflates it (verified: 4,564,548 -> 782,264 bytes, type 8) and the
install then fails generically ("App not installed") even though
aapt2/apksigner accept the file. This rewrites the zip preserving
entry order/metadata, storing .arsc/.so entries and deflating the rest.
Usage: repack_store_arsc.py <unsigned.apk> <out.apk>
"""
import sys, zipfile

def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__); return 2
    src, dst = sys.argv[1], sys.argv[2]
    with zipfile.ZipFile(src) as zin, \
         zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zi.comment = info.comment
            zi.compress_type = (zipfile.ZIP_STORED
                                  if info.filename.endswith((".arsc", ".so"))
                                  else zipfile.ZIP_DEFLATED)
            zout.writestr(zi, data)
    print(f"wrote {dst}: .arsc/.so stored uncompressed, others deflated")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
