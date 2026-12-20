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

## Update 2026-12-19: donor libs found on GitHub, added + verified statically

The Drive zip and Aptoide copy lack these libs, and no GitHub mirror of
`com.vector.lokbox` exists — but other iJiami-packed apps decompiled on
GitHub bundle the same-generation shell libs. Donor chosen:
`Tiagomc123/YouCine_APK_para_Android` (raw extracted YouCine APK:
`assets/ijm_lib/<abi>/libexec.so` + `libexecmain.so`, plus
`assets/ijiami.ajm` like ours). Verification before use:

- Shell inventories compared by disassembly — donor `s.h.e.l.l.N`
  natives (`al,b2b,l,m,r,ra,sa,x`), `C.i(I)V`, and every `S` method
  (`a,c,c,g,gET,gST,il,l,ld,sp,attachBaseContext,onCreate`) are
  **identical** to our stub dex; donor additionally has class `A`
  (AppComponentFactory) which ours lacks (see residual risk).
- ELF per folder: arm64-v8a = AArch64 636,696 B
  (`512180fa…7bae`), armeabi = ARM32 435,600 B (`813ef57f…8cfd`),
  x86 = 556,824 B (`db40145f…9bd4`), x86_64 = 667,144 B
  (`7ad636af…7f89`); `libexecmain.so` siblings likewise correct.
  Strings show `ijiami SecLLVM compiler 1.7.4.20` + `ijiami.dat`.
- Installed at BOTH shell paths: `assets/ijm_lib/<abi>/` (primary
  extraction in `S.c`) and `lib/<abi>/` (`loadLibrary("exec")`
  fallback; armeabi folder files reused as `armeabi-v7a`).
- Local workflow simulation: repack zip now has all entries
  (`S.c` getEntry finds every ABI), `.so` stored uncompressed,
  `testzip` clean, 1,816 entries.

Residual risk (needs the on-device tap to settle): donor shell has
the extra class `A`; if its `libexec` hard-registers natives for `A`
at `JNI_OnLoad`, load could still fail — class-name strings are
encrypted in the SecLLVM build, so this is not decidable statically.
If launch still crashes, send `adb logcat` (command above) and we
fall back to the exact donor-generation hunt (e.g. `boemekeld/mfcapp`
pre-ajm set, also verified identical `N`/`S`/`C`).

## Update 2026-12-19 (2): on-device FC persisted — second missing piece found

User installed the PR #20 build: still force-close on open. Re-audit
(not guesswork), each item checked against the actual files:

- **DT_NEEDED ruled out:** every donor `libexec*` needs only system
  libs (`liblog/libandroid/libc/libm/libdl` [+`libz/libstdc++`]).
- **PairIP ruled out:** remaining `exitApp/scheduleAppShutdown`
  paths are only reachable via `LicenseClient.checkLicense` /
  `initializeLicenseCheck`; live callers in the patched dex are
  just `LicenseContentProvider.onCreate → checkLicense` (body now
  early-returns) and the dead internal lambda. No live caller.
- **ABI folders ruled out:** `S.ld()` maps ELF `e_machine` →
  `arm64-v8a|armeabi|x86|x86_64`, all present in `assets/ijm_lib/`.
- **16 KB-page alignment OK for Tiagomc set:** both LOAD segments
  `p_align=0x4000` (ycb/Xuper/mfcapp sets are 0x1000 in segment 2).
- **Shell fingerprint:** `S/N/C` fields + strings identical to
  Tiagomc except our `N.<clinit>` adds a `File.setWritable(false)`
  step before `System.load` (Java-side only, native interface
  unchanged). Donor also has class `A` (native `al`), ours has
  none — still a listed residual risk.
- **FOUND — omitted in PR #20:** `S.sp()` reflectively calls
  `com.ijm.dataencryption.DETool.loadDEso(apkPath, filesDir, pkg)`
  (invoked from native code; no Java caller in stub dex). The
  reference `DETool` (huyuanhao/guilvN) extracts
  `libijmDataEncryption.so` / `libijmDataEncryption_arm64.so` /
  `_x86.so` / `_x86_64.so` **from assets root** into filesDir,
  `System.load`s it and calls native `dowork(...)`. The Tiagomc
  donor tree has all four at `assets/` root (369,376 / 484,192 /
  401,464 / 500,112 B) — PR #20 only copied `assets/ijm_lib/*`, so
  the PR #20 build was still missing this set, same incomplete
  Drive-zip pattern. Now added at `assets/` root (ELF verified:
  default=ARM32, `_arm64`=AArch64 `d041b645…`, `_x86`=x86,
  `_x86_64`=x86-64), repack simulation clean (1,820 entries).

