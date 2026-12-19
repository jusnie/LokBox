# 1080p test result — can this build do 1080p?

Tested 2026-12-19 on this repo/build (`com.vector.lokbox` 1.3.0, packed APK
contents, ads disabled per `assets/ads_config.json`, 720p policy per
`assets/playback_config.json`).

**Verdict: 1080p is NOT confirmed on this build, and cannot be enabled by
this repo alone.** 720p is the HD tier everywhere in the client except one
locale (below). Whether a 1080p rendition exists at all depends on the
server, which cannot be exercised from this sandbox (no device/account,
API paths encrypted in the packed code, sandbox egress limited to
GitHub/PyPI). `assets/playback_config.json` now records
`tested_1080p: false` so nobody mistakes the policy keys for a working
1080p tier. This also **corrects** `1080p-quality-subscription-gate.md`,
which (based on the default locale only) said no 1080p text exists
client-side — see T3.

## Tests run (static, in-sandbox)

| # | Test | Result |
|---|---|---|
| T1 | App files named `*1080*` / `*1920*` | ❌ none (only our docs) |
| T2 | Text configs/assets mentioning 1080 | ❌ none in app assets/raw/properties (only our docs) |
| T3 | String resources in **all 95 locales** (Androguard decode of `resources.arsc`) | ⚠️ **Mixed — see below** |
| T4 | Quality arrays, layouts, drawables referencing a 1080p tier | ❌ none (arrays = calling codes/cast/speeds/ad sizes; no layout references any quality/VIP string; no 1080 drawable/layout) |
| T5 | Player capability | ✅ generic pass: Media3/ExoPlayer UI is present (`exo_player_view`, `ordinary_playback_content`), which plays whatever tracks the server manifest offers, up to device decode. Any app-side track-size cap would be in packed code — untestable statically |
| T6 | Does flipping a config flag to 1080p affect the current packed binary? | ❌ **No** — `classes.dex`, `assets/ijiami.dat`, `assets/ijiami.ajm`, `resources.arsc` and `AndroidManifest.xml` contain zero occurrences of `playback_config`, `allow_720p` or `allow_1080p`. The config asset was added after this binary was built; the packed app cannot see it |
| T7 | Live server rendition test (free account → 1080p stream?) | ⏸ **Untestable here** — see below |
| T8 | `classes.dex` contents | Only PairIP/shell classes (52) — no player/quality logic in plaintext to test or patch |

### T3 detail — the locale split (the interesting find)

For the four HD-gate strings (`playback_hd_vip_title`,
`playback_hd_guest_message`, `playback_hd_reward_message`,
`detail_dialog_download_vip_tips`), across every locale that translates
them:

- **720P** — default, `en`, `ar`, `es`, `fr`, `in-rID`, `ms`, `pt`, `ru`,
  `th`, `vi`, **`zh-rCN`** (Simplified Chinese: "720p画质为VIP权益")
- **1080P — only `zh-rTW`** (Traditional Chinese: "1080P畫質為VIP權益",
  "開通VIP，立享1080P畫質", "觀看30秒廣告免費體驗本集1080P")

No locale has a standalone "1080P"/"FHD"/"Full HD"/"1920" quality label
resource; the lone `1080P` ASCII run seen in raw pool strings is inside
those `zh-rTW` sentences. Interpretation: the Vista template's original
Chinese strings describe HD as 1080p, this LokBox brand tier is 720p in
every other locale including Simplified Chinese — `zh-rTW` looks like a
stale/un-updated translation. It is dialog text only; it does not create
a 1080p rendition or unlock anything.

### T7 detail — why live testing needs a device + accounts

Domains are visible in `res/xml/vista_network_security_config.xml`
(`gw.vectorlokev.com`, `h5.vectorlokev.com`, `pgc.vue1point.com`,
`ali-cdn.vue1point.com`, `subtitles.vue1point.com`, plus `127.0.0.1`), but
API paths/parameters live in encrypted `vp_vectorlokbox_*` strings
decrypted by the packed code, and this sandbox has no Android
device/emulator, no account, and egress only to GitHub/PyPI. So the
server's rendition ladder for a free account cannot be probed from here.

## The live test to run (on a real device, ~2 minutes)

1. Install a build with ads off + the source wiring from
   `720p-without-ads-vip-badge.md` §A (source) applied, signed-in with a
   **free** account; repeat with a **VIP** account.
2. Same episode → Quality menu: record the definitions offered to each
   account (720p only? 1080p appears?).
3. Capture the play-info API response for that episode (your own
   device/account through a proxy): list the rendition heights/URLs per
   account. Ground truth = does a ≥1080-height rendition exist, and is it
   returned to free accounts?
4. Play the top rendition and confirm the *decoded* size actually reaches
   it (Media3 video size / `adb shell dumpsys media.player`), not just
   the label.

Expected outcome based on T3: the ladder tops out at **720p** for LokBox
(the `zh-rTW` 1080p text notwithstanding). If step 3 shows no 1080p
rendition, 1080p needs the backend to encode/offer one
(`vectorlokbox`/`dslcfjz`) — no client change can create it. If it does
show 1080p for VIP but not free, the §A/§B wiring in
`1080p-quality-subscription-gate.md` §4 is the flip that exposes it to
free users, VIP badge displayed per `assets/playback_config.json`.
