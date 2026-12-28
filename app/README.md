# The app

Plain HTML, CSS and JavaScript modules. No framework, no other hosts, no trackers. Serve this folder from any web server over https (or localhost).

```
node app/build.mjs                    after any change here, in registry/registry.json, app/proof/ or app/audio/
node --test "tests/app/*.test.mjs"    words, lookup cases, and the same answers as rokpatra/lookup.py
node tests/app/browser.cjs [part]     real-browser checks; see the first lines of that file
```

`build.mjs` copies the registry in and writes `assets.json` and `precache.js` with a version made from the file contents. Phones fetch the new version once, then work offline.

| File | What it does |
|---|---|
| `engine.js` | The lookup. Mirrors `rokpatra/lookup.py` and `rokpatra/drugs.py` |
| `app.js` | Screens and buttons |
| `strings.js`, `strings-drafts.js` | Every word on the screen. English and Hindi; ten machine drafts, loaded when picked |
| `steps.js` | One step of an order's history in words, English and Hindi; the site and `work/` use it too |
| `amounts.js` | ".5 mg" becomes "0.5 mg" before the lookup reads it; for everything typed, spoken or pasted |
| `samples.js` | The sample packs (drawings) and notices (page cuts) |
| `voicebox.js`, `voice.js`, `heard.js`, `spoken.js` | Speech in: the box, the recogniser, the heard sentence as questions, names by sound (mirrors `rokpatra/spoken.py`) |
| `speak.js` | Read aloud: recorded clips, then the phone's voice, then the browser's |
| `packbox.js`, `packcode.js` | The code on a pack: the box, and what its text says |
| `watch.js`, `watchlist.js` | The watch list. `watchlist.js` is a copy of `work/lib/watchlist.js`, written by `build.mjs`; change it there |
| `server.js`, `reader.js`, `record.js` | Only beside a RokPatra server: finding it, the page reader, sound for Shrutam-2 |
| `native.js` | The bridge of the Android app, see `android/BRIDGE.md` |
| `sw.js` | Offline copy: the app on install, proof pages and the chosen language's audio in the background |

**Recorded voice:** put files at `audio/<lang>/<key>.mp3`. Keys are those of `data/voice_lines.json`: `result_prohibited`, `result_suspended`, `result_restricted`, `result_depends`, `result_similar`, `result_lifted`, `result_stayed`, `result_unknown`, `result_person`, `result_notfound`, `result_more`, `safety`. Languages: en hi bn ta te mr gu kn ml pa or. The voice run's own `voice_report.json` goes to `audio/voice_report.json`. `build.mjs` takes a clip only when that report says `ok: true` for it, its text is still the sentence in `data/voice_lines.json`, and no "not" was lost; it prints every clip it leaves out. Without clips the phone's own voice is used. Clips alone are played only when the fixed sentences are the whole truth, so "not found" always needs a voice for its date.

**A server beside the app:** the app looks for `../api/v1/health` only when its own address ends in `/app/`. Then "Read a gazette page", Shrutam-2 and the links to the rooms appear if they are really there. Everywhere else, and in the Android app, nothing on the screen mentions them.

**Font:** Eczar, SIL Open Font License, see `fonts/OFL-Eczar.txt`.
