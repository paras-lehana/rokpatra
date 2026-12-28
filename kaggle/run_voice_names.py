"""Does Shrutam-2 write down spoken medicine names? This private Kaggle job (one T4) makes the sound and the transcripts. It judges nothing.

1. Sooktam 2 says every sentence of data/voice_names.json in two voices. One take each, with a fixed seed: no take is thrown away or chosen.
   Voice a is the sample recording that comes with Sooktam 2 (deeper), voice b the one that comes with Shrutam-2 (higher).
2. Every take is saved twice with the same background noise under it (a hiss with a mains hum): very faint, as in a quiet room, and light, 15 dB below the
   voice. The files are what a phone sends: one channel, 16 bits, 16,000 samples a second, a short silence at both ends.
3. Shrutam-2 writes down each file, called the way rokpatra/readers.py calls it.

Output: transcripts.jsonl (one line per file, written at once), clips/*.wav, run.json. scripts/score_voice_names.py does the counting, on any PC.
The sentences are taken in a mixed order with a fixed seed, each once before any is said in its second voice, so a run that is cut short is still a fair sample.
The speech is made by a computer. It is clearer than a person in a shop, so a good result here is no proof for real voices.

Without the models:  python kaggle/run_voice_names.py --dry FOLDER     tones instead of speech, the written sentence instead of a transcript
"""
import argparse
import contextlib
import glob
import hashlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import time
import traceback
import wave
import zlib
from pathlib import Path

PACKAGES = ["transformers==4.56.2", "huggingface_hub==0.36.0", "vocos", "x-transformers", "torchdiffeq", "ema-pytorch", "hydra-core", "omegaconf", "cached_path",
            "pypinyin", "jieba", "pydub", "indic-unified-parser==1.0.6", "soundfile"]
if __name__ == "__main__" and os.path.isdir("/kaggle/input"):       # before numpy is loaded, because an install may bring another version of it
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *PACKAGES], check=True)
import numpy as np  # noqa: E402

LIST = r"""__LIST__"""                 # the push script puts data/voice_names.json here, because a Kaggle script is a single file
RATE = 16000
CONFIG = dict(seed=20261228, speed=0.95, speed_names=0.85,      # the voice box asks for the names "slowly"
              quiet_db=50, noise_db=15, voice_dbfs=-23, edge_seconds=0.3, budget_min=80, give_up_after=5)
