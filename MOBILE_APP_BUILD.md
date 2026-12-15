# Mobile App Packaging

This repo now includes a Capacitor mobile wrapper in `mobile/` so the web app can be packaged for Android and iPhone.

## Important output names

- Android output: `.apk` or `.aab`
- iPhone output: `.ipa`

An iPhone app is **not** an `.iso` file.

## Current blocker on this machine

This Windows environment does **not** have:

- Android SDK / Android Studio
- Xcode (required for iPhone `.ipa`, macOS only)

So I prepared the mobile project, but I could not generate final installable binaries in this workspace.

## Mobile wrapper files

- `mobile/package.json`
- `mobile/capacitor.config.ts`
- `mobile/www/index.html`

The wrapper currently points at:

- `https://liked-means-relate-intranet.trycloudflare.com`

For a real release, replace that with a stable hosted domain by setting:

- `MOBILE_APP_URL=https://your-stable-domain.example`

## Build Android APK

### Prerequisites (Windows)

To build an Android APK locally you need:

- Android Studio (includes Android SDK)
- JDK 17 (Android Gradle Plugin 8.x requires Java 17)

If you see Gradle errors about not being able to write to `C:\Users\<you>\.gradle`, set `GRADLE_USER_HOME` to a writable folder (example below).

1. Install Android Studio and Android SDK.
2. In `mobile/`, run `npm install`.
3. Run `npx cap add android`.
4. Run `npx cap sync android`.
5. Open Android Studio with `npx cap open android`.
6. Build the APK from Android Studio.

### Command-line build (after SDK + JDK17 installed)

From PowerShell:

```powershell
$env:ANDROID_SDK_ROOT = "$env:LOCALAPPDATA\\Android\\Sdk"
$env:JAVA_HOME = "C:\\Program Files\\Java\\jdk-17"
$env:GRADLE_USER_HOME = "D:\\Project\\Zerodha_Algo_Project\\.gradle-home"
cd D:\\Project\\Zerodha_Algo_Project\\mobile\\android
.\gradlew.bat assembleDebug
```

APK output (after build):

- `D:\Project\Zerodha_Algo_Project\mobile\android\app\build\outputs\apk\debug\app-debug.apk`

## Build iPhone IPA

1. Move the project to a Mac with Xcode installed.
2. In `mobile/`, run `npm install`.
3. Run `npx cap add ios`.
4. Run `npx cap sync ios`.
5. Open Xcode with `npx cap open ios`.
6. Archive and export the `.ipa` from Xcode.

## Verified locally

- The Capacitor wrapper files were created.
- Native packaging could not be executed because the required SDKs are not installed here.
