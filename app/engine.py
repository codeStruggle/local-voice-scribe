"""Transcribes one job directory. Runs as its own process: memory is freed afterwards and a job can be cancelled."""
import json, os, re, subprocess, sys, time
from pathlib import Path

import numpy as np

import speakers

SR = 16000
MODELS = Path(os.environ.get("MODELS_DIR", "/models"))
THREADS = max(1, int(os.environ.get("THREADS", "3")))
GAP = SR // 2          # silence between joined files
MAX_SEG = 20.0         # longest piece given to the recogniser (seconds)
ENDS = "。！？!?"


def write_json(path: Path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    os.replace(tmp, path)


class Progress:
    def __init__(self, path):
        self.path, self.last = path, 0.0

    def __call__(self, stage, frac, left=None):
        now = time.time()
        if now - self.last > 0.5 or frac >= 1 or frac == 0:
            self.last = now
            write_json(self.path, {"stage": stage, "frac": round(min(1.0, max(0.0, frac)), 4),
                                   "left": None if left is None else round(left)})


def is_silk(path: Path):
    with open(path, "rb") as f:
        return b"#!SILK_V3" in f.read(12)


def decode(src: Path, out):
    """Append src as 16 kHz mono s16 to the open file `out`; returns the number of samples."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    tmp = None
    if is_silk(src):                       # WeChat / QQ voice message
        import pilk
        tmp = src.with_suffix(".pcm")
        pilk.decode(str(src), str(tmp), pcm_rate=24000)
        cmd += ["-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(tmp)]
    else:
        cmd += ["-protocol_whitelist", "file,pipe", "-i", str(src)]
    cmd += ["-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "pipe:1"]
    before = out.tell()
    p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.PIPE)
    err = p.communicate()[1].decode("utf-8", "replace").strip()
    out.seek(0, os.SEEK_END)
    n = (out.tell() - before) // 2
    if tmp:
        tmp.unlink(missing_ok=True)
    if n < SR // 10:
        raise ValueError("no_audio" + (":" + err.splitlines()[-1][:160] if err else ""))
    return n


def vad(pcm, report):
    import sherpa_onnx as s
    c = s.VadModelConfig()
    c.silero_vad.model = str(MODELS / "vad.onnx")
    c.silero_vad.threshold = 0.4
    c.silero_vad.min_silence_duration = 0.4
    c.silero_vad.min_speech_duration = 0.2
    c.silero_vad.max_speech_duration = 20
    c.sample_rate = SR
    v = s.VoiceActivityDetector(c, buffer_size_in_seconds=60)
    w, out, n = c.silero_vad.window_size, [], len(pcm)

    def drain():
        while not v.empty():
            a = v.front
            out.append((a.start / SR, (a.start + len(a.samples)) / SR))
            v.pop()
    for i in range(0, n - w + 1, w):
        v.accept_waveform(pcm[i:i + w].astype(np.float32) / 32768)
        if i % (w * 64) == 0:
            drain()
            report(i / n)
    v.flush()
    drain()
    return out


def split_long(pcm, a, b):
    """Cut a..b (seconds) in the quietest pauses so that no piece is longer than MAX_SEG.
    The last value tells whether the speaker goes on in the next piece."""
    out = []
    while b - a > MAX_SEG:
        lo, hi, f = int((a + MAX_SEG * 0.45) * SR), int((a + MAX_SEG) * SR), SR // 10
        y = pcm[lo:hi].astype(np.float32)
        k = len(y) // f
        e = np.square(y[:k * f].reshape(k, f)).mean(1)
        if k >= 4:                               # a pause of 0.4 s beats a short gap between two syllables
            e = np.convolve(np.pad(np.sqrt(e), (1, 2), "edge"), np.ones(4) / 4, "valid")
        cut = (lo + int(e.argmin()) * f + f // 2) / SR
        out.append((a, cut, True))
        a = cut
    out.append((a, b, False))
    return out


def plan(speech, pcm, bounds):
    """Speech -> pieces to recognise: neighbours joined up to MAX_SEG, never across a file border."""
    merged = []
    for a, b in speech:
        for fa, fb in bounds:
            x, y = max(a, fa), min(b, fb)
            if y - x < 0.2:
                continue
            m = merged[-1] if merged else None
            if m and m[2] == fa and x - m[1] < 1.0 and y - m[0] <= MAX_SEG:
                m[1] = y
            else:
                merged.append([x, y, fa, fb])
    return [p for a, b, fa, fb in merged for p in split_long(pcm, max(a - 0.12, fa), min(b + 0.12, fb))]


def recogniser(kind, language):
    import sherpa_onnx as s
    if kind == "fast":
        d = MODELS / "sense-voice"
        return s.OfflineRecognizer.from_sense_voice(model=str(d / "model.int8.onnx"), tokens=str(d / "tokens.txt"),
                                                    num_threads=THREADS, use_itn=True, language=language)
    d = MODELS / "qwen3-asr"
    return s.OfflineRecognizer.from_qwen3_asr(
        conv_frontend=str(d / "conv_frontend.onnx"), encoder=str(d / "encoder.int8.onnx"),
        decoder=str(d / "decoder.int8.onnx"), tokenizer=str(d / "tokenizer"), num_threads=THREADS,
        max_total_len=1024, max_new_tokens=400)


def recognise(rec, pcm, a, b):
    st = rec.create_stream()
    st.accept_waveform(SR, pcm[int(a * SR):int(b * SR)].astype(np.float32) / 32768)
    rec.decode_stream(st)
    return st.result


def letters(text):
    return [c.lower() for c in text if c.isalnum()]


def plausible(text, hint, seconds):
    """The accurate model writes freely; reject text that cannot belong to this piece of audio."""
    n, h = len(letters(text)), len(letters(hint))
    if n == 0 or n > max(12, 25 * seconds) or n > 3 * h + 12:
        return False
    if h >= 12 and n < 0.4 * h:                    # stopped in the middle
        return False
    return not re.search(r"(.{2,12}?)\1{7,}", text)  # caught in a loop


def char_times(text, tokens, times, length):
    """A time for every character of `text`, taken from the fast model, which reports when it heard each token."""
    from difflib import SequenceMatcher
    known = []
    for i, tok in enumerate(tokens):
        t0, t1 = times[i], times[i + 1] if i + 1 < len(times) else min(length, times[i] + 0.3)
        cs = [c for c in tok.lower() if c.isalnum()]
        known += [(c, t0 + (t1 - t0) * k / len(cs)) for k, c in enumerate(cs)]
    pos = [i for i, c in enumerate(text) if c.isalnum()]
    xs, ys = [], []
    match = SequenceMatcher(None, letters(text), [c for c, _ in known], autojunk=False)
    for m in match.get_matching_blocks():
        for k in range(m.size):
            xs.append(pos[m.a + k])
            ys.append(known[m.b + k][1])
    lo, hi = (known[0][1], known[-1][1] + 0.2) if known else (0.0, length)
    if not xs or xs[0] > 0:
        xs, ys = [0] + xs, [min(lo, *ys) if ys else lo] + ys
    if xs[-1] < len(text):
        xs, ys = xs + [len(text)], ys + [max(hi, ys[-1])]
    return np.maximum.accumulate(np.interp(range(len(text) + 1), xs, ys))


def is_end(text, i, marks):
    c = text[i]
    if c in marks:
        return True
    # a full stop or comma of a Latin script needs a space behind it, so that 3.5 and 1,000 stay whole
    return (c == "." or c == "," and "," in marks) and text[i + 1:i + 2] in ("", " ") and text[max(0, i - 2):i].isalnum()


def width(text):
    """Chinese characters count double, so that limits fit both scripts."""
    return sum(1 if c.isascii() else 2 for c in text)


def split_text(text, marks, least, most, comma=None):
    """Start and end positions of sentence-like parts, at least `least` wide. From the width `comma` on, a comma is
    enough; only very long parts are cut elsewhere."""
    out, start = [], 0
    for i in range(len(text)):
        w = width(text[start:i + 1])
        if is_end(text, i, marks) and w >= least or comma and w >= comma and is_end(text, i, marks + "，,；;") or w >= most and not (text[i].isascii() and text[i].isalnum()):
            if letters(text[i + 1:]):
                out.append((start, i + 1))
                start = i + 1
    out.append((start, len(text)))
    if len(out) > 1 and width(text[out[-1][0]:]) < least // 2:      # no tiny leftover at the end
        out[-2:] = [(out[-2][0], out[-1][1])]
    return out


def sentences(text, t):
    """[(start, end, text, cues)]: one entry per sentence, each with subtitle-sized cues. t: absolute time per character."""
    def span(a, b):
        return round(float(t[a]), 2), round(float(t[b]), 2)
    out = []
    for a, b in split_text(text, ENDS, 24, 200, 60):
        part = text[a:b]
        cs = [[*span(a + x, a + y), part[x:y].strip()] for x, y in split_text(part, ENDS + "，,；;、：", 28, 60)]
        out.append((*span(a, b), part.strip().lstrip("，,、。；;").strip(), cs))
    return out


def segments(job: Path, want):
    """Build the transcript from the recognised words and the voice prints. Fast: no audio is needed."""
    words = json.loads((job / "words.json").read_text("utf-8"))
    line = np.zeros(int(words["duration"] * 10) + 2, int)
    if want != 1 and (job / "voices.npz").exists():
        v = np.load(job / "voices.npz")
        # music and noises have a "voice" too: compare only where words were recognised
        spoken = np.sort([t for p in words["pieces"] for c, t in zip(p["text"], p["times"]) if c.isalnum()])
        starts = v["starts"]
        said = np.searchsorted(spoken, starts + speakers.WIN) - np.searchsorted(spoken, starts) >= 2
        line = speakers.timeline(starts[said], v["prints"][said].astype(np.float32), want, words["duration"])
    order, segs = {}, []
    for p in words["pieces"]:
        for a, b, spk in speakers.by_speaker(p["text"], p["times"], line):
            who = order.setdefault(spk, len(order))
            for start, stop, part, cs in sentences(p["text"][a:b], p["times"][a:b + 1]):
                cs[0][2] = cs[0][2].lstrip("，,、。；;").strip()
                segs.append({"start": start, "end": stop, "speaker": who, "file": p["file"], "text": part, "cues": cs})
    return segs, {str(i): "" for i in range(len(order))} if want != 1 else {}


def run(job: Path):
    meta = json.loads((job / "job.json").read_text("utf-8"))
    report = Progress(job / "progress.json")
    report("decode", 0)
    files, bounds, pos = meta["files"], [], 0
    skipped = []
    pcm_path = job / "audio.pcm"
    with open(pcm_path, "wb") as out:
        for i, f in enumerate(files):
            try:
                n = decode(job / f"src_{i}", out)
            except Exception as e:
                if len(files) == 1:
                    raise
                out.truncate(pos * 2)
                out.seek(pos * 2)
                skipped.append(f["name"])
                bounds.append(None)
                continue
            bounds.append((pos / SR, (pos + n) / SR))
            out.write(b"\0\0" * GAP)
            pos += n + GAP
            report("decode", (i + 1) / len(files))
    real = [b for b in bounds if b]
    if not real:
        raise ValueError("no_audio")
    report("encode", 1)
    pcm = np.memmap(pcm_path, np.int16, "r")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i",
                    str(pcm_path), "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart", str(job / "audio.m4a")], check=True)

    want = int(meta.get("speakers", 0))    # 0 automatic, 1 do not separate, n fixed
    speech = vad(pcm, lambda f: report("vad", f))
    if want != 1:
        starts, prints = speakers.voice_prints(pcm, speech, str(MODELS / "speaker.onnx"), THREADS, lambda f: report("speakers", f))
        np.savez_compressed(job / "voices.npz", starts=starts, prints=prints.astype(np.float16))
    pieces = plan(speech, pcm, real)

    # The fast model always runs: it finds out where there is speech and when each word was said
    accurate = meta.get("engine", "accurate") == "accurate"
    rec, heard = recogniser("fast", meta.get("language", "auto")), []
    for k, (a, b, _) in enumerate(pieces):
        r = recognise(rec, pcm, a, b)
        heard.append((r.text.strip(), list(r.tokens), list(r.timestamps)))
        report("listen" if accurate else "asr", (k + 1) / len(pieces))
    del rec
    texts = [h[0] for h in heard]
    if accurate:
        todo = [k for k, t in enumerate(texts) if letters(t)]
        rec = recogniser("accurate", None) if todo else None
        total, done, started = sum(pieces[k][1] - pieces[k][0] for k in todo), 0.0, time.time()
        report("asr", 0)
        for k in todo:
            a, b, _ = pieces[k]
            text = recognise(rec, pcm, a, b).text.strip()
            if plausible(text, texts[k], b - a):
                texts[k] = text
            done += b - a
            report("asr", done / total, (time.time() - started) * (total / done - 1))
        del rec
    words = []
    for (a, b, more), text, (_, tokens, times) in zip(pieces, texts, heard):
        if not letters(text):
            continue
        if more and text[-1] in "。.":           # cut in the middle of a sentence
            text = text[:-1]
        fi = next((i for i, x in enumerate(bounds) if x and x[0] <= (a + b) / 2 <= x[1] + 0.5), 0)
        t = a + char_times(text, tokens, times, b - a)
        t[-1] = max(t[-1], min(b, t[-1] + 0.4))
        words.append({"file": fi, "text": text, "times": [round(float(x), 2) for x in t]})
    write_json(job / "words.json", {"duration": round(len(pcm) / SR, 2), "pieces": words})
    segs, names = segments(job, want)
    write_json(job / "result.json", {
        "segments": segs, "duration": round(real[-1][1], 2), "skipped": skipped,
        "starts": [b[0] if b else None for b in bounds], "speakers": names, "count": want, "edited": False})
    del pcm
    pcm_path.unlink(missing_ok=True)


if __name__ == "__main__":
    job = Path(sys.argv[1])
    try:
        run(job)
    except Exception as e:
        (job / "audio.pcm").unlink(missing_ok=True)
        if not isinstance(e, ValueError):
            import traceback
            traceback.print_exc()
        write_json(job / "error.json", {"error": str(e) if isinstance(e, ValueError) else f"failed:{type(e).__name__}: {e}"[:300]})
        sys.exit(1)