NOISES = {"quiet": "quiet_db", "noisy": "noise_db"}
LANGUAGES = {"hi": "Hindi", "mr": "Marathi", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam", "kn": "Kannada", "or": "Odia", "bn": "Bengali", "gu": "Gujarati", "pa": "Punjabi"}
VOICES = {"a": ("sooktam/ref.wav", "सर, मैं तब से यह कह रहा हूँ कि मैंने अपना टिकट कैंसल कर दिया है, लेकिन अब तक मेरे पैसे वापस नहीं आए हैं। आप इस मामले को देखेंगे भी या नहीं?"),
          "b": ("shrutam/844424930324966-261-f.wav", "होली पर्व भारत में बहुसांस्कृतिक समाज के जीवंत रंगों का प्रतीक।")}
MODELS = {"speaks": "bharatgenai/sooktam2@6e5dd62f1672bea7911bdedda01c8aa6ac85b6cc", "writes": "bharatgenai/Shrutam-2@a540ff0337501b86fd9becae5c087d906ec22dff"}
# The large files are the output of the private kernel rokpatra-voice-weights, which checked their hashes. With "url" in a line (see the push script) a missing one is fetched.
FILES = json.loads(r"""[
 {"to": "sooktam/sooktam.safetensors", "size": 1344331880, "sha256": "e5d7cbda57c6748a88a59d3893af3738e4f97aa31fc946fbdd6e93f4e7f37fe7"},
 {"to": "sooktam/ref.wav", "size": 504398, "sha256": "e4d4e7df7bc1c11c746b7ea78fa3247740244212b99de5f82cddd5801cb212ec"},
 {"to": "shrutam/model-00001-of-00002.safetensors", "size": 4997061624, "sha256": "9ba843d5578602b5974951d1ba8846e1086e0da2e0dc72767c72329eeb0132da"},
 {"to": "shrutam/model-00002-of-00002.safetensors", "size": 2634381840, "sha256": "1ae7c3f47cb116f81039b62559eb38a37abcf09ea3618763e77cef6d33f1ec6a"},
 {"to": "shrutam/tokenizer.json", "size": 14113289, "sha256": "5d4c129eb61b2eb24838812aa48eeccc31a8af9fd0ec3b5d712a647ee36a5fc4"},
 {"to": "shrutam/844424930324966-261-f.wav", "size": 195464, "sha256": "4a7d84f23873dad73c4ac98f34dfb02aa8be2c2b6a4ef01d9121b0a489105639"}
]""")
STARTED = time.time()


def say(*words):
    print(f"[{time.time() - STARTED:6.0f}s]", *words, flush=True)


# ---------------------------------------------------------------- the list and the order of work
def sentences():
    text = LIST if not LIST.startswith("__") else (Path(__file__).resolve().parents[1] / "data/voice_names.json").read_text(encoding="utf-8")
    return json.loads(text)["sentences"]


def fingerprint(rows):
    """Ties the transcripts to the list they were made from. scripts/score_voice_names.py counts nothing when the list has changed since."""
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def plan(rows, seed):
    """[(sentence, voice)]: every sentence once, half of them in each voice, then every sentence in its other voice."""
    rows, voices = list(rows), list(VOICES)
    random.Random(seed).shuffle(rows)
    return [(row, voices[(i + turn) % len(voices)]) for turn in range(len(voices)) for i, row in enumerate(rows)]


# ---------------------------------------------------------------- sound
def level(sound):
    """How loud the voice is where there is a voice: the mean over the 20 ms pieces that are at most 40 dB below the loudest."""
    piece = RATE // 50
    power = (sound[:len(sound) // piece * piece].reshape(-1, piece) ** 2).mean(axis=1) if len(sound) >= piece else np.zeros(1)
    return float(np.sqrt(power[power >= power.max() * 1e-4].mean()))


def background(n, seed):
    """Hiss that is stronger in the low notes, and a mains hum, with a mean power of 1. The same seed gives the same noise."""
    draw = np.random.default_rng(seed)
    parts = np.fft.rfft(draw.standard_normal(n))
    hiss = np.fft.irfft(parts / np.sqrt(np.maximum(np.fft.rfftfreq(n, 1 / RATE), 50)), n)
    t = np.arange(n) / RATE
    hum = np.sin(2 * np.pi * 100 * t + draw.uniform(0, 6)) + 0.5 * np.sin(2 * np.pi * 200 * t + draw.uniform(0, 6))
    noise = hiss / hiss.std() + 0.3 * hum
    return noise / np.sqrt((noise ** 2).mean())


def both_copies(voice, seed, config=CONFIG):
    """{"quiet": sound, "noisy": sound}: the same take with the same noise at two strengths."""
    loud = 10 ** (config["voice_dbfs"] / 20)
    edge = np.zeros(int(config["edge_seconds"] * RATE))
    voice = np.concatenate([edge, np.asarray(voice, dtype=np.float64) * loud / level(voice), edge])
    noise = background(len(voice), seed) * loud
    return {name: np.clip(voice + noise * 10 ** (-config[key] / 20), -0.99, 0.99) for name, key in NOISES.items()}


def write_wav(path, sound):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(np.round(sound * 32767).astype("<i2").tobytes())


# ---------------------------------------------------------------- the run: knows nothing of the models
def run(out, rows, speak, hear, config=CONFIG, clock=lambda: time.time() - STARTED, more=None):
    """speak(text, language, voice, speed, seed) -> samples at 16 kHz; hear(path, language) -> text. Gives the content of run.json."""
    (out / "clips").mkdir(parents=True, exist_ok=True)
    work, in_a_row = plan(rows, config["seed"]), 0
    report = dict(speech="made by a computer (Sooktam 2), no person spoke", models=MODELS, config=config, list_sha256=fingerprint(rows), sentences=len(rows),
                  planned=len(work) * len(NOISES), written=0, failed=0, stopped=None, **more or {})
    with open(out / "transcripts.jsonl", "w", encoding="utf-8", newline="\n") as lines:
        def save(row):
            report["failed" if "failed" in row else "written"] += 1
            report["minutes"] = round(clock() / 60, 1)
            lines.write(json.dumps(row, ensure_ascii=False) + "\n")
            lines.flush()
            (out / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

        for number, (row, voice) in enumerate(work, 1):
            if clock() > config["budget_min"] * 60:
                report["stopped"] = "out of time"
                break
            seed, begin = zlib.crc32(f"{config['seed']} {row['id']} {voice}".encode()), time.time()
            who = {**row, "voice": voice}
            try:
                take = np.asarray(speak(row["text"], row["lang"], voice, config["speed_names" if row["kind"] == "names" else "speed"], seed))
                if not take.size or not np.isfinite(take).all() or level(take) < 1e-4:
                    raise ValueError("Sooktam 2 gave no sound")
                copies, said_in = both_copies(take, seed, config), round(time.time() - begin, 1)
            except Exception as why:
                for noise in NOISES:
                    save({**who, "noise": noise, "failed": f"speaking: {type(why).__name__}: {why}"[:300]})
                say(row["id"], voice, traceback.format_exc()[-600:])
                in_a_row += 1
            else:
                for noise, sound in copies.items():
                    clip, begin = f"clips/{row['id']}_{voice}_{noise}.wav", time.time()
                    about = {**who, "noise": noise, "clip": clip, "seconds": round(len(sound) / RATE, 2), "said_in": said_in}
                    try:
                        write_wav(out / clip, sound)
                        heard = hear(str(out / clip), row["lang"])
                        save({**about, "heard": heard, "heard_in": round(time.time() - begin, 1)})
                        in_a_row = 0
                    except Exception as why:
                        save({**about, "failed": f"listening: {type(why).__name__}: {why}"[:300]})
                        say(row["id"], voice, noise, traceback.format_exc()[-600:])
                        in_a_row += 1
                        continue
                    say(f"{number}/{len(work)}", row["id"], voice, noise, "|", row["text"], "|", heard)
            if in_a_row >= config["give_up_after"]:
                report["stopped"] = f"{in_a_row} failures in a row"
                break
    report["complete"] = report["written"] == report["planned"]
    report["minutes"] = round(clock() / 60, 1)
    (out / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    say("DONE", {k: report[k] for k in ("planned", "written", "failed", "stopped", "minutes")})
    return report


# ---------------------------------------------------------------- the models, only on Kaggle
def bring(file, folder):
    """Puts one large file in place: from the weights kernel, or by its short-lived link when the push script gave one."""
    to = Path(folder) / file["to"]
    to.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(to):
        to.unlink()
    here = glob.glob(f"/kaggle/input/**/voice_models/{file['to']}", recursive=True)
    if here:
        to.symlink_to(here[0])
        assert to.stat().st_size == file["size"], f"{file['to']} has the wrong size"
        return "from the weights kernel"
    if not file.get("url"):
        raise SystemExit(f"{file['to']} is not in the attached inputs. Attach the kernel rokpatra-voice-weights, or push with --links.")
    import urllib.request
    for attempt in range(6):
        have = to.stat().st_size if to.exists() else 0
        if have >= file["size"]:
            break
        try:
            ask = urllib.request.Request(file["url"], headers={"Range": f"bytes={have}-"} if have else {})
            with urllib.request.urlopen(ask, timeout=120) as source, open(to, "ab") as target:
                shutil.copyfileobj(source, target, 1 << 22)
        except Exception as why:
            say(file["to"], "attempt", attempt + 1, type(why).__name__)            # never the link itself
            time.sleep(3)
    with open(to, "rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == file["sha256"], f"{file['to']} failed its checksum"
    return "downloaded"


def load_models():
    """(speak, hear, facts for run.json). The same steps as the job that made the voice clips of the app."""
    temp = "/kaggle/temp" if os.path.isdir("/kaggle/temp") else "/tmp"
    small = os.path.dirname(glob.glob("/kaggle/input/**/voice_lines.json", recursive=True)[0])          # code and small files of both models
    for name in ("sooktam", "shrutam"):
        shutil.copytree(f"{small}/{name}", f"{temp}/{name}", dirs_exist_ok=True)
    say("model files:", {f["to"]: bring(f, temp) for f in FILES})
    import soundfile
    import torch
    import torchaudio
    if not torch.cuda.is_available():
        raise SystemExit("No graphics card in this session. Push with --accelerator NvidiaTeslaT4.")

    def load(path, *_, **__):                                                   # newer torchaudio needs an extra decoder; plain wav files do not
        sound, rate = soundfile.read(path, dtype="float32", always_2d=True)
        return torch.from_numpy(sound.T.copy()), rate
    torchaudio.load = load
    open(f"{temp}/sooktam/src/f5_tts/__init__.py", "a").close()
    sys.path.insert(0, f"{temp}/sooktam/src")
    from f5_tts.api import F5TTS
    from transformers import AutoModel, AutoTokenizer
    speaker = F5TTS(model="F5TTS_v1_Base", ckpt_file=f"{temp}/sooktam/sooktam.safetensors", vocab_file=f"{temp}/sooktam/vocab.txt", device="cuda:0")
    say("Sooktam 2 is ready")
    card = f"cuda:{torch.cuda.device_count() - 1}"                              # the second card when there are two; both models fit on one
    listener = AutoModel.from_pretrained(f"{temp}/shrutam", trust_remote_code=True, torch_dtype=torch.float32).to(card).eval()
    tokenizer = AutoTokenizer.from_pretrained(f"{temp}/shrutam")
    say("Shrutam-2 is ready on", card)

    def speak(text, lang, voice, speed, seed):
        path, words = VOICES[voice]
        with contextlib.redirect_stdout(io.StringIO()):                        # it prints the sample's text at every call
            sound, rate, _ = speaker.infer(ref_file=f"{temp}/{path}", ref_text=words, gen_text=text, tokenizer="cls", cls_language=LANGUAGES[lang].lower(),
                                           seed=seed % 2**31, speed=speed, show_info=lambda *_, **__: None)
        return torchaudio.functional.resample(torch.from_numpy(np.asarray(sound, dtype=np.float32)), rate, RATE).numpy()

    def hear(path, lang):
        said = listener.transcribe(path, prompts=f"Transcribe speech to {LANGUAGES[lang]} text.", tokenizer=tokenizer)
        return str(said[0] if isinstance(said, (list, tuple)) else said).strip()

    sample = hear(f"{temp}/{VOICES['b'][0]}", "hi")
    say("Shrutam-2 on its own sample:", sample)
    return speak, hear, dict(sample=dict(heard=sample, wanted=VOICES["b"][1]), cards=[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
                             python=sys.version.split()[0], torch=torch.__version__, numpy=np.__version__)


def pretend(rows):
    """Stand-ins for the dry run: a tone as long as the sentence would take, and the sentence itself as what was heard."""
    texts = {r["id"]: r["text"] for r in rows}

    def speak(text, lang, voice, speed, seed):
        t = np.arange(int(RATE * (0.4 + len(text) * 0.06 / speed))) / RATE
        return 0.2 * np.sin(2 * np.pi * (156 if voice == "a" else 276) * t) * (np.sin(2 * np.pi * 2 * t) > -0.6)
    return speak, lambda path, lang: texts[Path(path).name.split("_")[0]], dict(dry="no model was used: these transcripts are the written sentences")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry", metavar="FOLDER", help="no models: write everything to this folder")
    ap.add_argument("--budget-min", type=float, default=CONFIG["budget_min"], help="stop after so many minutes, counted from the start of the script")
    a, _ = ap.parse_known_args(argv)                                            # Kaggle may add arguments of its own
    rows, config = sentences(), dict(CONFIG, budget_min=a.budget_min)
    speak, hear, more = pretend(rows) if a.dry else load_models()
    report = run(Path(a.dry or "/kaggle/working"), rows, speak, hear, config, more=more)
    if not report["written"]:
        raise SystemExit("nothing was written down")


if __name__ == "__main__":
    main()
