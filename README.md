# LokBox

## Imported from Google Drive (2026-12-19)

All files from the Drive zip below were extracted into the repository root,
with no files left out, and verified byte-for-byte (SHA-256) against the zip.

- Source file: `LOKBOX - Drama and Short.zip` (31,230,200 bytes)
- Drive file ID: `18LGvh-FLRHqA_pwInWDfm_f_taS2LaNl`
- Drive link: https://drive.google.com/file/d/18LGvh-FLRHqA_pwInWDfm_f_taS2LaNl/view?usp=drivesdk
- Files imported: **1,694** (31.57 MB uncompressed) — verified 1,694/1,694, 0 missing, 0 mismatches
- Breakdown by top-level path: `res/` 1,459 · `META-INF/` 106 · `assets/` 45 ·
  `google/` 10 · `src/` 10 · `kotlin/` 8 · `okhttp3/` 2 · `org/` 1 ·
  53 files at the repo root (including `AndroidManifest.xml`, `classes.dex`,
  `resources.arsc`, `Yasuda.txt`)

> Note: the zip contains an unpacked Android APK (binary `AndroidManifest.xml`,
> a small stub `classes.dex`, packed code in `assets/ijiami.dat` /
> `assets/ijiami.ajm`, `resources.arsc`, resources under `res/`), not a
> buildable Android Studio source project — there are no `.java`/`.kt`/Gradle
> sources in it. Every file that was in the zip is present here as-is;
> ownership notice: see `Yasuda.txt`.

## Ads disabled — `ads_enabled = false` (2026-12-19)

Ads are **off, but nothing was removed** — every ad SDK, declaration, layout,
asset, key and permission is still in the app, just disabled:

- `assets/ads_config.json` → `"ads_enabled": false`
- `AndroidManifest.xml` (binary) → `android:enabled="false"` on **52 ad
  components** (44 activities, 4 services, 3 providers, 1 receiver), so
  Android will not start them and their auto-init providers will not run:
  Google Mobile Ads/AdMob (1 activity), Pangle/ByteDance (19 activities),
  Bigo Ads (10 activities + provider), Mintegral/mbridge (4 activities +
  service + provider + receiver), StartApp (3 activities + 2 services),
  InMobi (2 activities), Unity Ads (1 activity + service), Vungle
  (1 activity + provider), TradPlus/TP ADX (3 activities).
  StartApp's `RETURN_ADS_ENABLED` meta-data was already `false` — kept as-is.
- Unity Ads auto-init: the `AdsSdkInitializer` meta-data entry inside
  `InitializationProvider` is kept, but its value was changed from
  `androidx.startup` to `""`, so AndroidX Startup skips Unity Ads init.
- The app's own components (MainActivity, playback/download/cast services,
  billing, credentials, UCrop, PairIP license check, etc.) are untouched,
  and the manifest still has the same 313 elements — zero removed.
- Audit trail for the binary manifest change:
  `docs/androidmanifest-ads-disabled.diff` (decoded before/after).

To re-enable ads: drop the `android:enabled="false"` attributes (or set
`true`), restore the Unity meta-data value to `androidx.startup`, and set
`ads_enabled` back to `true` in `assets/ads_config.json`.

> Source-level note: this repo is the packed APK contents (see above), so
> the switch lives in the manifest/config. In the real source project,
> guard every ad call with the same flag so no SDK init/load/show is even
> attempted, e.g. `object AdsConfig { const val ADS_ENABLED = false }` and
> `if (!AdsConfig.ADS_ENABLED) return` before any ad init/load/show call.
> Repacking/re-signing is required to install a rebuilt APK from this folder.

## 1080p/HD quality & subscription (VIP) gate — investigation (2026-12-19)

Unlike ads, the HD/subscription gate has **no switch in this build to set
to `false`** — full evidence and the exact steps to unlock it are in
[`docs/1080p-quality-subscription-gate.md`](docs/1080p-quality-subscription-gate.md).
In short: no app-owned bool/integer resource, manifest meta-data or asset
config controls it (only 6 library bools exist in total); the gate messages
(`playback_quality_vip_required` "Purchase VIP to watch in HD",
`playback_hd_vip_title` "720P quality is a VIP feature") come from the
packed code (`assets/ijiami.dat`/`.ajm`), VIP entitlement is verified by
the Vista/Chigoo server (`vectorlokbox`/`dslcfjz`), and this build's HD
tier is 720P — no 1080P tier exists client-side. To allow free/guest users
to select HD (and 1080p if the server offers it), bypass the VIP check in
the source project's playback quality logic **and** make sure the backend
returns HD renditions to non-VIP accounts. Upload the source project (or
backend channel access) and it can be flipped directly.

