# LokBox iOS shell (Capacitor WebView) — CI builds an unsigned IPA

This tiny shell exists so GitHub Actions can build a real **IPA**
artifact for LokBox (the repo root itself is packed Android APK
contents, which cannot be compiled for iOS). The shell points its
WebView at the LokBox H5 host (`h5.vectorlokev.com`, from the app's
`vista_network_security_config.xml`) — see `capacitor.config.json`
(`server.url`).

> **Verified 2026-12-19: the bare H5 root redirects to a template
> `/404` page** ("NetMV: Watch Videos & TVs for Free"), and the real
> H5 entry URL is not in plaintext app resources (encrypted/server-
> supplied). So this shell as-is shows 404 — it cannot play video
> until the correct entry URL is supplied and set in
> `capacitor.config.json`, the IPA is rebuilt, and playback is tested
> on a real iPhone. See `../docs/ios-xcode-ipa-tools.md` ("Live H5
> check").

Build (`.github/workflows/build-apk-ipa.yml`, job `ipa`, macOS runner):

```bash
npm install
# ios/ (the generated Xcode project: App.xcodeproj/.xcworkspace, Podfile,
# sources, Assets.xcassets with our LokBox AppIcon) is COMMITTED in this
# repo — CI uses it as-is (cap add only as fallback if it is missing):
#   if [ ! -d ios/App/App.xcodeproj ]; then npx cap add ios; fi
npx cap sync ios
xcodebuild -project ios/App/App.xcodeproj -scheme App -configuration Release \
  -sdk iphoneos -derivedDataPath build \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build
# -> Payload/App.app zipped as LokBox-unsigned.ipa (workflow artifact)
```

Limits, honestly:

- The CI IPA is **unsigned** — test/sideload devices only. A signed
  App Store/TestFlight IPA needs an Apple Developer membership with
  certificate + provisioning profile provided to CI as secrets
  (never commit them).
- A WebView shell is a starting point, not feature parity with the
  native Android shell (offline downloads, casting, PiP, custom
  player). The ranked alternatives (supplier iOS variant, Flutter
  rebuild) are compared in `../docs/ios-xcode-ipa-tools.md`.

App icon: `ios-assets/AppIcon.appiconset/` is generated from the
Android launcher asset in this repo
(`res/mipmap-xxxhdpi-v4/ic_launcher.png` — the purple LOKBOX artwork,
192×192, fully opaque). CI copies it over the generated project's
AppIcon set, so the IPA home-screen icon matches the APK icon. No
shell UI or `capacitor.config.json` changes were made for this
rebuild — same shell, same H5 entry caveat as above.
