# Distributor watermark / badge (Yasuda) on the subscription profile

Requirement: *"add some watermark so user will know who distributes this,
like badge on the subscription user profile."*

Distributor identity used: **Yasuda** — from `Yasuda.txt` in the repo root
("Official Owner: Yasuda", "© 2026 Yasuda. All Rights Reserved.",
"Project: LokBox").

## What was added/changed

Three existing badge/icon PNGs were redrawn **in place** — same filenames,
same pixel dimensions, same resource IDs, so every existing usage in the
packed UI picks the new artwork up with no code, layout or
resource-table change when this folder is repacked/re-signed:

| File | Resource ID | Dimensions (unchanged) | Change |
|---|---|---|---|
| `res/drawable-nodpi-v4/legacy_vip_badge.png` | `drawable/legacy_vip_badge` `0x7f0802b7` | 108×60 | Redrawn gold/brown VIP badge: diamond icon + **"VIP"** (large, white) with **"YASUDA"** (letterspaced, below it) — the distributor badge |
| `res/drawable-xxxhdpi-v4/legacy_mine_standard_vip.png` | `drawable/legacy_mine_standard_vip` `0x7f08028a` | 198×198 | Original holographic diamond kept, with a diagonal **"YASUDA"** watermark across it (white, dark-outlined, slightly rotated) |
| `res/drawable-xxxhdpi-v4/legacy_mine_basic_vip.png` | `drawable/legacy_mine_basic_vip` `0x7f080288` | 199×198 | Same YASUDA watermark across the basic-VIP diamond |

The Mine-profile icons are the ones shown for a subscription user on the
Mine/Profile tab (`vv_main_tab_mine` = "Mine"), and `legacy_vip_badge` is
the generic VIP badge — so a subscribed user's profile now carries the
Yasuda distributor watermark/badge wherever those drawables are rendered.
Expired-tier variants (`*_vip_expired.png`) were intentionally left alone:
the watermark is for active subscription profiles.

Plus:

- **`assets/branding_config.json`** (new) — machine-readable switch:
  `watermark.enabled: true`, `display_on_subscription_profile: true`,
  distributor name/project and the exact resource IDs/files above.
- This doc + a README section.

SHA-256 (original → new):

- `legacy_vip_badge.png`:
  `0dcfba37…775e88bc` → `1b786e6c…a8ef695e`
- `legacy_mine_standard_vip.png`:
  `97934072…307d760` → `8daf5dd3…b5859771` (full: `8daf5dd349084c88468110205b5859771725d990b970fcd06332f69ae895ef5a`)
- `legacy_mine_basic_vip.png`:
  `acdf786a…5d8af` → `9c0d0a07…805b57a1`

## Honest scope / limits

- This is a **badge/icon watermark on the subscription profile**, as
  requested — not a watermark burned over the video during playback.
  (A playback watermark would go in the player overlay in source —
  the `exo_overlay` container in `ordinary_playback_content` — say the
  word if you want that too.)
- The modified PNGs take effect in a repacked/re-signed APK wherever the
  packed UI already displays those drawables (IDs unchanged). This repo
  is packed-APK contents, and `assets/branding_config.json` itself is
  not read by the current packed binary (added after that build) — it
  records the policy/switch and exact resource mapping for rebuilds.
- To *guarantee* the badge in the subscription profile header in
  rebuilt apps (rather than relying on existing drawable usages), render
  it explicitly in source, e.g. next to the subscription status in the
  Mine/VIP header:

```kotlin
// Subscription user profile (Mine tab / VIP center header)
Image(
    painter = painterResource(R.drawable.legacy_vip_badge), // now reads VIP / YASUDA
    contentDescription = "Distributed by Yasuda",
)
```

  The Mine-profile diamond icons already carry the YASUDA watermark in
  their pixels, so no code change is needed for those.

## Changing the distributor name later

Regenerate the three PNGs above keeping the same filenames/dimensions
(draw the badge text / watermark with the new name — DejaVu Sans Bold
was used here), and update `distributor.name` / `watermark_text` in
`assets/branding_config.json`. Resource IDs and all packed-UI references
stay valid because filenames don't change.