Tiagomc full profile now matches our shell's expectations:
`ijiami.dat` + `ijiami.ajm` (both present in donor tree too) +
`ijm_lib/<abi>/libexec{,main}.so` + DE assets. If this build still
force-closes, the remaining suspects are (a) `A`-registration in
`JNI_OnLoad`, (b) app-native libs that lived in the original
Play `split_config.<abi>.apk` and are loaded by decrypted app
code. Both are decidable only from logcat — capture:
install a logcat app (e.g. LogFox/aLogcat) or use
`adb logcat -c` → open app → `adb logcat -d | grep -iE
"libexec|UnsatisfiedLink|s.h.e.l.l|DETool|ijm|FATAL|AndroidRuntime"`.

## Update 2026-12-19 (3): universal (all-ABI) build for Tecno Spark 20C

User's phone: Tecno Spark 20C — MediaTek Helio G36, 64-bit
Cortex-A53 (primary ABI `arm64-v8a`, Android 13/API 33). The APK
was already single-file all-ABI; hardened it to cover every ABI
name either path can request, so no split/ABI variant is needed:

- `assets/ijm_lib/armeabi-v7a/` added (alias of `armeabi/` —
  `S.a()` can return `ro.product.cpu.abi` = `armeabi-v7a`, while
  `S.ld()` returns `armeabi`).
- `lib/armeabi/` added (alias of `lib/armeabi-v7a/` — installer /
  `loadLibrary` armeabi fallback).
- `libijmDataEncryption.so` also placed in each `lib/<abi>/`
  (correct-architecture file per ABI) as the standard
  `loadLibrary("ijmDataEncryption")` fallback location, in
  addition to the evidenced assets-root extraction.
- CI verify step now checks every `assets/ijm_lib/<abi>/` +
  `lib/<abi>/` libexec pair (arm64-v8a/armeabi/armeabi-v7a/x86/
  x86_64) and every DE lib location — missing entries raise a
  `::error` annotation.
- Local simulation: YAML valid, universal check `missing=0`,
  repack clean (1,831 entries, all `.so` stored).

The arm64-v8a files the Spark 20C actually loads are unchanged
from PR #21; this change removes ABI-name variance across
devices. Still requires the on-device launch test (and logcat
if it still crashes) before claiming the force-close is fixed.

## Update 2026-12-19 (4): boot-blocker BEFORE the shell — appComponentFactory class missing from stub dex

