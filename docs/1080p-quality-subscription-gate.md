# 1080p / HD quality & the subscription (VIP) gate — investigation

Question: can 1080p quality be unlocked on this build by disabling /
setting `false` the subscription requirement, the way ads were disabled?

**Short answer: not from this repository alone.** Unlike ads (which could be
switched off at the AndroidManifest component level), there is **no
client-side toggle for the VIP/HD gate anywhere in this build** — no bool or
integer resource, no manifest meta-data, no asset/text config. The gate
lives in the packed app code and the VIP entitlement is verified by the
Vista/Chigoo backend. Unlocking HD/1080p requires changing the real source
project and/or the backend channel settings (details below). Nothing in
this repo was flipped, because any flag added here would never be read by
the packed app — it would be a placebo.

> **Correction (1080p test, 2026-12-19):** an exhaustive all-locale retest
> (`docs/1080p-test-result.md`) found one locale this investigation missed:
> `zh-rTW` versions of the §1 HD strings say **1080P**, while the default
> and every other translated locale (including `zh-rCN`) say 720P. That
> does not change the conclusion above — it is dialog text in a single
> (likely stale) translation, with no 1080p tier/label resource and no
> client toggle — but "no 1080p text client-side" should read "no 1080p
> text except `zh-rTW`". 1080p remains **tested: not confirmed**.

This document records the evidence in this exact build (`com.vector.lokbox`,
v1.3.0, Vista brand `vectorlokbox`, channel `dslcfjz`, `api:154`,
`CHIGOO_SEMANTIC` — see manifest meta-data / `assets/vista-build-source.json`).

## 1. What the gate looks like in this build

All of the following are string resources (default English values decoded
from `resources.arsc`); they are the user-facing messages of the gate, i.e.
the packed playback/shorts code shows them instead of playing HD:

| Resource | ID | Text |
|---|---|---|
| `playback_quality_vip_required` | `0x7f120748` | "Purchase VIP to watch in HD." |
| `shorts_quality_vip_required` | `0x7f120a4a` | "Purchase VIP to watch in HD." |
| `playback_hd_vip_title` | `0x7f120733` | "720P quality is a VIP feature" |
| `playback_hd_guest_message` | `0x7f12072e` | "Activate VIP and enjoy 720P rights immediately" |
| `playback_hd_reward_message` | `0x7f120731` | "Watch a 30-second ad to try this episode in 720P for free." |
| `playback_quality_login_required` | `0x7f120747` | "Sign in to watch in standard quality." |
| `playback_definition_badge_vip` | `0x7f12070d` | "VIP" (badge on the HD definition) |

So in this build the gated tier the UI talks about is **720P HD for VIP
members** (non-VIP/guest = "standard quality"), for both normal playback
and Shorts. No `1080P` quality label/tier resource exists in the client at
all — whether a 1080p rendition even exists depends entirely on what the
server returns per episode (see §3).

## 2. Searches performed — no editable toggle exists in this repo

- **Bool resources (`resources.arsc`): only 6 in the whole app, all library
  defaults** — `abc_action_bar_embed_tabs`,
  `abc_config_actionMenuItemAllCaps`, `enable_system_alarm_service_default`,
  `enable_system_foreground_service_default`,
  `enable_system_job_service_default`, `workmanager_test_configuration`.
  There is no app-owned bool such as `vip_required_for_hd`.
- **Integer resources: only 11, all library** (appcompat durations,
  ExoPlayer button opacity, `google_play_services_version`, UCrop timing,
  …). No max-free-quality integer.
- **String resources:** 3,881 entries. The VIP/quality ones are only the UI
  messages above plus VIP-center/purchase texts and drawables
  (`legacy_mine_*_vip*`, `vip_rights_diamond`, …). No config-like string.
- **Array resources:** only calling codes, cast buttons, weekday labels,
  ExoPlayer playback speeds and ad sizes — no quality list.
- **AndroidManifest meta-data:** only Vista release branding
  (`BRAND_ID=vectorlokbox`, `CHANNEL_NAME=dslcfjz`,
  `API_VERSION_CODE=api:154`, `API_CONTRACT=CHIGOO_SEMANTIC`), billing
  client version, cast options provider class, ads flags documented in
  `assets/ads_config.json`, and Play stamp/splits data. No VIP/quality flag.
