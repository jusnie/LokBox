# LokBox iOS shell (Capacitor WebView) — CI builds an unsigned IPA

This tiny shell exists so GitHub Actions can build a real **IPA**
artifact for LokBox (the repo root itself is packed Android APK
contents, which cannot be compiled for iOS). The shell loads the
existing LokBox H5 site (`https://h5.vectorlokev.com`, from the app's
`vista_network_security_config.xml`) inside a native Capacitor
WebView — see `capacitor.config.json` (`server.url`).

Build (`.github/workflows/build-apk-ipa.yml`, job `ipa`, macOS runner):

```bash
npm install
npx cap add ios     # generates ios/ in CI (gitignored here)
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
