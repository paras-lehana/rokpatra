# The bridge between the page and the phone

Inside the Android app the page has one extra object, `window.RokPatraNative`. In a browser it is missing.
Check for it **before** the browser's own speech: the web view has a `webkitSpeechRecognition` that should not be used here, and no `speechSynthesis` at all.

```js
const native = window.RokPatraNative;   // undefined in a browser
```

## Calls

| call | gives back | what it does |
|---|---|---|
| `listen(lang)` | a number, the id of this call | Listens once. `lang` is a full tag: `en-IN`, `hi-IN`, `ta-IN`. The first time, Android asks for the microphone. |
| `stopListening()` | nothing | Ends listening. The words so far are dropped. |
| `speak(text, lang)` | a number, the id of this call | Reads up to 4,000 letters aloud. `lang` is `en`, `hi`, `ta` ... A second call ends the first. |
| `stopSpeaking()` | nothing | Ends reading. |
| `share(text)` | nothing | Opens the phone's share sheet with this text. Throws when it is longer than 10,000 letters. |
| `appInfo()` | a JSON string | `{"version":"0.1.0","android":36,"canListen":true}`. Hide the microphone when `canListen` is false. |

Pass strings only. Use `native.speak(...)`, not `const { speak } = native`: the calls must stay on the object.

## Events

The page sets one function. It receives one JSON string per event.

```js
window.onRokPatraNative = json => {
  const event = JSON.parse(json);   // { type, id, state, ... }
};
```

`id` is the number the call gave back. Ignore events with an older id.
**Every `listen` and every `speak` ends with exactly one `done` or one `fail`.**

| type | state | extra fields | meaning |
|---|---|---|---|
| `listen` | `ready` | `onDevice` | The microphone is open. `true`: the sound stays on the phone. `false`: the phone's speech service may send it over the network, so say that. |
| `listen` | `partial` | `text` | Words so far. |
| `listen` | `done` | `text`, `others` | The best guess, and a list of up to 4 other guesses. Look for medicine names in all of them. |
| `listen` | `fail` | `reason` | See below. |
| `speak` | `start` | | The voice has begun. |
| `speak` | `done` | | The text was read to the end. |
| `speak` | `fail` | `reason` | See below. |

| reason | from | what to tell the person |
|---|---|---|
| `not-allowed` | listen | The microphone is blocked. Type the names. |
| `no-speech` | listen | No words were caught. Try again. |
| `no-language` | listen | This phone cannot listen in this language, or not without a network. Type the names. |
| `network` | listen | Speech needs a network on this phone. Type the names. |
| `not-available` | listen | This phone has no speech service. Type the names. |
| `no-voice` | speak | This phone has no voice for this language. |
| `stopped` | both | Nothing if the page asked for it or began a newer call. It also comes when the person leaves the app: then offer to try again. |
| `error` | both | It did not work, or Android ended the speech service. Try again. |

What was heard is only a suggestion. The person confirms every name on the screen.

After `no-language` for `en-IN`, trying `en-US` once is reasonable: many phones have it installed, and the names are confirmed by hand anyway.

## How the page uses it

`app/native.js` holds the one helper, `app/voice.js` and `app/speak.js` use it, and `tests/app/browser.cjs native` checks all of it with a stand-in for the bridge. In short:

```js
// one place that hands events to whoever made the call
const waiting = new Map();
window.onRokPatraNative = json => {
  const event = JSON.parse(json);
  waiting.get(event.id)?.(event);
  if (event.state === 'done' || event.state === 'fail') waiting.delete(event.id);
};

// voice.js: listen({ partial, done, fail }) gives back a stop function
const id = native.listen('en-IN');
waiting.set(id, e => {
  if (e.state === 'partial') partial(e.text);
  if (e.state === 'done') done(e.text);
  if (e.state === 'fail') fail(e.reason);   // also "stopped" when the person left the app, or the dialog says "Listening" for ever
});
return () => { waiting.delete(id); native.stopListening(); };

// speak.js: say(text, lang) as a promise
const say = (text, lang) => new Promise((ok, no) => {
  waiting.set(native.speak(text, lang), e => { if (e.state === 'done') ok(); if (e.state === 'fail') no(e.reason); });
});
```

An event never arrives before the call has given back its id, so setting `waiting` right after the call is early enough.

Four more places need the phone's answer instead of the web view's:

- `voiceSupported()` in `voice.js`: `JSON.parse(native.appInfo()).canListen`.
- `readAloud()` in `speak.js` looks for a browser voice first and would always stop with `no-voice`. In the app set `voice = true` there and let `say` find out.
- The `catch` at the end of `readAloud()` must pass the reason on: `catch (why) { over(why === 'no-voice' ? why : 'stopped'); }`. Otherwise a missing voice is silent.
- `stopReading()` must also call `native.stopSpeaking()`.

## Two more things the page should do inside the app

- Skip the service worker: `if (window.RokPatraNative) { ready = true; drawFresh(); return; }` at the top of `setupSW()`. Every file is already in the app, and `sw.js` and `precache.js` are left out of it on purpose. Without this line nothing breaks, but the page never says "works without a network".
- All proof pages are in the app too, so "saved pages" can show the full number at once.

## Who may use it

Only the page at `https://rokpatra.invalid/`, which is the `app/` folder inside the APK. Every other address is refused before it loads, and the bridge ignores calls when any other page is open. `https` links open in the phone's browser; every other kind of link does nothing.
