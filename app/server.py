import asyncio, base64, json, os, re, secrets, shutil, subprocess, sys, threading, time
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from engine import segments, write_json

HERE = Path(__file__).parent
JOBS = Path(os.environ.get("DATA_DIR", "/data")) / "jobs"
PASSWORD = os.environ.get("APP_PASSWORD", "")
MAX_BYTES = int(float(os.environ.get("MAX_UPLOAD_GB", "2")) * 1024 ** 3)
LANGS = {"auto", "zh", "yue", "en", "ja", "ko"}
JOBS.mkdir(parents=True, exist_ok=True)
lock = threading.RLock()
wake = threading.Event()
current = {"id": None, "proc": None}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(req: Request, call_next):
    if PASSWORD and req.url.path != "/health":
        ok = False
        h = req.headers.get("authorization", "")
        if h.lower().startswith("basic "):
            try:
                ok = secrets.compare_digest(base64.b64decode(h[6:]).split(b":", 1)[1], PASSWORD.encode())
            except Exception:
                ok = False
        if not ok:
            return Response("Password required / 需要密码", 401, {"WWW-Authenticate": 'Basic realm="Local Voice Scribe", charset="UTF-8"'})
    # other websites cannot set this header, so they cannot change anything here
    if req.method not in ("GET", "HEAD") and req.headers.get("x-stt") != "1":
        return JSONResponse({"detail": "forbidden"}, 403)
    r = await call_next(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; img-src 'self' data:"
    if req.url.path.startswith("/api"):
        r.headers["Cache-Control"] = "no-store"
    return r


def jdir(jid):
    if not re.fullmatch(r"[0-9]{14}-[0-9a-f]{8}", jid) or not (JOBS / jid / "job.json").exists():
        raise HTTPException(404, "not_found")
    return JOBS / jid


def read(p, default=None):
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def update(d, **kw):
    with lock:
        m = read(d / "job.json")
        if m is None:
            raise HTTPException(404, "not_found")
        m.update(kw)
        write_json(d / "job.json", m)
        return m


def result(d):
    r = read(d / "result.json")
    if r:                 # files written before 0.1.0 stored the default names in Chinese
        r["speakers"] = {k: "" if n == f"说话人 {int(k) + 1}" else n for k, n in r["speakers"].items()}
    return r


def public(m, d):
    if m["status"] == "running":
        m["progress"] = read(d / "progress.json", {"stage": "decode", "frac": 0, "left": None})
    m["adjustable"] = m["status"] == "done" and m.get("speakers") != 1 and (d / "voices.npz").exists() and (d / "words.json").exists()
    m["audio"] = (d / "audio.m4a").exists() and m["status"] == "done"
    return m


# ---------- worker ----------
def worker():
    while True:
        job = None
        with lock:
            for d in sorted(JOBS.iterdir()):
                m = read(d / "job.json")
                if m and m["status"] == "queued" and (job is None or m.get("queued", 0) < job[1].get("queued", 0)):
                    job = (d, m)
            if job:
                d = job[0]
                for f in ("error.json", "progress.json"):
                    (d / f).unlink(missing_ok=True)
                update(d, status="running", started=time.time())
                current.update(id=d.name, proc=subprocess.Popen([sys.executable, str(HERE / "engine.py"), str(d)]))
        if not job:
            wake.wait(5)
            wake.clear()
            continue
        code = current["proc"].wait()
        with lock:
            current.update(id=None, proc=None)
            if not (d / "job.json").exists():
                shutil.rmtree(d, ignore_errors=True)
                continue
            if code == 0:
                r = read(d / "result.json", {})
                for f in d.glob("src_*"):
                    f.unlink(missing_ok=True)
                update(d, status="done", finished=time.time(), duration=r.get("duration"),
                       preview="".join(s["text"] for s in r.get("segments", [])[:4])[:80])
            else:
                e = read(d / "error.json", {}).get("error") or "killed"
                update(d, status="error", error=e)
            (d / "progress.json").unlink(missing_ok=True)


@app.on_event("startup")
def boot():
    for d in JOBS.iterdir():
        m = read(d / "job.json")
        if m and m["status"] == "running":      # container was restarted in the middle
            update(d, status="queued")
    threading.Thread(target=worker, daemon=True).start()


# ---------- API ----------
@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/jobs")
def list_jobs():
    out = []
    for d in sorted(JOBS.iterdir(), reverse=True):
        m = read(d / "job.json")
        if m:
            out.append(public(m, d))
    return out


@app.post("/api/jobs")
async def create(req: Request):
    b = await req.json()
    names = [str(n)[:200] for n in b.get("files", [])][:500]
    if not names:
        raise HTTPException(400, "bad_request")
    lang = b.get("language", "auto")
    spk = int(b.get("speakers", 0))
    engine = b.get("engine", "accurate")
    if engine not in ("accurate", "fast") or lang not in LANGS or not 0 <= spk <= 12:
        raise HTTPException(400, "bad_request")
    jid = time.strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(4)
    d = JOBS / jid
    d.mkdir()
    title = str(b.get("title") or "").strip()[:120] or (names[0] if len(names) == 1 else f"{names[0]} (+{len(names) - 1})")
    m = {"id": jid, "title": title, "created": time.time(), "files": [{"name": n} for n in names], "language": lang, "engine": engine,
         "speakers": spk, "status": "recording" if b.get("recording") else "uploading"}
    write_json(d / "job.json", m)
    return m


@app.post("/api/jobs/{jid}/files/{i}")
async def put(jid: str, i: int, req: Request, offset: int = 0):
    """Body is raw bytes for position `offset`. Repeating the same chunk is harmless."""
    d = jdir(jid)
    m = read(d / "job.json")
    if m["status"] not in ("uploading", "recording") or not 0 <= i < len(m["files"]):
        raise HTTPException(409, "closed")
    p = d / f"src_{i}"
    have = p.stat().st_size if p.exists() else 0
    if offset < 0 or offset > have:
        raise HTTPException(409, f"gap:{have}")
    other = sum(f.stat().st_size for f in d.glob("src_*") if f != p)
    with open(p, "r+b" if p.exists() else "wb") as f:
        f.seek(offset)
        f.truncate()
        n = offset
        async for chunk in req.stream():
            n += len(chunk)
            if n + other > MAX_BYTES:
                raise HTTPException(413, f"too_big:{MAX_BYTES / 1024 ** 3:g}")
            await asyncio.to_thread(f.write, chunk)
    os.utime(d / "job.json")
    return {"size": n}


@app.post("/api/jobs/{jid}/start")
def start(jid: str):
    d = jdir(jid)
    with lock:
        m = read(d / "job.json")
        if m["status"] not in ("uploading", "recording", "error"):
            raise HTTPException(409, "busy")
        if not all((d / f"src_{i}").exists() for i in range(len(m["files"]))):
            raise HTTPException(409, "incomplete")
        m = update(d, status="queued", queued=time.time(), error=None)
    wake.set()
    return m


@app.get("/api/jobs/{jid}")
def get(jid: str):
    d = jdir(jid)
    m = public(read(d / "job.json"), d)
    if m["status"] == "done":
        m["result"] = result(d)
    return m


@app.patch("/api/jobs/{jid}")
async def patch(jid: str, req: Request):
    d, b = jdir(jid), await req.json()
    with lock:
        if "title" in b and str(b["title"]).strip():
            update(d, title=str(b["title"]).strip()[:120])
        r = result(d)
        if r:
            if "speaker" in b and str(b["speaker"]) in r["speakers"]:
                r["speakers"][str(b["speaker"])] = str(b.get("name", "")).strip()[:60]     # empty = default name
            if "segment" in b and 0 <= int(b["segment"]) < len(r["segments"]):
                s = r["segments"][int(b["segment"])]
                if "text" in b:
                    s["text"] = str(b["text"]).strip()[:5000]
                    s.pop("cues", None)
                if "assign" in b and str(b["assign"]) in r["speakers"]:
                    s["speaker"] = int(b["assign"])
            if "speaker" in b or "segment" in b:
                r["edited"] = True
                write_json(d / "result.json", r)
    return {"ok": True}


@app.post("/api/jobs/{jid}/speakers")
def speakers(jid: str, count: int = 0):
    """Separate the speakers again with another number (0 = detect). Starts from the recognised text: edits are lost."""
    d = jdir(jid)
    if not 0 <= count <= 12 or not public(read(d / "job.json"), d)["adjustable"]:
        raise HTTPException(409, "bad_request")
    segs, names = segments(d, count)
    with lock:
        r = read(d / "result.json")
        r.update(segments=segs, speakers=names or {"0": ""}, count=count, edited=False)
        write_json(d / "result.json", r)
    return {"ok": True}


@app.delete("/api/jobs/{jid}")
def delete(jid: str):
    d = jdir(jid)
    with lock:
        if current["id"] == jid and current["proc"]:
            (d / "job.json").unlink()           # worker removes the rest once the process has stopped
            current["proc"].kill()
        else:
            shutil.rmtree(d)
    return {"ok": True}


@app.get("/api/jobs/{jid}/audio")
def audio(jid: str):
    p = jdir(jid) / "audio.m4a"
    if not p.exists():
        raise HTTPException(404, "not_found")
    return FileResponse(p, media_type="audio/mp4")


def hms(t, srt=False):
    ms = int(round(t * 1000))
    h, m, s = ms // 3600000, ms // 60000 % 60, ms // 1000 % 60
    if srt:
        return f"{h:02}:{m:02}:{s:02},{ms % 1000:03}"
    return f"{h}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"


def speaker(r, k, lang):
    """Name of a speaker; empty if speakers were not separated. Unnamed ones are numbered in the chosen language."""
    n = r["speakers"].get(str(k))
    if n is None:
        return ""
    return n or f"{'说话人' if lang == 'zh' else 'Speaker'} {int(k) + 1}"


def as_txt(m, r, lang):
    colon, left, right = ("：", "【", "】") if lang == "zh" else (": ", "== ", " ==")
    lines, last = [m["title"], ""], None
    many = len(m["files"]) > 1
    for s in r["segments"]:
        if many and s["file"] != last:
            lines += [left + m["files"][s["file"]]["name"] + right]
            last = s["file"]
        t = s["start"] - (r["starts"][s["file"]] or 0 if many else 0)
        who = speaker(r, s["speaker"], lang)
        lines.append(f"[{hms(max(0, t))}] " + (who + colon if who else "") + s["text"])
    return "\n".join(lines) + "\n"


def as_srt(r, lang):
    colon = "：" if lang == "zh" else ": "
    out = []
    for s in r["segments"]:
        who = speaker(r, s["speaker"], lang)
        for a, b, t in s.get("cues") or [[s["start"], s["end"], s["text"]]]:
            out.append(f"{len(out) + 1}\n{hms(a, True)} --> {hms(b, True)}\n" + (who + colon if who and len(r["speakers"]) > 1 else "") + t + "\n")
    return "\n".join(out)


@app.get("/api/jobs/{jid}/export.{kind}")
def export(jid: str, kind: str, lang: str = "zh"):
    d = jdir(jid)
    m, r = read(d / "job.json"), result(d)
    if m["status"] != "done" or kind not in ("txt", "srt"):
        raise HTTPException(404, "not_found")
    body = as_txt(m, r, lang) if kind == "txt" else as_srt(r, lang)
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", re.sub(r"\.\w{2,4}$", "", m["title"]))[:80] or "transcript"
    return PlainTextResponse(body, headers={"Content-Disposition": f"attachment; filename=\"transcript.{kind}\"; filename*=UTF-8''{quote(name)}.{kind}"})


@app.get("/")
def index():
    return FileResponse(HERE / "static" / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/{name}")
def static(name: str):
    if name not in ("app.js", "i18n.js", "style.css", "icon.svg"):
        raise HTTPException(404)
    return FileResponse(HERE / "static" / name, headers={"Cache-Control": "no-cache"})