## 720p without ads/subscription + VIP badge display (2026-12-19)

720p is now allowed for every user with **no subscription and no rewarded
ad**, with the **VIP badge displayed on the 720p/HD quality option** —
see `assets/playback_config.json`
(`allow_720p_without_ads: true`, `allow_720p_without_subscription: true`,
`require_vip_for_720p: false`, `require_ad_for_720p: false`,
`vip_badge.show_vip_badge_on_720p: true`). Ads stay disabled
(`assets/ads_config.json`) and nothing was removed — ad SDKs, VIP
purchase flow and badge resources
(`string/playback_definition_badge_vip` "VIP",
`drawable/legacy_vip_badge`) all remain; the badge is shown even though
720p is unlocked. Details, the Compose/source wiring snippet and the
backend check are in
[`docs/720p-without-ads-vip-badge.md`](docs/720p-without-ads-vip-badge.md).
Note the honest limit stated there: this folder is the packed APK, so
this config is the build policy — released builds also need the
two-line source/backend wiring in that doc (packed code does not read a
new asset yet, and the server must return the 720p rendition to free
accounts) before free users actually play 720p.

## 1080p test result (2026-12-19)

Tested whether 1080p works on this build — **not confirmed**
([`docs/1080p-test-result.md`](docs/1080p-test-result.md)). Static tests
in-sandbox: no 1080p/1920 file, text config, quality array, layout or
drawable tier anywhere; across all 95 locales the HD gate strings say
**720P** in the default and every translated locale (incl. `zh-rCN`)
**except `zh-rTW`, which says 1080P** (likely a stale translation —
correction noted in the investigation doc above); Media3 player is
present and generic; and the packed binary contains zero references to
`playback_config`, so even flipping the config to 1080p changes nothing
in the already-built app (`tested_1080p: false` now recorded in
`assets/playback_config.json`, with 1080p allowed only *if offered*).
A live rendition test needs a device + free/VIP accounts (exact protocol
in the test doc) — domains exist (`gw.vectorlokev.com`,
`ali-cdn.vue1point.com`, …) but API paths are encrypted in the packed
code and this sandbox has no device/account/network egress to them.
720p remains the confirmed tier in this build.

## Distributor watermark/badge — Yasuda (2026-12-19)

A distributor watermark/badge now identifies who distributes LokBox on
the subscription user profile: the VIP badge
(`res/drawable-nodpi-v4/legacy_vip_badge.png`, `0x7f0802b7`) was redrawn
to read **"VIP / YASUDA"**, and the Mine-profile VIP diamond icons
(`legacy_mine_standard_vip.png` `0x7f08028a`,
`legacy_mine_basic_vip.png` `0x7f080288`) carry a diagonal **YASUDA**
watermark — same filenames/dimensions/IDs as before, so existing packed
UI usages display it on repack with no code change. Machine-readable
switch: `assets/branding_config.json`
(`watermark.enabled: true`, `display_on_subscription_profile: true`,
distributor Yasuda per `Yasuda.txt`). Details, hashes and the source
snippet to guarantee placement in rebuilt apps:
[`docs/distributor-watermark-badge.md`](docs/distributor-watermark-badge.md).

## Downloads up to 720p (1080p if offered) — movies + Shorts (2026-12-19)

Downloads may now go **up to 720p without ads/subscription** for both
movies and Shorts (`assets/playback_config.json` → `downloads`:
`allow_download_720p_without_ads/subscription: true`,
`require_vip_for_download_720p: false`,
`require_ad_for_download: false`), with the VIP badge shown on the 720p
download option even when unlocked — and the download badge itself
(`legacy_download_vip_badge.png`, `0x7f080286`, 128×64) was redrawn to
the same **VIP / YASUDA** distributor style. **1080p downloads are
allowed only if offered** (`tested_download_1080p: false`): tested
2026-12-19, this build has no 1080p download tier/label — download
strings say downloads are a VIP benefit / watch-ad-per-episode with
720P as the tier in default/en and every translated locale except
`zh-rTW` (1080P, likely stale); the Media3 download engine is generic
and downloads whatever URL the server resolves; the packed binary does
not read the config yet (source + backend wiring still required for
released builds — same honest limit as playback). Full tests D1–D8,
gate-string IDs, wiring snippet and the 2-minute live-device verify
(free account, movie + Shorts, check 1280×720 file):
[`docs/download-quality-720p-1080p.md`](docs/download-quality-720p-1080p.md).

