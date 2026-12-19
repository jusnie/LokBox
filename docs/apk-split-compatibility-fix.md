# Fix: "App isn't compatible with your phone" (Play base-split APK)

Symptom (user screenshot, 2026-12-19): Android installer shows
*LOKBOX - Drama and Short — "App not installed as app isn't compatible
with your phone"* when installing the repacked APK.

## Cause (from the files)

This build is a **Play base split APK**, not a standalone universal APK:

- `<manifest android:requiredSplitTypes="base__abi,base__density">`
- meta-data `com.android.vending.splits.required = true`
- meta-data `com.android.vending.splits` → `@7F150009` (`res/xml/splits0.xml`),
  `com.android.vending.derived.apk.id = 3`, Play stamp meta-data present.

Installing the base split alone (the only APK in the source zip) makes
PackageInstaller reject it: the required ABI/density config splits are
missing. Ruled out by inspection: **no `lib/` and no `.so` files exist**
(packed dex in `assets/ijiami.dat/.ajm`, `extractNativeLibs="false"`),
all `<uses-library>`/`<uses-feature>` entries are `required="false"`,
and `minSdkVersion=24` — so this is not a native-code/ABI or SDK mismatch.

## Fix applied to `AndroidManifest.xml` (nothing removed)

Same-size binary patch (61,512 bytes before/after, 313 elements
before/after — reproducible via `docs/patch_manifest_splits.py`):

| Patch | Before | After |
|---|---|---|
| String-pool value of `android:requiredSplitTypes` (index 156) | `base__abi,base__density` | `,,,,,,,,,,,,,,,,,,,,,,,` (23 commas → splits into empty entries = no required splits) |
| meta-data `com.android.vending.splits.required` typed boolean | `true` (`0xFFFFFFFF`) | `false` (`0`) |

SHA-256: `07e2f3bf…3e83` (ads-patched) → `bba1e95b…66cf`.
Decoded verification: manifest tag now shows the commas value, the
meta-data decodes as `android:value="false"`, element count unchanged.
The `splits` resource, stamp and derived-id meta-data are left in place
(informational only once splits are no longer required).

## Rebuild / verify

The Actions APK job repacks from these repo files, so the patched
manifest ships in the artifact automatically; the job also now prints
`aapt2 dump badging` for the signed APK. After this change, dispatch
**Build APK + IPA** (or use the run linked in the PR) and install
`LokBox-APK-repacked` fresh (uninstall any Play-installed copy first —
the CI debug signature differs from the Play stamp, so an *update*
over a Play install would still be rejected on signature grounds; a
fresh install is the supported path here).

## Limits (unchanged)

- Install-compatibility fix only: runtime behaviour of the packed code
  (PairIP license/integrity, server entitlement) is untouched, as with
  the ads-off repack (PR #2).
- The IPA side is unchanged by this fix (same shell/H5-entry caveat as
  in `docs/ios-xcode-ipa-tools.md`).
