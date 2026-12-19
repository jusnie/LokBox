# Downloads (movies + Shorts) up to 720p / 1080p — test & policy

Question: *"can we make the download of movies or Shorts go up to 1080p
and 720p?"*

**Short answer: 720p — yes, set as build policy. 1080p — only if the
server offers it; not confirmed in this build.** Downloads of movies
(detail episodes) and Shorts (series) may now go **up to 720p for every
user with no VIP/subscription and no rewarded ad**, with the VIP badge
shown on the 720p download option even when unlocked. A 1080p download
is allowed **only if offered** (`tested_download_1080p: false`) — this
build has no confirmed 1080p download tier, exactly as with playback
(`docs/1080p-test-result.md`). Nothing was removed: the Media3 download
engine, VIP purchase flow and all gate strings stay intact; they are
just **not required** for the 720p download tier anymore.

## What downloads look like in this build today (default English)

Download permission and the 720p download tier are a VIP benefit, and a
rewarded ad can substitute per-episode (all decoded from
`resources.arsc`):

| String | ID | Text |
|---|---|---|
| `detail_dialog_download_vip_tips` | `0x7f1202d5` | "With a VIP membership, you can enjoy **720P**, download acceleration, and multi download privileges" |
| `download_ad_dialog_title` | `0x7f120380` | "Downloading is a **Vip benefit**" |
| `download_ad_dialog_content` | `0x7f12037f` | "You do not have permission to download, **watch the ad to download {x} episodes for free**." |
| `download_dialog_get_vip_title` | `0x7f120381` | "Subscribe VIP and enjoy download privilege" |
| `detail_dialog_download_get_vip_tips` | `0x7f1202d4` | "Subscribe VIP to enjoy download acceleration … as well as multi download feature" |

There are **no Shorts-specific download gate strings** (no
`shorts_*download*` string names exist); Shorts downloads use the same
generic download flow, with their own icon
(`drawable/shorts_series_download_filled`, `0x7f0803d5`). The movie
detail download icon is `drawable/legacy_detail_download`
(`0x7f08027d`), and locked episodes show
`drawable/legacy_download_episode_lock` (`0x7f080285`).

## Tests run (2026-12-19, static, in-sandbox)

