# 720p without ads (and without subscription) + VIP badge display

Requirement: *"make user can watch 720p without ads, and add VIP display badge."*

## What is made in this repo

- **`assets/playback_config.json`** (new) — the playback policy switch:
  - `allow_720p_without_ads: true`, `require_ad_for_720p: false` — no
    rewarded ad is needed to watch 720p (and ads overall are already
    disabled in this build, see `assets/ads_config.json`:
    `ads_enabled: false`, manifest components `android:enabled="false"`).
  - `allow_720p_without_subscription: true`, `require_vip_for_720p: false`
    — no VIP purchase/subscription is required to select 720p.
  - `vip_badge.display_vip_badge / show_vip_badge_on_720p /
    show_even_when_unlocked: true` — the VIP badge is displayed on the
    720p/HD quality option, even though it is now unlocked for everyone.
- **VIP badge resources already exist in this build** (verified, nothing
  had to be created — they are simply not referenced by any XML layout;
  the quality UI is built in the packed Compose code over the player
  overlay):
  - text: `string/playback_definition_badge_vip` (`0x7f12070d`) = `"VIP"`
  - icon: `drawable/legacy_vip_badge` (`0x7f0802b7`) =
    `res/drawable-nodpi-v4/legacy_vip_badge.png` (also
    `legacy_download_vip_badge`, `$shorts_vip_gold_crown__0` for Shorts)
- Nothing was removed: all ad SDKs, the VIP purchase flow, billing and the
  badge/gate resources are still in the app — they are just **not required**
  for 720p anymore. The old gate messages
  (`playback_quality_vip_required` "Purchase VIP to watch in HD",
  `playback_hd_vip_title` "720P quality is a VIP feature",
  `playback_hd_reward_message` "Watch a 30-second ad to try this episode
  in 720P for free") must stop being shown for 720p selection once wired
  (next section) — they are left untouched in `resources.arsc` here.

## Honest limit of this folder (read before shipping)

This repository is the **packed APK contents**, not the source project:
real code is packed in `assets/ijiami.dat` / `assets/ijiami.ajm`
(`classes.dex` is the PairIP stub), no layout references the VIP badge,
and VIP entitlement / which renditions a free account receives is decided
by the Vista/Chigoo server (`vectorlokbox` / `dslcfjz`). A newly added
asset is therefore **not read by the current packed binary yet** —
repacking this folder alone will not unlock 720p for free users. (Ads
were different: they could be enforced at manifest level, PR #2.)

## The two wiring lines that make released builds actually do it

### A. Source project (Vista shell source — playback + Shorts quality picker)

```kotlin
const val REQUIRE_VIP_FOR_HD = false   // 720p no longer needs a subscription
const val REQUIRE_AD_FOR_HD = false    // 720p no longer needs a rewarded ad

// Quality definition item: selectable for everyone, VIP badge always shown on HD.
if (definition.isHd720) { // >= 720p definition
    VipBadge(text = stringResource(R.string.playback_definition_badge_vip)) // "VIP"
    // or icon: painterResource(R.drawable.legacy_vip_badge)
}
```

i.e. remove the branches that show `playback_quality_vip_required` /
`playback_hd_vip_title` / `playback_hd_reward_message` when a non-VIP user
taps 720p, treat every account as HD-entitled in the quality selector
(`hasHdPrivilege = true` when the flags above are `false`), and keep the
badge rendered next to 720p unconditionally (not only when locked/VIP).
Separate gates stay as they are unless you also want them changed:
login-required for standard quality, VIP-only episodes and casting.
(HD downloads were covered separately afterwards — see
`docs/download-quality-720p-1080p.md`: 720p downloads without
ads/subscription as build policy, 1080p only if offered. Shorts
episode locks likewise — see `docs/shorts-unlocked.md`: all Shorts
unlocked as build policy, 1080p only if offered.)

### B. Backend (Vista brand `vectorlokbox`, channel `dslcfjz`)

Return the 720p rendition to free/guest accounts in the play-info API
(turn off "VIP required for HD" for the channel, or grant test accounts
HD rights). Verify ground truth by comparing the play-info response for
the same episode under a free account vs a VIP account — if the free
response has no 720p stream URL, no client change can play it.

## Test

Rebuild/re-sign from source with §A + §B, install with a free (non-VIP)
account, ads still disabled: open any episode → Quality → 720P shows the
VIP badge, is selectable, and plays — no purchase prompt, no
watch-ad prompt, no ad playback.
