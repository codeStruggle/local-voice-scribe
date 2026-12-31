"""Transcribes one job directory. Runs as its own process: memory is freed afterwards and a job can be cancelled."""
import json, os, subprocess, sys, time
from pathlib import Path

import numpy as np

SR = 16000
MODELS = Path(os.environ.get("MODELS_DIR", "/models"))
THREADS = max(1, int(os.environ.get("THREADS", "3")))
GAP = SR // 2          # silence between joined files
MAX_SEG = 25.0         # longest piece given to the recogniser (seconds)
ENDS = "。！？!?"


def write_json(path: Path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    os.replace(tmp, path)


class Progress:
    def __init__(self, path):
        self.path, self.last = path, 0.0

    def __call__(self, stage, frac):
        now = time.time()
        if now - self.last > 0.5 or frac >= 1:
            self.last = now
            write_json(self.path, {"stage": stage, "frac": round(min(1.0, max(0.0, frac)), 4)})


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
        raise ValueError("这个文件里没有可用的声音，或格式不支持" + (f"（{err.splitlines()[-1][:160]}）" if err else ""))
    return n


def diarize(x, speakers, report):
    import sherpa_onnx as s
    cfg = s.OfflineSpeakerDiarizationConfig(
        segmentation=s.OfflineSpeakerSegmentationModelConfig(
            pyannote=s.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(MODELS / "segmentation.onnx")),
            num_threads=THREADS),
        embedding=s.SpeakerEmbeddingExtractorConfig(model=str(MODELS / "speaker.onnx"), num_threads=THREADS),
        clustering=s.FastClusteringConfig(num_clusters=speakers if speakers > 0 else -1, threshold=0.8),
        min_duration_on=0.3, min_duration_off=0.5)
    sd = s.OfflineSpeakerDiarization(cfg)

    def cb(done, total):
        report(done / max(1, total))
        return 0
    res = sd.process(x, callback=cb).sort_by_start_time()
    return [(r.start, r.end, int(r.speaker)) for r in res]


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
            out.append((a.start / SR, (a.start + len(a.samples)) / SR, 0))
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
    """Cut a..b (seconds) at the quietest spots so that no piece is longer than MAX_SEG."""
    out = []
    while b - a > MAX_SEG:
        lo, hi, f = int((a + MAX_SEG * 0.55) * SR), int((a + MAX_SEG) * SR), SR // 10
        y = pcm[lo:hi].astype(np.float32)
        k = len(y) // f
        e = np.square(y[:k * f].reshape(k, f)).mean(1)
        cut = (lo + int(e.argmin()) * f + f // 2) / SR
        out.append((a, cut))
        a = cut
    out.append((a, b))
    return out


def plan(turns, pcm, bounds):
    """Turns -> pieces to recognise: no overlaps, joined per speaker, never across a file border."""
    clean, end = [], 0.0
    for a, b, spk in sorted(turns):
        if a < end:                        # two people at once: share the overlap
            if b <= end:
                continue
            a = (a + end) / 2
            if clean:
                clean[-1][1] = max(clean[-1][0] + 0.2, min(clean[-1][1], a))
        if b - a < 0.25:
            continue
        for fa, fb in bounds:
            s, e = max(a, fa), min(b, fb)
            if e - s >= 0.2:
                clean.append([s, e, spk, fa])
        end = max(end, b)
    merged = []
    for t in clean:
        m = merged[-1] if merged else None
        if m and m[2] == t[2] and m[3] == t[3] and t[0] - m[1] < 1.0 and t[1] - m[0] <= MAX_SEG:
            m[1] = t[1]
        else:
            merged.append(t)
    out = []
    for a, b, spk, fa in merged:
        fb = next(e for s, e in bounds if s == fa)
        a, b = max(a - 0.12, fa), min(b + 0.12, fb)
        out += [(s, e, spk) for s, e in split_long(pcm, a, b)]
    return out


def cues(tokens, times, offset, end):
    """Sentence-sized pieces with times, for subtitles."""
    out, buf, start = [], "", None
    for i, tok in enumerate(tokens):
        t = tok.replace("▁", " ")
        if start is None:
            start = times[i]
        buf += t
        last = t.strip()[-1:] if t.strip() else ""
        if last and (last in ENDS or (last in "，,、；;" and len(buf) >= 14) or len(buf) >= 60 and not last.isascii()):
            nxt = times[i + 1] if i + 1 < len(times) else end - offset
            out.append([round(offset + start, 2), round(offset + max(nxt, start + 0.3), 2), buf.strip()])
            buf, start = "", None
    if buf.strip():
        out.append([round(offset + start, 2), round(end, 2), buf.strip()])
    return out


def run(job: Path):
    import sherpa_onnx as s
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
        raise ValueError("这些文件里都没有可用的声音，或格式不支持")
    report("encode", 1)
    pcm = np.memmap(pcm_path, np.int16, "r")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i",
                    str(pcm_path), "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart", str(job / "audio.m4a")], check=True)

    want = int(meta.get("speakers", 0))    # 0 automatic, 1 do not separate, n fixed
    if want == 1:
        turns = vad(pcm, lambda f: report("vad", f))
    else:
        x = pcm.astype(np.float32) / 32768
        turns = diarize(x, want, lambda f: report("speakers", f))
        del x
    pieces = plan(turns, pcm, real)

    rec = s.OfflineRecognizer.from_sense_voice(
        model=str(MODELS / "sense-voice" / "model.int8.onnx"), tokens=str(MODELS / "sense-voice" / "tokens.txt"),
        num_threads=THREADS, use_itn=True, language=meta.get("language", "auto"))
    order, segs = {}, []
    for k, (a, b, spk) in enumerate(pieces):
        st = rec.create_stream()
        st.accept_waveform(SR, pcm[int(a * SR):int(b * SR)].astype(np.float32) / 32768)
        rec.decode_stream(st)
        r = st.result
        text = r.text.strip()
        if any(c.isalnum() for c in text):
            fi = next((i for i, x in enumerate(bounds) if x and x[0] <= (a + b) / 2 <= x[1] + 0.5), 0)
            segs.append({"start": round(a, 2), "end": round(b, 2), "speaker": order.setdefault(spk, len(order)),
                         "file": fi, "text": text, "cues": cues(r.tokens, r.timestamps, a, b)})
        report("asr", (k + 1) / len(pieces))
    write_json(job / "result.json", {
        "segments": segs, "duration": round(real[-1][1], 2), "skipped": skipped,
        "starts": [b[0] if b else None for b in bounds],
        "speakers": {str(i): f"说话人 {i + 1}" for i in range(len(order))} if want != 1 else {}})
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
        write_json(job / "error.json", {"error": str(e) if isinstance(e, ValueError) else f"转写出错：{type(e).__name__}: {e}"[:300]})
        sys.exit(1)
