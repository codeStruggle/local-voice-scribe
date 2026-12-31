"""Looks for newer speech models, compares them with the one in use and writes a report.

Run monthly by .github/workflows/model-check.yml. Nothing is changed automatically.
Usage: check_models.py REPORT.md [--again DATE]   (--again: compare a version that was already reviewed)
Prints key=value lines for the workflow: title=..., or nothing if there is no news.
"""
import datetime as dt, hashlib, json, os, re, sys, tarfile, tempfile, time, urllib.request, wave
from pathlib import Path

REVIEWED = {"2025-09-09"}      # compared by hand and rejected: writes no punctuation
DOCKERFILE = (Path(__file__).parent.parent / "Dockerfile").read_text()
CURRENT = re.search(r"sense-voice-zh-en-ja-ko-yue-int8-(\d{4}-\d\d-\d\d)", DOCKERFILE)[1]
DOWNLOAD = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-{}"
SPOKEN = {   # file -> (language, what is said)
    "zh.wav": ("zh", "开放时间早上9点至下午5点。"),
    "yue.wav": ("yue", "呢几个字都表达唔到，我想讲嘅意思。"),
    "en.wav": ("en", "The tribal chieftain called for the boy and presented him with 50 pieces of gold."),
    "four.wav": ("zh", "这是一个测试说话人日志的音频。下面我们来播放一些测试音频。非常累的时候，就会站在阳台上吹吹风，"
                       "看远处的灯火明明暗暗。和你们一起走过很多很多的路，坚持到底。我们下面播放一条雷军的测试音频。"
                       "这是我第四次办年度演讲。今天呢，我就先和大家聊聊五大往事。我没有停下对非凡的追求。这个就是所有的测试音频。"),
}


