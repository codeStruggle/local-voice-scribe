"""End-to-end check against a running container. Usage: smoke.py BASE_URL PASSWORD four-speakers-zh.wav"""
import base64, json, sys, time, urllib.error, urllib.request

base, password, wav = sys.argv[1:4]
AUTH = "Basic " + base64.b64encode(b"x:" + password.encode()).decode()


def call(method, path, data=None, **headers):
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    r = urllib.request.Request(f"{base}/{path}", method=method, data=data,
                               headers={"Authorization": AUTH, "X-STT": "1", **headers})
    try:
        with urllib.request.urlopen(r) as x:
            body = x.read()
            return x.status, json.loads(body) if "json" in x.headers["Content-Type"] else body
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def transcribe(data, name, **options):
    status, job = call("POST", "api/jobs", {"files": [name], **options})
    assert status == 200, job
    path = f"api/jobs/{job['id']}"
    assert call("POST", path + "/files/0", data)[0] == 200
    assert call("POST", path + "/start")[0] == 200
    for _ in range(600):
        job = call("GET", path)[1]
        if job["status"] in ("done", "error"):
            return path, job
        time.sleep(1)
    raise SystemExit("timeout")


for _ in range(60):
    try:
        if call("GET", "health")[0] == 200:
            break
    except OSError:
        pass
    time.sleep(1)

assert call("GET", "api/jobs", Authorization="Basic eDp3cm9uZw==")[0] == 401
assert call("POST", "api/jobs", {"files": ["a"]}, **{"X-STT": "0"})[0] == 403

path, job = transcribe(open(wav, "rb").read(), "meeting.wav", language="zh")
assert job["status"] == "done", job
text = "".join(s["text"] for s in job["result"]["segments"])
print(text)
assert "测试音频" in text and "和你们一起走过" in text
assert "第四次办年度演讲" in text      # only the accurate model gets this right
assert len(job["result"]["segments"]) >= 8
assert len(job["result"]["speakers"]) == 4, job["result"]["speakers"]
assert call("POST", path + "/speakers?count=2")[0] == 200
assert len(call("GET", path)[1]["result"]["speakers"]) == 2
assert call("POST", path + "/speakers?count=0")[0] == 200
assert len(call("GET", path)[1]["result"]["speakers"]) == 4
assert call("PATCH", path, {"speaker": "0", "name": "Anna"})[0] == 200
assert "Anna：" in call("GET", path + "/export.txt")[1].decode()
english = call("GET", path + "/export.txt?lang=en")[1].decode()
assert "Anna: " in english and "Speaker 2: " in english
assert b" --> " in call("GET", path + "/export.srt")[1]
assert call("GET", path + "/audio")[0] == 200
assert call("DELETE", path)[0] == 200 and call("GET", path)[0] == 404

path, job = transcribe(open(wav, "rb").read(), "meeting.wav", language="zh", engine="fast", speakers=1)
assert job["status"] == "done" and "测试音频" in "".join(s["text"] for s in job["result"]["segments"]), job

path, job = transcribe(b"not audio", "broken.mp3")
assert job["status"] == "error" and job["error"].startswith("no_audio")
print("ok")
