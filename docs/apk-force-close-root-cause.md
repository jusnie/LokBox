# Force-close on open: root cause (checked from the files, 2026-12-19)

**Correction to PR #17/#18:** those fixed *installation* only. The app
then force-closes on launch. This doc records what was actually checked
in `classes.dex` / `AndroidManifest.xml` / the file tree — and what is
still missing. Do not treat PR #17/#18 as a launch fix.

## Launch path (disassembled from the stub `classes.dex`, 52 classes)

1. `com.pairip.application.Application.attachBaseContext(Context)`
   first calls `LicenseClient.checkLicense(Context)`, then super.
2. Superclass is the iJiami shell `s.h.e.l.l.S.attachBaseContext`:
   `gST()` → `Application.attachBaseContext` → `S.l(ctx)` →
   `N.l(app,"com.vector.lokbox")`, `N.r(app,"com.vistavideo.app.VistaVideoApplication")`.
3. `S.l`: `S.p = context.getFilesDir()`, `S.f = context.getPackageCodePath()`,
   ABI from `S.a()`/`S.ld()` (linker/link64 check), then `S.c(abi)`.
4. `S.c(abi)`: opens the APK itself as `ZipFile(S.f)` and extracts
   `assets/ijm_lib/<abi>/libexec.so` (+ `libexecmain.so` when `S.m`)
   into `S.p` (skipped silently if the entry is null), CRC-compared.
5. `s.h.e.l.l.N.<clinit>` (all `N` methods are JNI natives, no Java code):
   `System.load(S.p + "/libexec.so")` → on failure
   `System.loadLibrary("exec")` (+ `"execmain"`, `_x86` variants) to
   register the natives used in step 2 and to unpack
   `assets/ijiami.dat/.ajm` (`com.ijm.dataencryption.DETool.loadDEso`).

## Proven cause #1 — the packer's native libs are not in these files

- Repo scan: **zero ELF files** anywhere; no `assets/ijm_lib/`, no `lib/`.
- Original Drive-zip import tree (`809a44d`): also no `ijm_lib`/`libexec`/`.so`.
- Local reproduction on a workflow-style zip: `getEntry("assets/ijm_lib/arm64-v8a/libexec.so") == null` (same for every ABI), no `lib/<abi>/libexec.so`.
- So at launch: extraction skipped → `System.load(filesDir/libexec.so)`
  fails (file absent) → `loadLibrary("exec")` fails (nothing to load) →
  `UnsatisfiedLinkError`/`ExceptionInInitializerError` inside
  `attachBaseContext`, before any UI = **force close on open**.
  (In a complete Play bundle these libs ship with the device ABI —
  consistent with `requiredSplitTypes="base__abi"`; this Drive zip is
  an incomplete base extraction.)
- Ruled out by inspection: decoded manifest diff vs original =
  only ad-component `enabled=false` ×52, Unity startup meta-data `""`,
  `requiredSplitTypes` commas, `splits.required=false` — launcher/
  Application/providers untouched. The 4 badge PNGs are valid PNGs
  at their original dimensions.

## Proven cause #2 — PairIP license check kills sideloaded installs (FIXED here)

`LicenseClient.performLocalInstallerCheck()` requires the installing/
initiating package to be `com.android.vending`; failure routes to
`LicenseActivity` error dialog → `exitApp()` (`finishAndRemoveTask` +
`System.exit(0)`). Any repack/sideload therefore self-closes.

Fix in `classes.dex` (same 53,112 bytes; SHA-256 `9b241c2e…` → `f68ea917…`;
reproducible via `docs/patch_pairip_license_check.py`):
`LicenseClient.checkLicense` now returns immediately, and its call in
`Application.attachBaseContext` is NOP-ed; dex SHA-1 signature +
Adler-32 checksum recomputed and verified by re-disassembly.
Callers covered: `Application.attachBaseContext` + `LicenseContentProvider.onCreate`.

The workflow APK job now also emits a loud `::error` annotation when
no `libexec.so` is found, so a known-broken artifact can't ship silently.

## Still required to actually launch (cannot be fabricated)

`libexec.so` + `libexecmain.so` for the phone's ABI, from a **complete**
APK (matching this iJiami shell version — a random/other version may
not decrypt `ijiami.dat`). Either location works (step 4/5 above):
`assets/ijm_lib/<abi>/libexec.so` or `lib/<abi>/libexec.so` at repo root
(the repacker already stores `.so` uncompressed + `zipalign -p`).

How to get them:
- From the original `.apk` the Drive zip was extracted from: unzip it
  and copy `assets/ijm_lib/<abi>/` (or `lib/<abi>/`) into this repo.
- From a phone with the Play/original LOKBOX installed:
  `adb shell pm path com.vector.lokbox` (lists base + splits), then
  `adb pull` the base and `split_config.<abi>.apk`; take
  `lib/<abi>/libexec.so` + `libexecmain.so` from the split.
  (A split-APK extractor app on the phone works too.)
- Tell us the phone ABI: `adb shell getprop ro.product.cpu.abi`
  (usually `arm64-v8a`).

Confirm on the current build (optional, proves cause #1 on-device):
`adb logcat -c` → open the app → `adb logcat -d | grep -iE "libexec|UnsatisfiedLink|s\\.h\\.e\\.l\\.l|pairip|FATAL EXCEPTION"`.

**Until `libexec*` is added, the rebuilt APK will still force-close** —
the PairIP blocker is removed, the native-lib blocker is not fixable
from the files currently in this repo.
