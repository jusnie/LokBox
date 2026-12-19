#!/usr/bin/env python3
"""Neutralize the PairIP license check in the stub classes.dex.

Why: com.pairip.application.Application.attachBaseContext() and
LicenseContentProvider.onCreate() both call
LicenseClient.checkLicense(Context). That check (a) requires the
installing package to be com.android.vending (performLocalInstallerCheck)
and (b) on failure routes to LicenseActivity error dialog -> exitApp()
(System.exit). Any sideloaded/repacked install therefore self-closes.

Patch (same file size, dex header signature/checksum recomputed):
  1. LicenseClient.checkLicense: first instruction -> return-void
     (covers both callers, incl. any caller in the packed payload).
  2. Application.attachBaseContext: the invoke-static checkLicense -> nops.
Usage: patch_pairip_license_check.py [path-to-classes.dex]  (default classes.dex)
Requires: androguard (pip install androguard) -- used only to LOCATE code.
"""
import hashlib, logging, struct, sys, zlib
logging.disable(logging.CRITICAL)

def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "classes.dex"
    from androguard.core.dex import DEX
    data = bytearray(open(path, "rb").read())
    orig_size = len(data)
    d = DEX(bytes(data))
    byname = {c.get_name(): c for c in d.get_classes()}

    def method(clsname, mname):
        for m in byname[clsname].get_methods():
            if m.get_name() == mname:
                return m
        raise SystemExit(f"method not found: {clsname}->{mname}")

    def insns_off(m):
        # code_item header is 16 bytes; insns follow
        return m.get_code().get_off() + 16

    # --- patch 1: LicenseClient.checkLicense first insn -> return-void ---
    m = method("Lcom/pairip/licensecheck/LicenseClient;", "checkLicense")
    off = insns_off(m)
    first = list(m.get_code().get_bc().get_instructions())[0]
    units = first.get_length() // 2
    struct.pack_into("<H", data, off, 0x000E)  # return-void
    for i in range(1, units):
        struct.pack_into("<H", data, off + 2 * i, 0x0000)  # nop fill
    print(f"[1] checkLicense @file[{off}] -> return-void (+{units-1} nop)")

    # --- patch 2: Application.attachBaseContext invoke-static -> nops ---
    m = method("Lcom/pairip/application/Application;", "attachBaseContext")
    off = insns_off(m)
    pos = off
    hits = 0
    for ins in m.get_code().get_bc().get_instructions():
        ln = ins.get_length()
        if ins.get_name() == "invoke-static" and "LicenseClient;->checkLicense" in ins.get_output():
            for i in range(ln // 2):
                struct.pack_into("<H", data, pos + 2 * i, 0x0000)
            print(f"[2] Application.attachBaseContext invoke-static @{pos} -> nops ({ln}B)")
            hits += 1
        pos += ln
    assert hits == 1, hits

    # --- dex header: signature = SHA1(data[32:]); checksum = Adler32(data[12:]) ---
    data[12:32] = hashlib.sha1(bytes(data[32:])).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(bytes(data[12:])) & 0xFFFFFFFF)
    assert len(data) == orig_size
    open(path, "wb").write(bytes(data))

    # --- verify: reload + header recompute ---
    raw = open(path, "rb").read()
    assert hashlib.sha1(raw[32:]).digest() == raw[12:32], "signature mismatch"
    assert zlib.adler32(raw[12:]) & 0xFFFFFFFF == struct.unpack_from("<I", raw, 8)[0], "checksum mismatch"
    d2 = DEX(raw)
    by2 = {c.get_name(): c for c in d2.get_classes()}
    app = [m for m in by2["Lcom/pairip/application/Application;"].get_methods() if m.get_name() == "attachBaseContext"][0]
    outs = [i.get_output() for i in app.get_code().get_bc().get_instructions()]
    assert not any("checkLicense" in o for o in outs), outs
    lc = [m for m in by2["Lcom/pairip/licensecheck/LicenseClient;"].get_methods() if m.get_name() == "checkLicense"][0]
    first2 = list(lc.get_code().get_bc().get_instructions())[0]
    assert first2.get_name() == "return-void", first2.get_name()
    print(f"OK: {path} patched ({orig_size} bytes, unchanged), header valid, verified by re-disassembly")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
