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
