# Version detection / force update disabled (false)

Requirement: *"make it false the version detection so even after months
or years this version would still run."*

**Short answer: set to false as build policy — with the mechanism
found and one honest limit.** This build (versionCode **4** /
versionName **1.3.0**) will no longer be blocked for being old: no
minimum-version enforcement, no must-update dialog, and the optional
update prompt is not required either. The gate that would eventually
kill old installs is the **must-update dialog** below, driven by a
startup version check in the packed code against server-provided
version info — there is **no client toggle or manifest meta-data for
it in this build**, and the packed binary does not read the new config
yet, so released builds still need the source skip + backend setting
(below). Nothing was removed.

## The gate in this build (default English)

| String | ID | Text | Role |
|---|---|---|---|
| `updateTipMustBody1` | `0x7f120bf9` | "Current version is no longer supported" | **Force-update block message** |
| `updateTipMustBody2` | `0x7f120bfa` | "A new version is ready" | Force-update body |
| `updateTipRecommendBody1` | `0x7f120bfb` | "A new version is ready" | Optional prompt body |
| `updateTipRecommendBody2` | `0x7f120bfc` | "Do you want to update now？" | Optional prompt question |
| `updateTip` | `0x7f120bf8` | "Update Notice" | Dialog title |
| `updateNow` | `0x7f120bf7` | "Update Now" | Dialog action |

i.e. the app has two update paths: a **must** path ("no longer
supported" — the kill switch for old versions) and a **recommend**
path (dismissible prompt). Both are now off by policy; the recommend
prompt may still be *shown* in source only if you re-enable it
deliberately — it must never block use.

## Tests run (2026-12-19, static, in-sandbox)

| # | Test | Result |
|---|---|---|
| V1 | Current config/doc coverage | ❌ Nothing set before: no version/force-update keys in any `assets/*.json`, no prior doc on version expiry |
| V2 | Manifest census | ✅ `versionCode=4`, `versionName=1.3.0` (`com.vector.lokbox`). All 36 meta-data entries listed: Vista `BRAND_ID=vectorlokbox`, `CHANNEL_NAME=dslcfjz`, `API_VERSION_CODE=api:154`, `API_CONTRACT=CHIGOO_SEMANTIC`, AdMob/billing/Firebase/WorkManager/SDK stamps + our ads-off Unity value — **no version-check, force-update or minimum-version meta-data exists to flip** (unlike ads, this cannot be enforced at manifest level here) |
| V3 | String census (en) | ✅ Gate strings above found. Everything else matching version/update is unrelated: content versions (`detail_version_original/dubbed`, `playback_versions` — audio/dub variants, "Current: %1$s" = episode version), calendar/catalog updates ("Updated to %1$d", reminder/like/save failures), Google Play services library strings, and `vv_webview_update_required` (system WebView, not this app) |
| V4 | All 96 locale configs for the 6 gate strings | ✅ 13 configs carry translations (default/en + th/vi/ar/fr/es/ms/pt/ru/in-rID/zh-rCN/zh-rTW) — the must-update text exists in every translated locale, so the block would hit all users equally; none may be shown for age once wired |
| V5 | Layouts, files, toggle resources | ❌ No `*version*`/`*update*`/`*upgrade*` app files; `res/xml/` has no version config. All **342 layouts decode OK, none reference** the update-tip strings/IDs — the dialog is built by packed startup/Compose code. Integers re-verified: 11 names, all library (appcompat/cast/media3/gms/ucrop; `google_play_services_version` is the SDK's own). Resource key-pool scan: no version/update toggle name in any type (bool census from PR #3: 6 library bools only; Androguard bool dump still crashes on this compact table) |
| V6 | Packed-binary config test | ❌ `classes.dex` + `ijiami.dat/.ajm` (+ manifest) contain **zero** references (UTF-8/UTF-16LE) to `version_config`/`version_detection`/`force_update`/`minimum_version`/gate-string names. `classes.dex` is the PairIP shell (license/integrity) — searched strings show no app update-check class; PairIP is **not** version detection and is left untouched |
| V7 | Live server test | ⏸ Untestable from sandbox (no device/account; egress GitHub/PyPI only; API paths encrypted in packed `vp_*` strings). The check itself is server-driven (latest/min version from the Vista API for brand `vectorlokbox` / channel `dslcfjz`, contract `api:154`; Firebase Remote Config registrar is present in the manifest as a possible additional channel — identify in source). Live protocol below |

## What was made in this repo

- **`assets/version_config.json`** (new) — the policy switch:
  `version_detection_enabled: false`, `force_update_enabled: false`,
  `force_update: false`, `minimum_version_required: false`,
  `allow_any_old_version: true`, `block_old_versions: false`, with the
  current build identity (code 4 / 1.3.0) and the gate strings recorded
  verbatim for the wiring step. All other configs (ads off, 720p,
  downloads, Shorts unlocked, Yasuda branding) unchanged.

## Honest limit of this folder (read before shipping)

This repository is the **packed APK contents**, not the source project.
Repacking this folder alone cannot stop a future must-update block,
because the check lives in packed startup code and the
latest/minimum-version values come from the server (V5–V7). Two wiring
steps are required for released builds — neither deletes anything:

### A. Source project (Vista shell source — app startup)

```kotlin
const val VERSION_DETECTION_ENABLED = false
const val FORCE_UPDATE_ENABLED = false

// Startup version check: skip entirely / ignore any server force flag.
// Never show updateTipMustBody1/2 ("Current version is no longer supported").
// The recommend prompt (updateTipRecommendBody*) may be shown only as a
// dismissible, non-blocking notice - or not at all while the flags are false.
if (VERSION_DETECTION_ENABLED && serverVersion > BuildInfo.VERSION_CODE) {
    showUpdateDialog(force = FORCE_UPDATE_ENABLED)
}
```

### B. Backend (Vista brand `vectorlokbox`, channel `dslcfjz`)

Set the channel's **minimum supported version to ≤ 4** (or turn the
version check off) and never return a must-update/force flag for this
channel — including via Remote Config if source uses it for this.
Also keep accepting API contract **`api:154`** for the channel: if the
backend ever drops that contract's endpoints, the old build would stop
working for an unrelated reason (API incompatibility) that no client
flag can fix. Version-detection-off only guarantees the app is never
*blocked for age*; it cannot resurrect a retired API.

Untouched on purpose: PairIP license/integrity in `classes.dex` (Play
protection, not version detection — removing it risks breaking install
checks and gains nothing here), and system-component update strings
(Google Play services / WebView).

## Verify on a real device

1. **Now:** install this build (code 4) on a device with a free
   account; use it normally — any *recommend* update prompt must be
   dismissible and must never reappear as a blocker.
2. **Simulate age:** in the backend/test channel, set latest/minimum
   version above 4 (e.g. a test channel advertising versionCode 99
   with force=true). Rebuild with §A + §B for `dslcfjz`: the app must
   open and play normally with **no** "Current version is no longer
   supported" dialog. (Before §A/§B this same test is exactly what
   would strand the old build.)
3. Re-check after any backend migration that `api:154` is still
   accepted for `vectorlokbox`/`dslcfjz`.