def fetch(url, api=False):
    h = {"User-Agent": "local-voice-scribe"}
    if api and os.environ.get("GH_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=300) as r:
                return r.read()
        except OSError:
            if i == 3:
                raise
            time.sleep(5 * (i + 1))


def assets(tag):
    api = "https://api.github.com/repos/k2-fsa/sherpa-onnx/releases"
    rid = json.loads(fetch(f"{api}/tags/{tag}", True))["id"]
    out, page = [], 1
    while True:
        part = json.loads(fetch(f"{api}/{rid}/assets?per_page=100&page={page}", True))
        out += part
        if len(part) < 100:
            return out
        page += 1


def changed_downloads():
    """The image build stops if a pinned file was replaced or removed; better to hear of it here."""
    bad = []
    pinned = dict((n, h) for h, n in re.findall(r'"([0-9a-f]{64})  ([\w./-]+)"', DOCKERFILE))
    for local, url in (("vad.onnx", "asr-models/silero_vad.onnx"),
                       ("speaker.onnx", re.search(r"\$B/(speaker-recongition-models/\S+\.onnx)", DOCKERFILE)[1])):
        try:
            if hashlib.sha256(fetch(f"{DOWNLOAD}/{url}")).hexdigest() != pinned[local]:
                bad.append(f"`{url}`")
        except OSError:
            bad.append(f"`{url}`（无法下载）")
    return bad


def load(folder, date):
    name = NAME.format(date)
    archive = folder / (name + ".tar.bz2")
    archive.write_bytes(fetch(f"{DOWNLOAD}/asr-models/{archive.name}"))
    with tarfile.open(archive) as t:
        t.extractall(folder, filter="data")
    return folder / name


def edits(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def plain(t):
    """Letters only; numbers written as words count as equal to digits."""
    t = t.lower().replace("fifty", "50").translate(str.maketrans("一二三四五六七八九", "123456789"))
    return [c for c in t if c.isalnum()]


def transcribe(model, wavs):
    import numpy as np
    import sherpa_onnx
    out = {}
    for name, path in wavs.items():
        with wave.open(str(path)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(next(model.glob("*.onnx"))), tokens=str(model / "tokens.txt"), num_threads=2, use_itn=True,
            language=SPOKEN[name][0])
        text, started = "", time.time()
        # long file: pieces between the pauses of this recording
        cuts = [0, 7.0, 13.9, 19, 26, 32.5, 43, 51.5, len(x) / 16000] if name == "four.wav" else [0, len(x) / 16000]
        for a, b in zip(cuts, cuts[1:]):
            s = rec.create_stream()
            s.accept_waveform(16000, x[int(a * 16000):int(b * 16000)])
            rec.decode_stream(s)
            text += s.result.text.strip()
        out[name] = (text, time.time() - started)
    return out


def compare(dates):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        models = {d: load(tmp, d) for d in [CURRENT, *dates]}
        wavs = {n: models[CURRENT] / "test_wavs" / n for n in SPOKEN if n != "four.wav"}
        wavs["four.wav"] = tmp / "four.wav"
        wavs["four.wav"].write_bytes(fetch(f"{DOWNLOAD}/speaker-segmentation-models/0-four-speakers-zh.wav"))
        res = {d: transcribe(m, wavs) for d, m in models.items()}
    lines = ["| 版本 | 中文错字率 | 粤语 | 英语 | 标点 | 用时 |", "|---|---|---|---|---|---|"]
    for d, r in res.items():
        def rate(*names):
            wrong = sum(edits(plain(SPOKEN[n][1]), plain(r[n][0])) for n in names)
            return f"{100 * wrong / sum(len(plain(SPOKEN[n][1])) for n in names):.1f}%"
        marks = sum(c in "，。？！,.?!" for n in r for c in r[n][0])
        want = sum(c in "，。？！,.?!" for n in SPOKEN for c in SPOKEN[n][1])
        lines.append(f"| {d}{'（现在用的）' if d == CURRENT else ''} | {rate('zh.wav', 'four.wav')} | {rate('yue.wav')} | "
                     f"{rate('en.wav')} | {marks} / {want} | {sum(v[1] for v in r.values()):.1f} 秒 |")
    lines += ["", "<details><summary>逐句对比</summary>", ""]
    for n in SPOKEN:
        lines += [f"**{n}**", "", f"- 应为：{SPOKEN[n][1]}", *[f"- {d}：{r[n][0]}" for d, r in res.items()], ""]
    return "\n".join(lines + ["</details>"])


def main():
    report = Path(sys.argv[1])
    again = sys.argv[3:4] if "--again" in sys.argv else []
    listed = assets("asr-models")
    found = sorted(m[1] for a in listed if (m := re.fullmatch(NAME.format(r"(\d{4}-\d\d-\d\d)").replace(".", r"\.") + r"\.tar\.bz2", a["name"])))
    new = again or [d for d in found if d > CURRENT and d not in REVIEWED]
    broken = changed_downloads()
    if CURRENT not in found:
        broken.append(f"`{NAME.format(CURRENT)}.tar.bz2`（已被移除）")
    qwen = re.search(r"sherpa-onnx-qwen3-asr-\S+?-\d{4}-\d\d-\d\d", DOCKERFILE)[0]
    if qwen + ".tar.bz2" not in {a["name"] for a in listed}:
        broken.append(f"`{qwen}.tar.bz2`（已被移除）")
    since = (dt.datetime.now(dt.UTC) - dt.timedelta(days=32)).strftime("%Y-%m-%d")
    other = sorted(a["name"] for a in listed if a["created_at"][:10] >= since and "sense-voice" not in a["name"]
                   and re.search(r"zh|chinese|funasr|qwen|paraformer|multi", a["name"], re.I))
    print(f"current {CURRENT}, available {found}, new {new}, broken {broken}, other {other}", file=sys.stderr)
    if not new and not broken:
        return
    out = []
    if new:
        out += [f"发现 SenseVoice 新版本：**{', '.join(new)}**。现在用的是 {CURRENT}。", "", compare(new), "",
                "测试录音很少，数字只供参考，更换前请用自己的录音再试。没有自动更换任何东西。",
                "不需要的话直接关闭这个 Issue，同一版本不会再提醒。", ""]
    if broken:
        out += ["**下面的模型文件在下载源上变了或不见了，新的镜像将无法构建**（已发布的镜像不受影响）：", "", *[f"- {b}" for b in broken], ""]
    if other:
        out += ["最近一个月还出现了这些支持中文的模型（未测试）：", "", *[f"- `{o}`" for o in other[:20]], ""]
    report.write_text("\n".join(out), "utf-8")
    print("title=" + (f"语音模型有新版本：{', '.join(new)}" if new else "语音模型的下载文件有变化"))


main()
