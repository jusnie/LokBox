# All Shorts unlocked — audit, test & policy

Question: *"did you unlock all Shorts?"*

**Short answer: not until now — only the 720p quality/download part
was set.** Before this change: Shorts **HD/720p quality** without
VIP/ads was covered as build policy (PR #4 playback flags + Shorts
quality-picker wiring) and Shorts **720p downloads** likewise (PR #7),
but Shorts **episode-level locks were not unlocked**: per-episode
ad-unlock (with daily limits), paid episodes (coins/auto-unlock),
VIP-access locks, sequential "unlock previous episode first" locks and
the login-required standard-quality gate all remained. They are now
set to unlocked as build policy (`assets/playback_config.json` →
`shorts`), with the same honest limit as playback/downloads: the
packed binary does not read this config yet, and per-episode access is
server-decided, so released builds still need the source + backend
wiring below. Nothing was removed — Shorts player, purchase/auto-unlock
flow and gate strings stay intact, just not required.

## Shorts gates in this build (default English)

Shorts access is layered. All strings below decoded from
`resources.arsc`:

**Episode access (per-episode rules — the layer fixed now):**

| String | ID | Text |
|---|---|---|
| `shorts_access_rules_per_episode` | `0x7f1209fc` | "Access rules are applied per episode" |
| `shorts_episode_locked` | `0x7f120a24` | "Episode locked" |
| `shorts_unlock_episode` | `0x7f120a72` | "Unlock episode" |
| `shorts_watch_ad_to_unlock` | `0x7f120a7d` | "Watch ad to unlock" |
| `shorts_ad_or_paid_unlock` | `0x7f1209ff` | "Ad or paid unlock" |
| `shorts_rewarded_ad_incomplete` | `0x7f120a58` | "Watch the full ad to unlock this episode" |
| `shorts_rewarded_ad_unavailable` | `0x7f120a59` | "Rewarded ad unavailable" |
| `shorts_ad_unlock_limit_reached` | `0x7f120a04` | "Today's ad unlock limit has been reached." |
| `shorts_paid_episodes` | `0x7f120a3f` | "Paid episodes" |
| `shorts_unlock_previous_episode_first` | `0x7f120a76` | "Unlock episode %1$d first to continue in order." |

Plus the surrounding machinery in strings: ad-unlock daily counts
(`shorts_ad_unlock_usage` "%1$d/%2$d"), coin balance / top-up,
single/all pricing and auto-unlock (`shorts_auto_unlock_*`,
`shorts_balance_insufficient`) — i.e. an episode can be free,
ad-unlockable, paid, VIP-gated (`shorts_get_vip_access`,
`unlock_tons_of_shorts` "Unlock massive Shorts"), or sequential-only,
as the server's per-episode rules dictate.

**Quality (already covered by PR #4, restated for Shorts):** HD needs
VIP (`shorts_quality_vip_required` `0x7f120a4a` "Purchase VIP to watch
in HD."); standard quality needs login
(`shorts_quality_login_required` `0x7f120a49`); playback access itself
can demand sign-in (`shorts_sign_in_to_continue` `0x7f120a63`).

## Tests run (2026-12-19, static, in-sandbox)

| # | Test | Result |
|---|---|---|
| S1 | Coverage audit of existing config/docs | ❌/⚠️ Before this change `playback_config.json` had playback 720p/1080p flags (PR #4 — its doc's wiring covers the Shorts quality picker) and Shorts **download** 720p (PR #7), but **no Shorts episode-unlock keys at all** (`unlock_all_shorts` absent), and PR #4 explicitly left "login-required for standard quality, VIP-only episodes" as separate unchanged gates. So: quality/download policy ✅, all-episodes unlock ❌ |
| S2 | Shorts gate-string census (en) | ✅ Layers above confirmed: episode access (ad/paid/VIP/sequential) + quality (login-standard / VIP-HD) + sign-in-to-continue |
| S3 | All 96 locale configs for the Shorts gate strings | ✅ 13 configs carry translations (default/en + th/vi/ar/fr/es/ms/pt/ru/in-rID/zh-rCN/zh-rTW); every gate above exists in all 13 — no locale exempts Shorts from the locks. **No Shorts string in any locale mentions 720p or 1080p** (HD is worded generically); 720p remains the HD tier evidenced by the playback strings, 1080p unconfirmed for Shorts too |
| S4 | Player layout / badge resources | ✅ `view_short_drama_player.xml` is a bare Media3 `PlayerView` (720p/1080p/lock/VIP-free) — Shorts UI is packed Compose code. VIP crown for Shorts HD exists: `drawable/$shorts_vip_gold_crown__0` (`0x7f080002`) |
| S5 | Client toggle + packed-binary config refs | ❌ No Shorts unlock toggle resource (same census as download test D5: library integers/bools only). Packed code (`classes.dex`, `ijiami.dat/.ajm`) has **zero** references to `playback_config`/`unlock_all_shorts`/`shorts_episode_locked` (UTF-8/UTF-16LE). Note the trap: with ads disabled at manifest level (PR #2, 52 components off), a rewarded-ad unlock **cannot complete** in a repack of this folder — locked Shorts would sit at "Rewarded ad unavailable". The fix must bypass the unlock branch, not rely on ads |
| S6 | Live server test | ⏸ Untestable from sandbox (no device/account; egress GitHub/PyPI only; API paths encrypted). Per-episode access is server-decided by design (`shorts_access_rules_per_episode`) — live protocol below |

## What was made in this repo

- **`assets/playback_config.json` → `shorts`** (new section):
  `unlock_all_shorts: true`; every Shorts episode plays directly with
  **no subscription, no rewarded ad, no coin payment, no login, and no
  sequential-order requirement** (`require_vip_for_shorts /
  require_ad_reward_for_shorts_unlock / require_payment_for_shorts_episodes /
  require_login_for_shorts / require_sequential_unlock_for_shorts: false`);
  Shorts 720p likewise without VIP/ad, VIP crown badge shown on Shorts
  HD even when unlocked; Shorts 1080p only if offered
  (`tested_shorts_1080p: false`, `requires_server_rendition: true`).
  All gate strings above recorded verbatim for the wiring step.
- Playback (PR #4/#5) and downloads (PR #7) settings unchanged.
  Content availability is not a paywall and is unchanged: "Coming
  soon" / "not available" / "no episodes" remain catalog facts. This
  section covers Shorts **playback access + quality**; account actions
  (like/save/remind) keep whatever sign-in their source code requires.

## Honest limit of this folder (read before shipping)

This repository is the **packed APK contents**, not the source project,
and per-episode Shorts access is decided by the Vista/Chigoo server
(brand `vectorlokbox`, channel `dslcfjz`). Repacking this folder alone
will **not** unlock Shorts for free/guest users (S5) — and with ads
disabled it can make ad-locked Shorts *less* reachable (rewarded unlock
unavailable). Released builds need both wiring steps below.

## The two wiring steps that make released builds actually do it

### A. Source project (Vista shell source — Shorts feed/player)

```kotlin
const val UNLOCK_ALL_SHORTS = true
const val REQUIRE_VIP_FOR_SHORTS = false
const val REQUIRE_AD_FOR_SHORTS_UNLOCK = false
const val REQUIRE_PAYMENT_FOR_SHORTS = false
const val REQUIRE_LOGIN_FOR_SHORTS = false
const val REQUIRE_SEQUENTIAL_SHORTS_UNLOCK = false
const val REQUIRE_VIP_FOR_SHORTS_HD = false
const val REQUIRE_AD_FOR_SHORTS_HD = false

// Shorts episode access: play directly, skip the unlock branch entirely
// (episode_locked / unlock_episode / watch_ad_to_unlock / paid /
//  auto-unlock / unlock-previous-first / sign-in-to-continue for playback).
val playable = UNLOCK_ALL_SHORTS || episode.isFree ||
    hasVip || adUnlockCompleted(episode) || coinUnlockCompleted(episode)

// Shorts quality item: HD selectable for everyone, crown badge always shown.
if (definition.isHd720) {
    ShortsVipCrown(painter = painterResource(R.drawable.shorts_vip_gold_crown__0))
}
```

### B. Backend (Vista brand `vectorlokbox`, channel `dslcfjz`)

Return every Shorts episode as access-free/unlocked (playable URL
included) for free **and guest** accounts — i.e. ignore the per-episode
ad-unlock / paid / VIP / sequential rules for Shorts on this channel,
and include the 720p rendition (1080p only if encoded and offered).
Verify ground truth by comparing the episode/play-info response for the
same locked episode under guest vs free vs VIP accounts — if the guest
response withholds the stream URL, no client change can play it.

## Verify on a real device (~2 min)

Rebuild/re-sign with §A + §B (ads still disabled), then with a
**logged-out guest**, a **free account**, and a VIP account open the
same Shorts series:

1. A mid-series **ad-locked** episode plays immediately — no "Watch ad
   to unlock", no ad playback, no daily-limit message.
2. A **paid** episode plays — no coin deduction, no top-up prompt.
3. The **last episode** opens directly (no "unlock episode %1$d first").
4. Quality → **720P** selectable with the VIP crown shown, no purchase
   or sign-in prompt; note whether 1080P is offered at all (expected:
   not offered — S3). Confirm played/downloaded resolution if claiming
   a tier.
