# Fix: generic "App not installed" after the compatibility fix

Follow-up to `docs/apk-split-compatibility-fix.md`. After neutralising
the Play base-split requirements, installing the repacked APK failed
with the generic Android message **"App not installed."** (no reason
shown). Two repack defects found by reproducing the workflow zip locally:

## Cause 1 — `resources.arsc` deflated (primary)

The workflow's plain `zip -r` **deflates** `resources.arsc`
(verified locally: compress_type 8, 4,564,548 → 782,264 bytes).
Android's installer/PackageManager expects `resources.arsc` **stored
uncompressed** (then zipaligned) so it can mmap it — the original
Play APK does this aapt2-style. aapt2/apksigner accept a deflated
`.arsc`, but installation fails generically on device.

Fix: `.github/scripts/repack_store_arsc.py` rewrites the repacked zip
preserving entry order/metadata, storing `.arsc`/`.so` uncompressed
and deflating the rest. Verified locally: same 1,790 entries,
`testzip` clean, `resources.arsc` type 8 → **0 (stored)**, size
27.5 MB → 31.2 MB (original source zip was 31,230,200 bytes).
The workflow runs it between repack and zipalign, then prints the
entry's compress_type to the log.

## Cause 2 — fresh signing key every CI run

The workflow generated a new debug keystore per run, so each artifact
has a different signature: installing a newer artifact over an older
repack (or over the Play original) fails as an incompatible update.
Fix: stable signing from repository secrets when configured:

- `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEY_ALIAS`,
  `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_PASSWORD`
- If unset, the job falls back to an ephemeral debug key and emits a
  warning annotation saying so. Either way it now emits a
  `::notice` annotation with the artifact's signing-certificate
  SHA-256 fingerprint (visible under the run's Annotations) so
  signatures can be compared across runs.

One-time setup (on your own machine with a JDK, keep the `.keystore`
file backed up — losing it means one uninstall/reinstall cycle):

```bash
keytool -genkeypair -v -keystore lokbox-release.keystore -alias lokbox \
  -keyalg RSA -keysize 2048 -validity 10000 \
  -storepass YOUR_STORE_PASSWORD -keypass YOUR_KEY_PASSWORD \
  -dname "CN=LokBox,O=LokBox,C=PH"
base64 -w0 lokbox-release.keystore > lokbox-release.keystore.b64
```

Then in GitHub: repo **Settings → Secrets and variables → Actions →
New repository secret** ×4 (`ANDROID_KEYSTORE_BASE64` = the `.b64`
contents, plus alias/passwords). Never commit the keystore or passwords.

## Install steps now

1. **Uninstall** any existing LokBox on the phone (Play original or a
   previous CI artifact) — different signatures cannot update in place.
2. Download `LokBox-APK-repacked` from the newest workflow run and
   install it fresh.
3. After Cause 1 + (optionally) the stable key from Cause 2, later
   artifacts install as normal updates.

Still failing after a clean uninstall? Note the phone model + Android
version and whether the install was by file manager or `adb install`
(adb prints a precise `INSTALL_FAILED_*` reason) — we cannot run a
device from the sandbox, so that detail pinpoints any remaining cause.