- **Assets / text configs:** no VIP/quality/subscription key in any
  plaintext asset, raw JSON, or `.properties` file.
- **Code:** `classes.dex` (53,112 bytes) is only the PairIP license-check
  stub. The real app code is packed/encrypted in `assets/ijiami.dat`
  (12,371,175 bytes) and `assets/ijiami.ajm` (11,675,773 bytes) — no
  plaintext (or readable) VIP/quality logic or config keys in them. This
  repo is an unpacked APK, not the source project (see README).

## 3. Why it is (also) a backend decision

The purchase/entitlement strings show the client does not decide VIP
status locally:

- "The server accepted the Google Play order. Refreshing your member
  rights now."
- "Purchase verification failed" / "Google Play did not return a purchase
  to verify."
- "Your latest member rights have been synced to this device."
- "Your VIP has expired. Renew it in time and enjoy more rights ~"

i.e. Google Play billing purchases are verified by the server, member
rights/expiry come from the server, and the play-info API decides which
renditions (standard vs HD) a free vs VIP account receives. If the server
only returns the standard-quality stream to non-VIP accounts, no client
change can manufacture a 720p/1080p stream — and for 1080p specifically,
the server would also have to encode/return a 1080p rendition, which this
build's UI never references (its HD messaging stops at 720P).

Note on the previous change: ads are disabled in this build
(`assets/ads_config.json`), so the *reward-ad* path to try 720P for free
(`playback_hd_reward_message`) can no longer work either — with the VIP
gate left on, a non-VIP user currently has no free HD preview path.

## 4. How to actually turn the subscription requirement off

Both changes below are needed for a guaranteed result; either alone may
not be sufficient depending on how much the server withholds.

### A. In the real source project (Vista/Chigoo "vectorlokbox" shell source — not in this repo)

In the playback (and Shorts player) quality-selection logic, remove/bypass
the VIP check that blocks HD definitions and shows
`playback_quality_vip_required` / `playback_hd_vip_title`:

```kotlin
// Before: HD (>= 720p) tracks require VIP; guests are capped at standard quality.
// After: no subscription requirement for quality selection.
const val REQUIRE_VIP_FOR_HD = false
val hasHdPrivilege = !REQUIRE_VIP_FOR_HD || user.isVip // effectively: always true
```

Equivalently: treat every account as HD-entitled in the quality picker,
let the player select the highest returned rendition (up to 1080p if the
manifest offers it), and drop the purchase-VIP dialogs for quality
(keep them only where you still want a paywall, e.g. VIP-only episodes or
HD downloads — those are separate gates (since covered by
`docs/download-quality-720p-1080p.md`: 720p downloads without
ads/subscription as build policy, 1080p only if offered):
`playback_vip_only_episode`, `detail_dialog_download_vip_tips`, casting
`playback_cast_vip_required`).

### B. In the Vista/Chigoo backend for brand `vectorlokbox` / channel `dslcfjz`

Make sure the play-info API returns the HD renditions (720p, and 1080p if
encoded) to free/guest/test accounts — i.e. turn off the channel's
"VIP required for HD" entitlement on the server side, or grant the test
account VIP member rights. Verify by comparing the play-info response for
the same episode under a free account vs a VIP account: the quality list /
stream URLs are the ground truth for what the client can select.

### C. To test

Rebuild/re-sign from source (this folder alone cannot produce the changed
app — see README), install with a non-VIP (and guest) account, open a
drama episode → Quality: HD/720p (and 1080p if offered) should be
selectable without the "Purchase VIP to watch in HD" prompt.

## 5. What to upload if you want this flipped for you

Either (a) the Vista/Android Studio **source project** for this build (the
same gate code as in §4A — then it can be set to `false` exactly like the
ads switch, in code), or (b) access/settings for the Vista backend channel
`dslcfjz` (§4B). With either one, 1080p/HD-without-subscription can be
switched off directly instead of only documented here.
