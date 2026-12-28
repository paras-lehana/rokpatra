# RokPatra for Android

One screen that shows the `../app` page with every file inside the APK. It works in airplane mode from the first start.

- **No internet permission.** The app itself cannot open a network connection. The only permission is the microphone, asked for when the person presses the microphone button. There is no camera permission: the page's code scanner is switched off here, because the web view's code reader was not reliable when we tried it, and the text of a code can be pasted instead. Speech is recognised by the phone's own speech service, which is another app and may use the network; the page is told when the sound can leave the phone.
- **No libraries** besides the Kotlin standard library.
- Android 8 or newer, with Android System WebView 93 or newer. An older one gets a message that says what to update.

## Build

Needs JDK 17 and the Android SDK (`ANDROID_HOME`). Run `node ../app/build.mjs` first if the orders changed; the build copies the current `../app` folder and stops if the page or the orders are missing.

```
./gradlew assembleDebug                         # build/outputs/apk/debug/
./gradlew assembleDebug -PbuildRoot=D:/build    # build output somewhere else
```

## Check on a phone

```
node check_on_phone.mjs <apk> <adb serial> [folder for screenshots]
```

Use a test phone or an emulator: it clears the app's data, turns airplane mode on, walks through the app, and turns airplane mode off again.

## Files

| file | what it does |
|---|---|
| `MainActivity.kt` | the window: web view, phone bars, keyboard, back button, links |
| `AppFiles.kt` | serves `app/` from the APK and refuses every other address |
| `Bridge.kt` | what the page can call, see [BRIDGE.md](BRIDGE.md) |
| `Listener.kt` | speech to text with the phone's recogniser |
| `Speaker.kt` | reading aloud with a voice that is already on the phone |