| # | Test | Result |
|---|---|---|
| D1 | Filenames/text configs for `1080`/`1920` | ❌ None in app files/configs (only this repo's docs mention 1080p) |
| D2 | Download gate strings (en) | ✅ Found above: downloads = VIP benefit, or watch-ad per {x} episodes; 720P named as the VIP download tier; **no 1080P download text in default/en** |
| D3 | All 96 locale configs (incl. default) for the download + HD gate strings | ⚠️ Mixed, same as playback: of the 13 configs carrying translations of `detail_dialog_download_vip_tips`, 12 say **720P** (default/en, th, vi, ar, fr, es, ms, pt, ru, in-rID, zh-rCN) and **only `zh-rTW` says 1080P** ("您可享受1080P…下載…特權"); remaining locales have no translated copy and fall back to the default 720p text. Exhaustive scan: the only genuine "1080" string *values* in any locale are those same 4 `zh-rTW` gate strings (download tip + 3 playback HD strings) — 2 further hits are coincidental substrings inside encrypted `vp_vectorlokbox_*` values. No standalone 1080P/FHD/1920 download label anywhere |
| D4 | Quality arrays / layouts / drawables for a download tier | ❌ No 1080p download tier/label. All **342 layouts decode OK and none reference** the download badge/lock/icons (by name or `0x7f08…` id) — the download UI, like the quality UI, is built in the packed Compose code. Existing download resources: `legacy_download_vip_badge` (`0x7f080286`, 128×64), `legacy_download_episode_lock` (`0x7f080285`), `legacy_detail_download`, `shorts_series_download_filled`, `vv_download_notification`, `vv_mine_download` |
| D5 | Client toggle (bool/integer resources, manifest meta-data, text config) | ❌ None. Integers re-verified: 11 names, all library (appcompat/cast/media3/gms/ucrop). Bool dump crashes Androguard on this aapt2-compact table (same as the PR #3 census, which found only 6 library bools); the resource key-pool scan shows no download/VIP/HD toggle name — every download/vip/hd name is one of the strings/drawables listed here |
| D6 | Download engine | ✅ Generic pass: manifest declares `com.vistavideo.app.VistaDownloadService` (foreground, Media3 `RESTART` action) + `com.vector.lokbox.source.app.DownloadRestartJobService`. It downloads whatever URL the server resolves (`vv_download_status_resolving_url` = "Resolving legacy download URL") — no client-side rendition creation, no quality cap in the engine itself |
| D7 | Config-flip test on the packed binary | ❌ Packed code (`classes.dex`, `ijiami.dat/.ajm`) contains **zero** references (UTF-8/UTF-16LE) to `playback_config`/`allow_720p`/`allow_download`/`download_720p` etc. (the one `allow_download` hit in `resources.arsc` is a substring of `season_not_allow_download`, the copyright string). Flipping this repo's config cannot affect the already-built packed app by itself |
| D8 | Live server download test | ⏸ Untestable from sandbox: no device/account, egress limited to GitHub/PyPI, API paths encrypted in packed `vp_*` strings. Live protocol in §"Verify on a real device" below |

Note this supersedes the "HD downloads are a separate gate" remarks in
`docs/720p-without-ads-vip-badge.md` and
`docs/1080p-quality-subscription-gate.md`: downloads are now covered by
the same 720p-without-ads/subscription policy as playback, plus the
1080p-if-offered rule.

## What was made in this repo

- **`assets/playback_config.json` → `downloads`** (new section):
  - `allow_download_720p_without_ads: true`,
    `allow_download_720p_without_subscription: true`,
    `require_vip_for_download_720p: false`,
    `require_ad_for_download: false` — movies + Shorts may download at
    720p with no purchase/subscription and no rewarded ad (ads are
    already disabled overall: `assets/ads_config.json`,
    `ads_enabled: false`).
  - `allow_download_1080p_without_ads_if_offered: true`,
    `allow_download_1080p_without_subscription_if_offered: true`,
    `require_vip_for_download_1080p: false`,
    `require_ad_for_download_1080p: false`,
    `tested_download_1080p: false`,
    `quality.hd_1080p.available_in_this_build_client: false`,
    `requires_server_rendition: true` — 1080p download only if the
    server offers a 1080p rendition; not confirmed, do not promise it.
  - `download_vip_badge`: show the VIP badge on the 720p/HD download
    option even when unlocked (`drawable/legacy_download_vip_badge`).
  - Gate strings, engine services, icons and the separate gates below
    recorded verbatim for the wiring step.
- **Download VIP badge redrawn** (`res/drawable-xxxhdpi-v4/legacy_download_vip_badge.png`,
  same 128×64, same ID `0x7f080286`): plain-VIP image replaced with the
  same **VIP / YASUDA** distributor badge style as the playback/profile
  badge (PR #6), so download badges also identify the distributor.
  SHA-256 `464a2805…320e60` → `d3106b25…42e81`.
- Playback 720p/1080p settings and the profile watermark are unchanged.

Separate gates intentionally **not** opened by this setting (say the
word if you want them too): copyright-blocked content
(`season_not_allow_download` — "this content can not be downloaded"),
VIP-only **episodes** (`playback_vip_only_episode`), and the
download-acceleration / multi-parallel-download VIP privileges
(`detail_dialog_download_get_vip_tips`,
`download_vip_privilege_one/second`). This policy opens the **720p
download tier itself** (and 1080p if offered), not those features.

## Honest limit of this folder (read before shipping)

This repository is the **packed APK contents**, not the source project:
real code is packed in `assets/ijiami.dat` / `assets/ijiami.ajm`
(`classes.dex` is the PairIP stub), no layout references the download
badge/icons, and which rendition URL a free account receives is decided
by the Vista/Chigoo server (brand `vectorlokbox`, channel `dslcfjz`).
A newly added asset is therefore **not read by the current packed
binary yet** (D7 above) — repacking this folder alone will not make
720p downloads work for free users.

## The two wiring steps that make released builds actually do it

### A. Source project (Vista shell source — download picker, movies + Shorts)

```kotlin
const val REQUIRE_VIP_FOR_DOWNLOAD = false     // downloading needs no subscription
const val REQUIRE_AD_FOR_DOWNLOAD = false      // …and no rewarded ad
const val REQUIRE_VIP_FOR_DOWNLOAD_HD = false  // 720p download tier likewise

// Download quality picker (movie detail + Shorts series):
// 720p selectable for everyone; VIP badge always shown on the HD tier.
if (definition.isHd720) { // >= 720p definition
    DownloadVipBadge(painter = painterResource(R.drawable.legacy_download_vip_badge)) // VIP / YASUDA
}
```

i.e. remove the branches that show `download_ad_dialog_title/content`,
`download_dialog_get_vip_title` and `detail_dialog_download_vip_tips`
when a non-VIP user taps Download/720p, treat every account as
download-entitled in the picker (`hasDownloadPrivilege = true` when the
flags above are `false`), and keep the badge rendered next to 720p
download unconditionally. Keep the separate gates listed above unless
you also want them changed.

### B. Backend (Vista brand `vectorlokbox`, channel `dslcfjz`)

Return the 720p download rendition/URL to free/guest accounts in the
download/play-info API (turn off "download is a VIP benefit / watch ad
to download" for the channel for the 720p tier, or grant test accounts
download rights). For **1080p downloads the server must first encode
and offer a 1080p rendition** — no client change can create one (D3/D6).

## Verify on a real device (~2 min)

Rebuild/re-sign with §A + §B (or a repack once the packed code reads
this policy), install with a **free (non-VIP) account**, ads still
disabled:

1. **Movie:** open an episode → Download → 720P shows the VIP/YASUDA
   badge, is selectable, no purchase prompt, no watch-ad prompt, no ad
   playback. Download it, then check the file (`ffprobe`/`MediaInfo`:
   expect `1280x720`).
2. **Shorts:** open a Shorts series episode → Download → same checks.
3. **1080p:** note whether 1080P is offered at all, for free and VIP
   accounts on the same title. Expected per D3: **not offered
   (ladder tops at 720p)**. If it is offered, download and confirm the
   file is `1920x1080` before claiming 1080p support.