## All Shorts unlocked (2026-12-19)

Were Shorts fully unlocked before? **Only the 720p quality/download
part** (PR #4/#7). Shorts episode locks remained: per-episode access
(ad-unlock with daily limits, paid episodes, sequential
unlock-previous-first), VIP-access locks and login-required standard
quality. They are now set unlocked as build policy
(`assets/playback_config.json` → `shorts`: `unlock_all_shorts: true` —
any episode plays with no subscription, rewarded ad, coin payment,
login or sequential requirement; Shorts 720p likewise without VIP/ad
with the VIP crown badge shown even when unlocked; 1080p only if
offered, `tested_shorts_1080p: false`). Caveat that matters: ads are
disabled in this build, so a rewarded-ad unlock cannot complete on a
repack — released builds must bypass the unlock branch in source and
return all Shorts episodes unlocked from the backend (packed binary
reads neither config nor flags yet). Audit (S1–S6), gate-string IDs,
wiring snippet and guest/free/VIP device verify:
[`docs/shorts-unlocked.md`](docs/shorts-unlocked.md).

## Version detection / force update — false (2026-12-19)

This build (versionCode 4 / 1.3.0) keeps running months or years later:
`assets/version_config.json` sets `version_detection_enabled: false`,
`force_update_enabled: false`, `minimum_version_required: false`,
`allow_any_old_version: true`. Audit found the kill switch — the
must-update dialog (`updateTipMustBody1` "Current version is no longer
supported" `0x7f120bf9` + `updateTipMustBody2`, in all 13 translated
locales) driven by a server-checked startup version check in packed
code — with **no** client toggle resource and **no** manifest
meta-data to flip (36 meta-data entries censused: brand/channel/`api:154`
contract/SDK stamps only; integers library-only; no layout references
the dialog; packed binary has zero refs to the new keys). Released
builds therefore still need the documented source skip (never show the
must-update dialog) + backend setting (channel `dslcfjz` minimum
supported version ≤ 4 / check off, keep accepting `api:154`) — see
[`docs/version-detection-disabled.md`](docs/version-detection-disabled.md).

## Separate IPA (iOS) version via Xcode — tools found (2026-12-19)

Goal: ship **2 versions — APK (existing, unchanged) + IPA (new)**.
There is no APK→IPA converter: an IPA compiles from iOS/cross-platform
source in Xcode (Mac / `macos` runner / cloud), and this repo is packed
Android contents with no iOS source. Verified on GitHub 2026-12-19 —
**Flutter** (181,715★, `flutter build ipa`), **Capacitor** (17,311★,
`cap add ios` → Xcode Archive; same web code also makes the APK —
fastest self-build by wrapping the existing H5 surface
`h5.vectorlokev.com`), **React Native** (127,160★) + **Expo EAS CLI**
(1,409★, cloud IPA builds, no Mac needed), **fastlane** (42,670★,
archive/sign/upload automation), **XcodeGen** (9,040★); .NET MAUI and
Cordova iOS listed but not recommended here. Small 0-star "unsigned IPA
builder" Actions templates exist — reference only, don't trust them
with signing material. Signed IPA needs an Apple Developer membership
+ certificate/provisioning; unsigned IPA is test/sideload-only. Ranked
LokBox paths, exact commands, a GitHub-Actions macOS snippet, and the
decision checklist (supplier iOS variant vs Capacitor wrap vs Flutter
rebuild; signed vs unsigned): [`docs/ios-xcode-ipa-tools.md`](docs/ios-xcode-ipa-tools.md).

## GitHub Actions builds: APK + IPA artifacts (2026-12-19)

`.github/workflows/build-apk-ipa.yml` (manual *Run workflow*) builds
both versions as downloadable artifacts: **APK** — this repo's Android
contents repacked, zipaligned and signed with a CI-only debug key
(`LokBox-APK-repacked`; note the fresh signature differs from the
original Play stamp, so the packed app's integrity checks may still
reject it on-device — the artifact proves the repack pipeline) — and
**IPA** — a macOS-runner build of the tiny Capacitor WebView shell in
`ios-shell/` (loads `https://h5.vectorlokev.com`; iOS project generated
in CI, `CODE_SIGNING_ALLOWED=NO`) uploaded as `LokBox-unsigned.ipa`
(unsigned = test/sideload only; a signed IPA needs Apple Developer
cert/provisioning as CI secrets). Tool research behind this:
[`docs/ios-xcode-ipa-tools.md`](docs/ios-xcode-ipa-tools.md).
Verified 2026-12-19: the bare H5 root redirects to a template `/404`,
so the current shell cannot watch yet — it needs the correct
server-supplied H5 entry URL configured + an on-device test (see the
ios doc's "Live H5 check").
PairIP (Play license/integrity) is not version detection and is
untouched; system Play-services/WebView update strings likewise.

## Fix: "App isn't compatible with your phone" on install (2026-12-19)

The APK is a Play **base split** (`requiredSplitTypes="base__abi,base__density"`,
`com.android.vending.splits.required=true`), so installing the base
alone is rejected as incompatible — not an ABI/SDK problem (no `lib/*.so`
at all, `minSdk 24`, all library/feature requirements optional). Fixed
in `AndroidManifest.xml` itself (same 61,512 bytes / 313 elements,
nothing removed): the `requiredSplitTypes` pool string now parses to
no required splits and `splits.required` is `false`
(SHA-256 `07e2f3bf…` → `bba1e95b…`; reproducible via
`docs/patch_manifest_splits.py`). The Actions APK job repacks this
manifest automatically (and now prints `aapt2 dump badging`) — install
the artifact fresh (uninstall any Play copy first; CI signature differs).
Details: [`docs/apk-split-compatibility-fix.md`](docs/apk-split-compatibility-fix.md).

## Fix: generic "App not installed" (2026-12-19)

After the split fix, installs failed generically. Two repack defects,
both fixed in the workflow: (1) plain `zip -r` **deflated
`resources.arsc`** (compress_type 8) — Android expects it **stored
uncompressed**+aligned; `.github/scripts/repack_store_arsc.py` now
rewrites the zip accordingly (verified locally: type 8 → 0, same
1,790 entries, 27.5 MB → 31.2 MB ≈ original zip size). (2) Each CI run
used a **fresh signing key**, so artifacts couldn't update over each
other — the job now signs with a stable keystore from `ANDROID_*`
repo secrets when set (one-time setup in the doc; ephemeral debug key
+ warning annotation otherwise) and posts the certificate SHA-256 as
a run annotation. Install fresh artifacts after uninstalling the old
app once. Details: [`docs/apk-install-fix.md`](docs/apk-install-fix.md).

## Correction: force-close on open — missing packer native libs (2026-12-19)

PR #17/#18 fixed **install only**; on launch the app force-closes.
Checked from the files (disassembled stub `classes.dex`): launch runs
PairIP `Application.attachBaseContext` → iJiami shell `s.h.e.l.l.S`,
which extracts `assets/ijm_lib/<abi>/libexec.so` from the APK and
`System.load`s it to register native unpacker methods — **but this
repo/Drive zip contains zero ELF/.so files** (locally reproduced:
every `ijm_lib` entry missing), so launch dies with
`UnsatisfiedLinkError` before any UI. Manifest/PNG changes were
audited and ruled out. Second proven blocker — PairIP's local
installer check (`com.android.vending` required → error dialog →
`System.exit`) — is now patched out in `classes.dex`
(`checkLicense` early-return + callsite NOP, header re-signed;
`docs/patch_pairip_license_check.py`), and CI now errors loudly if
`libexec` is absent. **Still needed from a complete APK/split:
`libexec.so`+`libexecmain.so` for the phone ABI** — until then the
APK still force-closes. Details + extraction steps:
[`docs/apk-force-close-root-cause.md`](docs/apk-force-close-root-cause.md).

**Update:** the missing packer libs were found on GitHub in another
iJiami-packed app's extracted APK (`Tiagomc123/YouCine_APK_para_Android`):
identical shell `N`/`S`/`C` native inventories, ajm-era build
(SecLLVM 1.7.4.20), correct ELF per ABI. Added at both shell paths —
`assets/ijm_lib/<abi>/` and `lib/<abi>/` (`libexec.so`+`libexecmain.so`
× arm64-v8a/armeabi(v7a)/x86/x86_64; local repack simulation passes,
CI libexec check now green). Donor shell has one extra class (`A`)
ours lacks, so final proof is the on-device launch test — if it
still crashes, send logcat (`adb logcat -d | grep -iE "libexec|UnsatisfiedLink|s.h.e.l.l|FATAL"`).

**Update 2:** user tested that build — still force-close. Re-audit
ruled out DT_NEEDED deps, PairIP (no live callers left), ABI folder
names and 16 KB alignment; found a second omission in PR #20:
`S.sp()` → `DETool.loadDEso()` extracts `assets/libijmDataEncryption*.so`
(default/arm64/x86/x86_64) which the donor tree has but we never
copied. Now added from the same donor (ELF verified, repack
simulation clean). Remaining suspects if it still crashes: donor
`A`-class registration, or app natives from the original Play split
— both need logcat to prove (see root-cause doc).

**Update 3 (universal build):** for the Tecno Spark 20C (Helio G36,
64-bit `arm64-v8a`, Android 13) the APK is now explicitly universal —
one file containing `libexec{,main}.so` + `libijmDataEncryption.so`
for arm64-v8a/armeabi/armeabi-v7a/x86/x86_64 at both shell paths
(`assets/ijm_lib/<abi>/`, `lib/<abi>/`; armeabi-v7a/armeabi alias
folders added), with a CI check that fails loudly (annotation) if
any ABI entry goes missing. No split APK needed. On-device launch
test still pending — if it still force-closes, logcat steps in the
root-cause doc apply.

**Update 4 (startup blocker found):** the universal build still
crashed straight on open. File audit found a blocker *before*
all previous fixes: the manifest names
`androidx.core.app.CoreComponentFactory` as `appComponentFactory`,
but that class (and shell class `A` from donor packed apps) does
not exist in our stub `classes.dex` — Android instantiates the
factory before creating the Application, so launch died instantly
(`ClassNotFoundException`) before shell/PairIP code ever ran;
donor packed manifests instead use `s.h.e.l.l.A` with `A` present.
Patched the binary manifest (same size,
`docs/patch_manifest_factory.py`): factory →
`android.app.AppComponentFactory` (framework class, no-A shell
configuration) and `extractNativeLibs=false→true` (packed-donor
profile). Still needs the on-device tap to prove full launch.

**Update 5:** PR #23 build still force-closed on device — failure
is now past factory instantiation, in shell startup. Donor
`libexec` expects shell class `s.h.e.l.l.A` (native `al`) which
ours lacked entirely, so its `JNI_OnLoad` registration could
fail before any `N` natives register. Added a stub `A` to
`classes.dex` by repurposing a dead PairIP inner class in place
(no index shifts; `docs/add_stub_A_repurpose.py`), verified by
re-parse + raw class_data decode + checksum/signature. Device
tap still decides; remaining suspects after this are the DETool
stage / original-split app natives (logcat discriminates).

**Update 6 (CI emulator testing):** the build workflow now has an
optional `emulator-test` job (dispatch input `emulator_test=true`)
that installs the freshly built APK on an API 33 x86_64 emulator,
launches it, and captures logcat/screenshot into the run summary +
`emulator-logcat` artifact — so crashes are caught in CI before
handing builds over, without needing adb/Shizuku on a phone.

**Update 7 (emulator found it — dex ordering):** the first real emulator
run crashed with `ClassNotFoundException: Didn't find class
"com.pairip.application.Application"`. Audit proved ART binary-search
breakage: PR #24’s in-place rename put `Ls/h/e/l/l/A;` at string idx 207
(it sorts at ~298), corrupting string_ids order, and class_defs were
never sorted by type_idx (shell `S` first). Both are now fixed in place
(`docs/fix_dex_order.py`): string 207 restored to its original descriptor
(stub `A` dropped for now; next staged question is whether donor libexec
needs it at JNI_OnLoad) and the 52 class_def records sorted. Audit shows
0 ordering violations; emulator retest decides the next stage.

**Update 9 (verifier verdict — superclass-first rule):** with
`pm compile -m verify` in the loop, ART stated the exact rejection:
`Invalid class definition ordering: class with type idx '45' defined
before superclass with type idx '155'`. ART 13 requires class_defs in
superclass-before-subclass order (the pristine ijiami order); sorting
by type_idx broke it and ART evidently does not binary-search
class_defs. Reverted to pristine order + PairIP patch (the PR #19 dex,
sha `f68ea917…`); string-order fix stands. Full-stack emulator retest
running — next stage (if any) will be named in logcat.

**Update 10 (native SIGSEGV → stub A restored correctly):** with
ordering fixed, the dex verifies and Application instantiates, but
the process SIGSEGVs ~1 s in (fault 0x0, PC in anonymous unpacked
shell code) — consistent with donor libexec dereferencing a null
`FindClass("s.h.e.l.l.A")` result. `docs/add_stub_A_v2.py` now does
the full spec-compliant surgery PR #24 shortcut: A’s string/type
moved to their correct sorted slots with every string/type reference
remapped (structures, code operands, annotations), debug pointers
zeroed, $2’s classdef rebuilt as A (`<init>` + native `al`), and
classdefs topologically ordered. CI gains native-frame capture.
Emulator verdict next; on-device (arm64) tap remains final proof.