Universal build (PR #22) still crashes straight on open. New
suspect, verified from files: our manifest declares
`android:appComponentFactory="androidx.core.app.CoreComponentFactory"`,
but `classes.dex` contains **no** factory class at all — zero
`ComponentFactory` strings, no `s.h.e.l.l.A`, no
`androidx/core/app/CoreComponentFactory` (52 classes audited).
Packed donor manifests show the expected packed value:
Tiagomc YouCine `appComponentFactory="s.h.e.l.l.A"` (class `A`
present in its stub dex, delegating to the original factory
stored in `A.orignName`); mfcapp likewise `s.h.e.l.l.A`.
Android instantiates the factory class *before* creating the
Application (`LoadedApk.makeApplication` →
`instantiateAppComponentFactory`), so with the class absent
launch dies instantly — before PairIP, before `S.attachBaseContext`,
before any `libexec` code. That is consistent with every build
so far crashing identically regardless of native-lib fixes
(all of which are downstream of factory instantiation).

Fix (`docs/patch_manifest_factory.py`, same-size binary patch):
`appComponentFactory` value → `android.app.AppComponentFactory`
(framework boot-classpath class — the no-`A` iJiami configuration:
shell Application is created from stub dex, unpack swaps in the
decrypted dex during `attachBaseContext`, later components load
through the updated classloader), and
`extractNativeLibs=false→true` to match the packed-donor profile
(Tiagomc packed manifest: `"true"`) for the `loadLibrary`
fallbacks in a sideloaded universal APK. Verified by re-decode:
factory=`android.app.AppComponentFactory`,
extractNativeLibs=true, zero remaining `CoreComponentFactory`
references, manifest still 61,512 B, repack simulation clean.

Caveat unchanged: this removes a *proven* startup blocker that
precedes every previous fix; whether launch now completes
through unpacking still needs the on-device test (Spark 20C).
If it still crashes, the logcat signature will now be past
factory instantiation and will finally discriminate between
the remaining suspects (`A`-registration in `libexec`, missing
app natives from the original split).

## Update 2026-12-19 (5): PR #23 build still FC — stub class A added to dex

User device-tested PR #23 build (factory fix): still
force-close. That moves the failure past factory instantiation
into Application/shell startup. Next suspect above is now
addressed directly: donor `libexec` is built for shells
containing `s.h.e.l.l.A` with `public static native al(...)`
(Tiagomc/mfcapp stub dexes both have it; ours had no A), so its
`JNI_OnLoad` FindClass/RegisterNatives for A can fail the whole
load before N natives register.

No Java/smali tooling exists in this sandbox (release-asset
downloads are blocked; androguard's dex writer fails round-trip
on this dex), so `docs/add_stub_A_repurpose.py` performs a
same-count surgical edit with **zero index shifts**:

- Victim: dead PairIP inner class `LicenseClient$2` (entry
  points patched out; never instantiated on live paths).
  Chosen by simulating ART's lower_bound type search: at its
  slot, `Ls/h/e/l/l/A;` becomes findable while N/C/S and the
  PairIP Application remain findable; only by-name search for
  the dead LicenseClient family may miss (those classes load
  by index, never by name, on live paths).
- Its descriptor string is shortened in place to
  `Ls/h/e/l/l/A;`; its `verifyLicense` method_id slot is
  renamed in place to the donor A signature
  `al(ClassLoader, ApplicationInfo, String, String):ClassLoader`
  and moved to direct methods as `public static native`
  (0x109, code_off 0) via a rebuilt class_data appended at EOF;
  class marked ABSTRACT (never instantiated — manifest factory
  is the framework class from PR #23, so the system never
  constructs A; it only needs to exist for native registration).
- Header sizes/checksum/SHA-1 recomputed. Verified three ways:
  header signature+adler OK; Androguard parses the dex (52
  classes, A present, $2 gone, N/S/C intact, checkLicense still
  returns immediately); independent raw class_data decode shows
  A direct methods `<init>` (original code) + `al` native with
  the exact donor proto. Repack simulation clean (dex 53,130 B).

Remaining suspects if this still crashes (logcat decides):
DETool data-decryption stage, or app-native libs that lived in
the original Play `split_config.arm64_v8a.apk` and are loaded
by decrypted app code after successful unpack.

## Update 2026-12-19 (6): CI emulator smoke test added

User has no adb/Shizuku (and this sandbox has no Java/adb/
emulator), so an `emulator-test` job was added to
`.github/workflows/build-apk-ipa.yml`, gated by the
`emulator_test` workflow_dispatch input (default false). When
enabled it downloads the just-built `LokBox-APK-repacked`
artifact, boots an API 33 `x86_64` google_apis emulator
(`reactivecircus/android-emulator-runner`), installs the APK,
launches `com.vistavideo.app.MainActivity`, waits 30 s, then
captures pidof/dumpsys/logcat/screenshot, writes the verdict +
filtered logcat to the run summary (with a `::error`
annotation carrying the crash line), and uploads an
`emulator-logcat` artifact. Dispatch with:
`gh workflow run build-apk-ipa.yml --ref main -f emulator_test=true`.
Caveat: emulator is x86_64 (Spark 20C is arm64) and iJiami may
behave differently under emulation — treat it as a fast
pre-screen, with the on-device tap as final proof.

## Update 2026-12-19 (7): emulator found the real first crash — dex table ordering

First successful emulator run (50494564256, API 33 x86_64):
install OK, launch → `RuntimeException: Unable to instantiate
application com.pairip.application.Application ... ClassNotFoundException:
Didn't find class "com.pairip.application.Application"`. Auditing
`classes.dex` table ordering (ART binary-searches these; androguard
does not check them) showed two violations:

1. **string_ids disorder at idx 207** — PR #24 shortened the
   `LicenseClient$2` descriptor in place to `Ls/h/e/l/l/A;`, but that
   string sorts at idx ~298 (before `Ls/h/e/l/l/C;`). One misplaced
   entry breaks the binary search, so ART cannot find other type
   strings (e.g. Application, string idx 170) → ClassNotFound at
   Application instantiation, before any shell/native code runs.
2. **class_defs not sorted by type_idx** — shell `S` (type 155) sat
   at position 0, Application (45) at position 1. Dex spec requires
   ascending type_idx; binary search over class_defs fails the same way.

This ordering stage precedes every earlier suspect (PairIP license,
libexec natives, DETool): the process died while the framework was
still locating the Application class. It also explains why PR #19–#23
device builds kept force-closing identically — class_defs disorder was
already present in the packed dex; PR #24 added string disorder on top.

Fix (`docs/fix_dex_order.py`, no index remapping):
- Rewrite string 207's data back to the original
  `Lcom/pairip/licensecheck/LicenseClient$2;` (same slot, 43 B). This
  drops stub class `A` again for now (manifest factory is the
  framework class since PR #23; whether donor libexec needs `A` at
  JNI_OnLoad is the next staged question the emulator will answer).
- Permute the 52 class_def records into ascending type_idx order
  (records hold only offsets; nothing indexes class_defs by position).
- Recompute header SHA-1 + Adler32. Same size 53,130 B.
Post-fix audit: string_ids / type_ids / class_defs order violations
all 0. New dex sha256 `ddd0c79c…f228`.

## Update 2026-12-19 (8): ordering fix alone did NOT cure it — bisecting dex deltas

Emulator retest of the Update-7 dex (run 50495509769): **same**
`ClassNotFoundException: Didn't find class
"com.pairip.application.Application" on path: DexPathList[[zip file
".../base.apk"], ...]`. Report-step annotations proved the shipped
`classes.dex` inside the APK is byte-identical to the repo file
(sha256 `ddd0c79c…`, 53,130 B, single dex entry). Simulated ART
binary searches (FindTypeId by descriptor, FindClassDef by type_idx)
succeed on this dex under codepoint/UTF-16/MUTF-8 comparators, and
all 744 strings are strictly valid MUTF-8 — so ART is most likely
**rejecting the dex at open/verify**, not failing a lookup. Remaining
deltas vs the pristine dex: (a) PR #19 code patch, (b) `$2` classdef
access=ABSTRACT + class_data_off appended at EOF 53112 (outside the
map's TYPE_CLASS_DATA_ITEM range), (c) method_id 181 renamed
(`verifyLicense`→`al`, proto 46), (d) +18 B tail, (e) classdef sort.
(method/field id “disorder” exists identically in the pristine dex —
ijiami never sorts them and ART indexes them directly.)

Bisect build: pristine dex + PR #19 PairIP patch + classdef sort
**only** (no $2 changes, no appended tail; 53,112 B, sha256
`79a4f95e…2dbc`, all ordering audits clean). Emulator verdict decides:
further progress ⇒ (b)/(c)/(d) were the poison; same ClassNotFound ⇒
the extracted pristine dex itself is rejected by ART 33 and the stub
dex must be rebuilt/replaced.

## Update 2026-12-19 (9): verifier verdict — superclass-first ordering (sort was wrong)

With `pm compile -f -m verify` + filtered logcat annotations, the
emulator gave ART's exact rejection (run 50496887045):

```
E dex2oat64: Failed to open dex file from oat file. File: base.apk
Error: Failure to verify dex file 'base.apk': Invalid class definition
ordering: class with type idx: '45' defined before superclass with
type idx: '155'
```

ART 13's DexFileVerifier requires every class to be defined **after
its superclass** in class_defs order. Ascending type_idx sort puts
Application(45) before S(155) — illegal. The pristine ijiami order
(S first) satisfies superclass-first for all 52 classes (local audit:
0 violations incl. interfaces), which also proves ART does **not**
binary-search class_defs by type_idx (otherwise no ijiami dex could
ever load). Correction of Update 7/8: classdef sort reverted; the
string_ids fix from Update 7 stays valid (PR #24's in-place A rename
did break string order — that whole approach is dropped).

Current dex = pristine + PR #19 PairIP patch, original classdef
order (53,112 B, sha256 `f68ea917…051c` — byte-identical to the PR #19
build's dex). Combined with PR #20–#23 (donor libexec + DE libs +
universal ABIs + framework factory), this is the first time the full
stack is emulator-tested; expect it to pass Application instantiation
and reveal the next stage (libexec/DETool) in logcat if it still dies.

## Update 2026-12-19 (10): dex loads; native SIGSEGV in unpacked shell code — stub A restored properly

Update-9 stack on emulator (runs 50497375679+): dex verification
passes (both dexopts complete), Application instantiates, then the
process dies ~1 s in with **SIGSEGV fault addr 0x0, “Cause: null
pointer dereference”, PC in an anonymous mapping** (ijiami unpacked
code), restarts, dies again. Prime suspect: donor `libexec` does
`FindClass("s.h.e.l.l.A")` → null (stub factory class dropped from
our dex long ago) and dereferences the null jclass/JNIEnv result
unchecked inside its unpacked payload. PR #24’s A attempt fixed the
class but broke string order; PR #34 removed A again.

Proper fix (`docs/add_stub_A_v2.py` + `docs/order_classdefs.py`):
full spec-compliant dex surgery — A’s descriptor string moved to its
correct sorted slot (207→298, written into $2’s old string_data
slot), $2’s type moved to its correct type_ids position (82→152),
**every** string/type reference remapped (structures, code operands
via a format-accurate instruction walker validated against all 223
code items, annotations, static values), debug_info pointers zeroed,
$2’s classdef repurposed as A (superclass Stub kept; class_data =
crafted `<init>()V` calling `Stub.<init>` + native `al` renamed from
`verifyLicense` method_id 181 with proto46), and classdefs
topologically ordered superclass+interfaces-first (0 violations).
Same size 53,112 B; audits clean (string/type order 0, hashes OK,
androguard parses: A present with al native 0x109, $2 gone, PairIP
patch intact). Native-frame capture added to the CI report step in
case the crash persists (frames will name the next stage). Emulator
verdict pending at time of writing.

## Update 2026-12-19 (11): stub A killed the SIGSEGV; section-walk fix follows

Run 50500434911 (PR #45 dex): the native SIGSEGV is **gone** — no
fault 0x0, no anonymous-PC tombstone. The process instead died with
Java `ClassNotFoundException: com.pairip.application.Application`
because dex2oat rejected the dex: `String data shorter than
indicated utf16_size 63`. Cause: ART’s verifier walks STRING_DATA
sequentially, so PR #45’s in-slot overwrite of the victim’s
string_data desynced the walk. Fix in `add_stub_A_v2.py`: both
victim slots (string_data, class_data) keep their original bytes;
A’s string_data + class_data are appended at EOF and reached via
string_ids/classdef offsets; map counts unchanged (744 strings);
file padded to a 4-byte multiple (53,144 B, sha256
`e2fd9d7c…819e26`). Audits: sequential walk = 744 items ending
exactly at the next section (48677); string/type order and
superclass+interface-first classdef order 0 violations; header
hashes valid. The stub-A hypothesis is now strongly supported
(native stage passed); remaining emulator verdict pending — the
next failure, if any, will be a Java-stage error, not a native
crash. On-device arm64 (Spark 20C) tap remains final proof.

## Update 2026-12-19 (12): map-entry containment revealed; exact in-slot tiling

Run 50502709863 (appended-at-EOF dex): dex2oat rejected with
`No data map entry found @ cf78; expected 2002` — ART requires every
referenced data offset to lie inside a map-listed section of the
matching type, so EOF-appended items are illegal (and bare in-slot
overwrite desyncs the sequential walk). Fix: exact tiling inside the
victim slots — A string_data (15 B) + one dummy string item fills
the 43 B slot; A class_data (15 B) + a 4 B zero-count dummy fills
the 19 B slot; map counts STRING_DATA 744→745, CLASS_DATA 51→52
(both verified against sequential-walk item counts). Audits: both
section walks end exactly at the next section (745 items → 48677,
52 items → 51495), ordering 0 violations, hashes valid, 53,112 B
sha256 `09191e9f…8285`. This satisfies both ART rules (sequential
walk sync + section containment) that sank the previous two builds.
Emulator verdict pending.

## Update 2026-12-19 (13): identity-map victim C — proto order preserved

Run 50503276557 ($2 tiling dex): string/class_data containment
passed; next verifier layer fired: `Out-of-order proto_id
arguments`. Root cause: the $2 victim moves type 82→152, shifting
70 type indices and breaking proto_ids sort order. Fix: victim is
now `Ls/h/e/l/l/C;` (type 153, string 299) — `Ls/h/e/l/l/A;` sorts
into exactly C’s slots, so string/type maps are identities:
proto_ids stay byte-identical to pristine and method_ids order
intact (C.i → al rename still sorts: 0 violations). C is an ideal
donor: exactly 2 direct methods, 0 fields, no annotations/static
values; `<init>` code slot 24 B fits the crafted init exactly;
native `i` (0x109) renames to `al` proto46; class_data 16 B fits
A’s encoding exactly (rem=0, no dummies, map counts unchanged
744/51). Audits: walks 744→48677 and 51→51495 exact, superclass
Stub, hashes valid, 53,112 B sha256 `b4d7d844…d6524`. Emulator

## Update 2026-12-19 (14): dex2oat passes; SIGSEGV persists in unpacked payload

Run 50503856715 (C-victim dex): **dex file verification passes** —
dexopt proceeds to class verification. Two findings: (1) a warning
that crafted `A.<init>` had “invalid arg count (0)” — the 35c
invoke-direct unit0 had count/first-reg nibbles swapped (0x0170 →
0x1070; original C.<init> bytes confirm); fixed. (2) The process
still SIGSEGVs ~1.5 s in (fault 0x0, PC in anonymous unpacked
mapping) — so stub-A presence alone is not sufficient for donor
libexec. Signature comparison vs donor dex: our S/N/C are
identical to donor’s; donor A additionally has 6 fields
(acf/orignACF/orignAppName/orignName/packageName/
supportInstantiateClassLoader) and 9 more methods
(ga/ls/getACF/instantiate*), all self-contained (no Java callers
outside A itself in either dex; our C has zero Java references, so
repurposing it is call-site-safe). Suspect now: libexec’s payload
looks up A members beyond <init>/al (GetMethodID/GetFieldID → null
→ deref), or expects AppComponentFactory superclass. CI tombstone
capture widened (Cmdline/signal/backtrace) for the next run to
localize. <init> fix shipped with this update; verdict pending.

## Update 2026-12-19 (15): $2 victim repaired (double-remap bug) + method resort; C restored

Run 50504467855 (C-victim, <init> fixed): dex2oat fully clean, still
SIGSEGV fault 0x0 in the anonymous payload. New hypothesis: donor
libexec needs **both** A (`al`) and C (native `i(I)V`) — the
C-victim build deleted `C.i`. Also found the true root cause of the
$2 builds’ proto failure: v2 remapped shared type_lists once per
referencing proto (43 sharings), corrupting 39 protos’ parameter
lists; ART’s proto sort key is (return_type, parameters). v3
(`docs/add_stub_A_v3.py`): victim back to $2 (C intact — `<init>` +
`i(I)V` native verified), deduped type_list remap, method_ids
re-sorted (212 moved) with mmap applied to code invoke operands,
class_data indices (all lengths preserved), and annotation/static
METHOD values. Audits: proto/method order 0 violations, walks
745→48677 / 52→51495 exact, hashes valid, 53,112 B sha256
`abcfa2ac…26336c`. Discriminating test: if the native stage now
passes, C-presence was the missing piece.

## Update 2026-12-19 (16): annotations_directory method_idx remap (v3 r2)

Run 50505085849 (v3 first build): dex2oat `Invalid
annotations_directory_item` — the directory’s method_annotations[]
method_idx values had not been remapped through mmap (212 methods
moved). Fix: rewrite those u32s via mmap in the annotation walk
(within-class order preserved, so directories stay sorted; audit:
18 directories, 0 unsorted). Everything else from Update 15
unchanged; androguard parses output with A present and C intact
(`i(I)V` native). 53,112 B sha256 `9fe3ee59…a8f903`.
Emulator verdict pending — same discriminating test as Update 15.
verdict pending.

## Update 2026-12-19 (17): field_id class_idx tmap fix (v3 r3)

Run 50505545254 (v3 r2): dex2oat `Invalid class_data_item`. Local
audit found the cause: the structural remap rewrote field_ids’
type_idx and name_idx but NOT class_idx (a type index) — after tmap
renumbering, every field pointed at the wrong class. Fix: remap
class_idx via tmap alongside. Audit now clean: 0 class_data
anomalies (pristine baseline also 0), proto/method order 0
violations, walks exact, A present + C intact. 53,112 B sha256
`30b0a4b1…c97fb8f747`. Emulator verdict pending — first run that
both passes verification and keeps C.i.

## Update 2026-12-19 (18): field_ids resort + class_data section repack (v3 r4)

Run 50505999277 (v3 r3): dex2oat `Out-of-order field_ids` — the
victim’s field also changed class (82→152). v3 now re-sorts
field_ids (71 moved) with fmap applied to code iget/iput/sget/sput
operands, class_data field indices, annotations_directory
field_idx, and FIELD/ENUM encoded values. One class’s field segment
shrinks by 1 B under the resort, so class_data is now **repacked as
a section** (51 items, 1825 B into the 1830 B section, classdef
offsets updated, map count unchanged at 51; victim item becomes
A’s). Full local audit suite clean: proto/method/field order
0 violations, walks exact (745→48677, 51 items→51490), 0 class_data
anomalies vs pristine baseline, annotations directories sorted,
A present + C/N natives intact. 53,112 B sha256 `fb410572…51f69f5abca87`
(full: `fb4105729bc226873120d8fde8d9b9815856178102d8c68b00751f69f5abca87`).
Emulator verdict pending — first build expected to pass full
verification with C.i intact.

## Update 2026-12-19 (19): annotation dedupe + set re-sort (v3 r5)

Run 50506497866 (v3 r4): dex2oat `Out-of-order entry types: 61 then
60`. Root cause: annotation_set_item entries must remain sorted by
type_idx after tmap (82→152 breaks it in 6 sets), and shared
annotation items were being re-remapped on every visit (values
drifted repeatedly — same bug class as type_lists). Fix: dedupe
enc_annotation by item offset, dedupe walk_ann_set by set offset,
and re-sort each set’s entries by remapped type_idx in place.
Audit: all 52 sets now exactly equal sorted single-tmap of pristine
(0 mismatches); full suite otherwise unchanged/clean. 53,112 B
sha256 `9be87558…51caa0aa1a`. Emulator verdict pending.

## Update 2026-12-19 (20): catch-handler type_idx remap (v3 r6)

Run 50506996594 (v3 r5): dex passed structural checks but ART marked
`s.h.e.l.l.S` erroneous (`Rejecting class
com.pairip.application.Application that attempts to sub-type
erroneous class s.h.e.l.l.S`; three `Verification error` lines in
LicenseResponseHelper). Root cause: try/catch handler type indices
(sleb128 size / uleb128 type_idx in encoded_catch_handler_list) were
never remapped through tmap — every `catch (Exception)` (type 114)
became `catch (Enum)` (113), which the verifier rejects. Fix: walk
every code_item’s handler list and rewrite type_idx via tmap
(158 pairs; all length-preserved under uleb128). Audit: output
catch-type multiset exactly equals tmap(pristine); full suite
(proto/method/field order, walks, hashes, class_data semantics,
annotation sets/directories) clean. 53,112 B sha256
`2562268c…722bdb5e7`. Emulator verdict pending — this is the first
build where S should verify cleanly.

## Update 2026-12-19 (21): v3-r6 discriminating result — dex valid, native SIGSEGV persists

Run 50507672099 (v3 r6): **no Java crash, no verify error** — `s.h.e.l.l.S`
verifies cleanly for the first time with the $2-victim dex and C intact.
Process starts, then dies of the same native SIGSEGV (fault 0x0, anonymous
PC 0x391ce, ~1.7 s in) at **identical offsets** to the C-victim builds
(PR #48/#49). Conclusions: (a) missing `C.i` was NOT the cause; (b) the
`<init>` 35c fix was not the cause either (already fixed, same offsets);
(c) the donor `libexec.so` payload still dereferences null — most
consistent with it needing more of class A's surface than the minimal
`<init>`+native `al` stub provides. (One residual warning: dex2oat
`LicenseClient.createResultListener` failed verification because the
call site invoked `A.<init>()V` with the old 2-register count — fixed in
the v4 build by patching that invoke to count 1.)

## Update 2026-12-19 (22): full donor-A transplant via dex rebuilder (v4)

New `docs/build_stub_A_v4.py` is a general dex rebuilder: parses pristine
+ donor dexes, merges tables (strings 784, types 175, protos 170, fields
153, methods 443), transplants donor `s.h.e.l.l.A` wholesale (superclass
`android.app.AppComponentFactory`, access 0x11, 6 fields, 10 methods incl.
native `al`, donor code bodies remapped by signature), relocates every
section (code items 4-byte padded, type_lists padded, debug dropped),
rebuilds the map. Donor `<init>` constants localized:
`com.world.youcinemobile` -> `com.vector.lokbox`,
`com.mobile.brasiltv.app.App` -> `com.vistavideo.app.VistaVideoApplication`
(`androidx.core.app.CoreComponentFactory` kept — it matches LokBox's
original manifest factory). Victim `$2` removed; its one external call
site (`LicenseClient.createResultListener`) now does `new A()` +
`A.<init>()V` (count patched 2->1). Manifest `appComponentFactory` ->
`s.h.e.l.l.A` via `docs/patch_manifest_factory.py` (UTF-16 pool patch,
idx 128, -40 B). Audit suite all-pass: hashes, all table orderings 0
violations, sequential walks exact (strings/code/type_lists/class_data),
ann sets sorted (53), classdef topo clean, per-class/per-method semantic
diff vs pristine shows ONLY $2-removal + call-site + A-addition, A bodies
byte-identical to donor modulo the 2 constants, catch-type descs per
method unchanged. 55,116 B sha256 `cab1cee7…06c34c734b7d`. Emulator run
dispatched on merge — the moment of truth for the minimal-A hypothesis.

## Update 2026-12-19 (23): v1-signing ruled out; donor libexec generation mismatch found

Run 50519932234 (v1+v2 signing forced): identical SIGSEGV (pc 0x3c1ce).
Crash is invariant across dex variants, factory, assets (ours/donor) and
signing scheme. Inspection of donor repos (Tiagomc + anatiel205
youcine-builder decompiled tree) shows the binaries we borrowed from
Tiagomc `assets/ijm_lib/` (arm64 sha `512180fa…`, x86_64 `7ad636af…`) are
a DIFFERENT ijiami generation than the donor APK's real `lib/` binaries
(arm64 `5803f5c3…` 604,860 B; x86_64 shipped as `libexec_x86.so`
`bbfb4943…` 618,476 B inside the arm64 dir). DE libs differ likewise.
Swapped all libexec/libexecmain/DE libs (lib/ + assets/ijm_lib mirrors)
to the donor `lib/` generation and retesting on x86_64 emulator.

## Update 25 (2026-12-19, swarm): signed.bin exonerated; crash precedes asset verification

- Ours assets/signed.bin+af.bin are 16 B each (since PR #1 import); donors' are ~108-118 KB / 78-83 KB encrypted blobs (shared 32 B prefix between both YouCine builds). Donor signed/af contain no plaintext file hashes.
- Swarm emulator tests (x86_64): T1 full anatiel matched dat/ajm/signed/af+libexec -> SIGSEGV 0x4a62e; T3 full Tiagomc matched set incl. its libexec/DE -> SIGSEGV 0x391ce fault 0x0; T2 signed/af deleted -> 0x4a62e. Crash offset depends ONLY on libexec generation; assets/signed/af contents irrelevant => crash is before dat decryption/verification, likely cert/integrity binding or early native init deref.
- On-disk libexec is SecLLVM-encrypted (capstone hits cipher bytes); sections stripped. Donor control workflow (.github/workflows/donor-control.yml, TEMP) builds anatiel tree via its vendored apktool+uber debug sign and boots it on the same emulator: decisive test whether any fresh-signed ijiami repack can boot.
- Arm64 TCG run 50522298699 died at the 30m job cap (boot never finished). Retry needs timeout-minutes bump / arm runner.

## Update 26 (2026-12-19): v1-only signing exonerated for ijami build

Run 50534987146 (pure v1 signing): same SIGSEGV pc 0x4a62e, pid empty.
Signing scheme fully exonerated for the ijami repo build. PR1 tree
forensics: the original import (bd8b573, 1787 files) never contained
lib/ or assets/ijm_lib/, and signed.bin/af.bin were 16 B from day one —
the LokBox ijami originals were never in this repo; every libexec
generation tried is borrowed. The ijami build cannot be revived from
repo files alone.

## Update 27 (2026-12-19/20): creator NP build pivot; x86_64 blocker = missing libnpdcc.so

The untouched creator APK (via Dropbox, 83,783,198 B) is a DIFFERENT
build than the repo unpack: NP Dex2C-Pro packed, package
com.veylo.voreya v1.1.1 (5), LOKBOX, shell ProxyApplication, 79 MB
shell-only dex, lib/arm64-v8a only (incl. libnpdcc.so 3.8 MB), NP
loader assets per-ABI, v1 KEY0 cert CN=dpt. TEMP workflow
creator-control.yml (PR #59) strips META-INF, fresh-signs v1+v2, adds
x86_64/x86 NP loader libs for the emu variant. Runs 50598745482 /
50599156622: install OK, NP loader extracts + decrypts payload, PairIP
class defines — fresh signature TOLERATED through decryption on
x86_64. Blocker: UnsatisfiedLinkError dlopen libnpdcc.so not found
(creator ships npdcc arm64-only; the x86_64 NP loader lib830f... is a
different library, 146 exports vs npdcc 380).

Stub test (run 50599803095 / 50600234316): a gcc-built stub
libnpdcc.so (JNI_OnLoad only, proper SONAME) loads fine and advances
the failure exactly one step: No implementation found for
npdcc0.FancyKiller.registerNativesForClass(int, Class) during
com.pairip.application.Application <clinit>. The Dex2C runtime is
real code, not stub-able; ~21 arm-only app libs would also block
x86_64. A genuine x86_64 libnpdcc.so exists in the wild (e.g. inside
Deezer's NP-packed APK, NDK r22b) but is not obtainable from public
GitHub sources, and a foreign NP runtime likely carries another
app's method tables anyway.

## Update 28 (2026-12-20): arm64 CI emulator — all routes exhausted; device test is the path

Goal: boot the fresh-signed arm creator repack in CI. Every route
tested to failure:
- linux x86_64 runner + arm64 image (TCG): never boots in 60 min
  (runs 50528602020 donor / 50528620090 ours, pid empty).
- linux arm64 runner (ubuntu-24.04-arm): no writable /dev/kvm;
  sdkmanager: "Failed to find package 'emulator'" — Google ships NO
  linux-aarch64 emulator package (run 50601457992; system image
  exists, emulator binary does not).
- macOS arm64 runner (macos-latest, manual SDK install, manual AVD
  config, emulator 37.3.10): SDK+AVD+repack all succeed, then
  "qemu-system-aarch64-headless: failed to initialize HVF:
  HV_UNSUPPORTED" — GitHub macOS runners block Hypervisor.framework;
  -no-accel is ignored by emulator 37 on macOS arm64 (run 50609019420
  / 50609369398).
Conclusion: arm64 Android emulation is not available in GitHub
Actions. The definitive test for the fresh-signed NP arm repack is
the physical Spark 20C. Artifact: run 50599156622 ->
creator-repacked-apks -> creator-repacked.apk (arm64, fresh-signed).
Awaiting device result: opens/home vs force-close decides whether
NP tolerates re-signing on real hardware; if it boots, the NP
creator build replaces the dead ijami repo build as the base for
all mod work (ads/Downloads/Shorts/version policies were defined
against the ijami build and must be re-mapped onto NP classes).
