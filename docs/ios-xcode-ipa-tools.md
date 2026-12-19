# Xcode / GitHub tools to build a separate IPA (iOS version alongside the APK)

Question: *"find tools on GitHub for Xcode — we will build separate IPA
files for this, so we have 2 versions: IPA and APK."*

**Short answer: there is no APK→IPA converter.** An IPA is compiled
from iOS / cross-platform **source** in Xcode (macOS) — locally, on a
GitHub Actions `macos` runner, or in a cloud build service. This repo
is the packed **Android** APK contents (variant
`vectorlokboxPlayRelease`, no iOS source, no Xcode project), so the IPA
needs its own iOS project that shares the same Vista backend
(brand `vectorlokbox`, channel `dslcfjz`, API contract `api:154`) —
or the supplier's official iOS variant of the same brand. The APK side
stays exactly as-is; IPA work adds a second build, it does not modify
the APK. All GitHub figures below were verified live via the GitHub API
on **2026-12-19**.

## Verified tools on GitHub

| Tool | GitHub | ★ (2026-12-19) | License | How it produces an IPA | Needs |
|---|---|---|---|---|---|
| **Flutter** | [flutter/flutter](https://github.com/flutter/flutter) | 181,715 | BSD-3-Clause | `flutter build ipa` (signed) or `flutter build ios --release --no-codesign` → unsigned `.app` for Payload-zip | macOS + Xcode (or GH Actions macOS runner) |
| **Capacitor** (Ionic) | [ionic-team/capacitor](https://github.com/ionic-team/capacitor) | 17,311 | MIT | `npx cap add ios` → Xcode Archive → IPA; same web code also builds the Android APK | macOS + Xcode (or GH Actions macOS runner) |
| **React Native** | [react/react-native](https://github.com/react/react-native) | 127,160 | MIT | `xcodebuild archive` the `ios/` workspace → IPA | macOS + Xcode (or GH Actions macOS runner) |
| **Expo / EAS CLI** | [expo/eas-cli](https://github.com/expo/eas-cli) | 1,409 | MIT | `eas build -p ios` — **cloud builds the IPA**, no own Mac needed | Expo account; Apple credentials for signed builds |
| **fastlane** | [fastlane/fastlane](https://github.com/fastlane/fastlane) | 42,670 | MIT | Automates archive + IPA (`gym`/`build_ios_app`), signing (`match`), upload (`pilot`/TestFlight) for any Xcode project above | macOS + Xcode; pairs with Flutter/RN/Capacitor/native |
| **XcodeGen** | [yonaskolb/XcodeGen](https://github.com/yonaskolb/XcodeGen) | 9,040 | MIT | Generates the `.xcodeproj` from a YAML spec (useful in CI when the project file isn't committed) | macOS |
| .NET MAUI | [dotnet/maui](https://github.com/dotnet/maui) | 23,328 | MIT | `dotnet publish -f <ios-tfm>` → IPA | macOS + Xcode; only sensible if the team is .NET-based |
| Apache Cordova iOS | [apache/cordova-ios](https://github.com/apache/cordova-ios) | 2,226 | Apache-2.0 | `cordova build ios` → Xcode → IPA | Legacy — Capacitor supersedes it for new web wrappers; listed for completeness |

Also found via GitHub search: many small *"unsigned IPA builder"* /
GitHub-Actions shell templates (mostly 0-star, created recently —
Flutter/Capacitor/WebView shells that build an unsigned IPA on a
`macos` runner). They are just workflow templates around the tools
above: useful as a reference for the Actions YAML, but **do not build
signing material or production IPAs on unknown 0-star builders** —
audit any workflow you copy, and never give one your Apple/cert secrets
unless you have read every step.

## Signing reality (read before promising an IPA)

- **Signed IPA** (App Store / TestFlight / installs on other people's
  devices): needs an **Apple Developer Program** membership, a signing
  certificate + provisioning profile (Xcode automatic signing,
  fastlane `match`, or EAS-managed credentials), and a Mac toolchain
  (local Mac + Xcode, GitHub Actions `macos-*` runner, or EAS cloud).
- **Unsigned IPA** (`CODE_SIGNING_ALLOWED=NO` / `--no-codesign`, zipped
  `Payload/*.app`): builds anywhere above with **no Apple account**,
  but only runs via test/sideload tooling on your own devices — it
  cannot go to the App Store or TestFlight.
- This Linux sandbox can run **none** of the above (Xcode is macOS-only);
  IPA builds happen on a Mac, a `macos` runner, or EAS. Nothing in this
  repo can be "compiled to IPA" from the packed Android files
  (`classes.dex` stub + `ijiami.dat/.ajm`).

## Recommended paths for LokBox (ranked)

1. **Supplier iOS variant (fastest, recommended first ask).** Vista/
   Chigoo white-label normally ships Android + iOS shells for the same
   brand/channel. Ask for the iOS build of `vectorlokbox` / `dslcfjz`
   on the same backend (`api:154`), then apply this repo's policies to
   it as spec: ads off, 720p without ads/subscription (+badge),
   downloads to 720p (1080p if offered), all Shorts unlocked, version
   detection false, Yasuda distributor badge/watermark. Result: APK +
   IPA from the same backend, no rebuild in-house.
2. **Capacitor wrap of the existing H5 app (fastest self-build).**
   The backend already exposes an H5 surface (`h5.vectorlokev.com` in
   `vista_network_security_config.xml`). One web codebase wrapped with
   Capacitor yields **both** targets: Xcode → IPA, Gradle → APK:
   `npm i @capacitor/core @capacitor/cli && npx cap add ios && npx cap sync && npx cap open ios`
   (Archive in Xcode). Verify WebView behaviour for streaming,
   offline downloads, casting and PiP against the native shell before
   committing — those are exactly the features a WebView shell is
   weakest on; plugins can cover some of them.
3. **Flutter rebuild (best native UX, longest).** Rebuild the client
   in Flutter against the Vista API — needs API documentation/access,
   since the Android build's endpoints are encrypted in packed `vp_*`
   strings. `flutter build ipa` then produces the IPA alongside the
   existing APK. React Native + EAS is the equivalent path if the team
   is TypeScript-based, and EAS cloud-building removes the need for an
   in-house Mac.

Not recommended as foundations: random unsigned-builder repos (above),
Cordova for a new wrapper, MAUI unless the team already lives in .NET.

## Live H5 check — can you actually watch in the IPA shell? (2026-12-19)

**Not with the shell as built.** Tested live from the sandbox:

- `https://h5.vectorlokev.com/` and `/index.html` both redirect to a
  template **`/404`** page (title: *"NetMV: Watch Videos & TVs for
  Free"*). The host is alive and listed in the app's
  `vista_network_security_config.xml` (with `gw.vectorlokev.com`,
  `ali-cdn.vue1point.com`, `pgc.vue1point.com`,
  `subtitles.vue1point.com`), but the bare domain root is **not** the
  player entry — so the current `ios-shell` (`server.url` = bare
  domain) opens a 404 page in the WebView. Nothing to watch yet.
- The correct H5 entry URL is **not in plaintext app resources**:
  no app string name/value contains an `http://`, `h5.` or domain URL
  (only generic WebView titles/messages); real paths are encrypted in
  packed `vp_*` strings / supplied by the API at runtime. It cannot be
  extracted from this repo alone.

What watching in the IPA would take: obtain the real H5 entry URL the
Android app/API uses (supplier config, or capture the WebView URL from
the Android app), set it as `server.url` in
`ios-shell/capacitor.config.json`, rebuild via Actions, sideload the
(unsigned) IPA on a real iPhone, and verify play/fullscreen/quality
on-device. In principle WKWebView plays HTML5/HLS streams like mobile
Safari, so web-player watching should work once the entry exists —
but DRM (FairPlay), fullscreen/PiP behaviour and login/paywall parity
inside that H5 build are **untested** (no device or Xcode in this
sandbox). Until then, the honest status is: IPA *build* proven, IPA
*watching* not yet.

## GitHub Actions sketch (for when an iOS source project exists)

Generic unsigned-IPA job on a macOS runner (adapt project/scheme and
the build command to Flutter/Capacitor/RN):

```yaml
name: Build unsigned IPA
on: [workflow_dispatch]
jobs:
  ipa:
    runs-on: macos-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build unsigned .app
        run: >
          xcodebuild -project LokBox.xcodeproj -scheme LokBox
          -configuration Release -sdk iphoneos -derivedDataPath build
          CODE_SIGNING_ALLOWED=NO build
      - name: Package unsigned IPA
        run: |
          mkdir -p Payload
          cp -R build/Build/Products/Release-iphoneos/LokBox.app Payload/
          zip -qr LokBox-unsigned.ipa Payload
      - uses: actions/upload-artifact@v4
        with: { name: LokBox-unsigned-ipa, path: LokBox-unsigned.ipa }
```

A **signed** Actions build additionally needs the certificate/
provisioning stored as encrypted secrets (imported into a temp
keychain in-workflow, or handled by fastlane `match` / EAS) — never
commit `.p12`/provisioning files to the repo.

## What carries over from this repo

The APK version is untouched by IPA work. The policies already merged
here become the iOS build's spec sheet: `assets/ads_config.json`
(ads off, not removed), `assets/playback_config.json` (720p without
ads/subscription + VIP badge, downloads to 720p/1080p-if-offered, all
Shorts unlocked), `assets/version_config.json` (version detection
false), `assets/branding_config.json` (Yasuda distributor badge/
watermark) — each with its honest wiring notes in `docs/`.

## Decision needed to start building

1. Supplier iOS variant available for `vectorlokbox`/`dslcfjz`? (Path 1)
2. Else: Capacitor H5 wrap (Path 2) or Flutter/RN rebuild (Path 3)?
3. Signed IPA (Apple Developer membership) or unsigned-only for now?
