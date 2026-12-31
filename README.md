<img src="assets/icon.svg" width="72" align="left" alt="">

# Local Voice Scribe

Self-hosted transcription for meetings and voice messages, with speaker separation. Runs offline on a CPU.

**English** | [中文](README.zh.md)

<img src="assets/screenshot.png" width="320" alt="Transcript with four named speakers and an audio player">

## Features

- Upload recordings or videos (m4a, mp3, wav, mp4, amr, WeChat silk and others), or record in the browser
- Tells speakers apart. You can rename them and correct the text
- Click a time stamp to hear that spot; copy the text or export TXT and SRT
- Joins many short voice messages into one transcript
- While recording, audio is sent to the server every few seconds, so little is lost if the page closes
- Nothing leaves your server. Internet access is needed only to build the image

Recognition is tuned for **Chinese**. English, Japanese, Korean and Cantonese also work. German is not supported yet. The web page is in Chinese only for now.

## Install

You need Docker with Compose, about 2 GB of RAM for a one-hour recording and a 64-bit CPU.

```bash
git clone https://github.com/codeStruggle/local-voice-scribe
cd local-voice-scribe
echo 'APP_PASSWORD=choose-a-password' > .env
docker compose up -d --build
```

The first build downloads about 210 MB of speech models and checks them. Then open `http://SERVER-IP:8090`. Any user name works; the password is the one you chose.

## Recording in the browser needs HTTPS

Browsers allow microphone access only on HTTPS pages. Put a reverse proxy in front. For Nginx or Nginx Proxy Manager, add:

```nginx
client_max_body_size 2100m;
proxy_request_buffering off;
proxy_read_timeout 600s;
```

Keep the screen on and stay on the page while recording. For long meetings, your phone's own recorder app is safer; upload the file afterwards.

Do not expose the app to the internet without a password. Ask everyone for consent before you record them: in many countries, secret recording is a crime.

## Settings

In `docker-compose.yml`:

| Setting | Meaning |
|---|---|
| `APP_PASSWORD` | Password; empty means none. Set it in `.env` |
| `THREADS`, `cpus` | How much CPU a transcription may use |
| `MAX_UPLOAD_GB` | Upload limit per transcript |
| `mem_limit` | Raise it if very long recordings run out of memory |

Transcripts and compressed audio (about 21 MB per hour) are stored in `./data`. The original upload is deleted once it has been transcribed. Deleting an entry removes everything that belongs to it.

## Good to know

- One hour of audio took about 12 minutes and 1.4 GB of RAM on a 2-core test machine.
- Automatic speaker detection sometimes finds one speaker too many. If you know the number, choose it before you upload.
- When people talk at the same time, only one of them is transcribed.

## Models and licence

The code is under the [MIT licence](LICENSE). The models are downloaded separately and have their own licences:
[SenseVoice Small](https://github.com/FunAudioLLM/SenseVoice) (FunASR model licence),
[pyannote segmentation 3.0](https://huggingface.co/pyannote/segmentation-3.0),
[3D-Speaker ERes2Net](https://github.com/modelscope/3D-Speaker) and
[Silero VAD](https://github.com/snakers4/silero-vad).
They run on [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx).
