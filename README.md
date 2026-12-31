<img src="assets/icon.svg" width="72" align="left" alt="">

# Local Voice Scribe

Self-hosted transcription for meetings and voice messages, with speaker separation. Runs offline on a CPU.

**English** | [中文](README.zh.md)

<img src="assets/home.en.png" width="300" alt="Start page with upload, recording button and list of transcripts"> <img src="assets/transcript.en.png" width="300" alt="Transcript with named speakers and audio player">

## Features

- Upload recordings or videos (m4a, mp3, wav, mp4, amr, WeChat silk and others), or record in the browser
- Two modes: **Accurate** (Qwen3-ASR, the default) and **Fast** (SenseVoice)
- Splits the text into sentences. Click a time stamp to hear that sentence
- Tells speakers apart, including short interjections. Change the number of speakers later and the transcript is regrouped at once, without transcribing again
- Rename speakers, give a sentence to someone else, and correct the text
- Copy the text or export TXT and SRT
- Joins many short voice messages into one transcript
- While recording, audio is sent to the server every few seconds, so little is lost if the page closes
- Nothing leaves your server. Internet access is needed only to download the image

Recognition is tuned for **Chinese**. English, Japanese, Korean and Cantonese also work. German is not supported yet.

The web page is available in English and Chinese. It follows your browser's language and has a button to switch.

## Install

### Use the published image

You need Docker with Compose, about 3 GB of free RAM and a 64-bit CPU: x86-64 or ARM64 (Apple Silicon, for example). Docker picks the right image by itself.

```bash
mkdir local-voice-scribe && cd local-voice-scribe
curl -fLO https://raw.githubusercontent.com/codeStruggle/local-voice-scribe/main/docker-compose.yml
echo 'APP_PASSWORD=choose-a-password' > .env
docker compose up -d
```

The image already contains the speech models. Then open `http://SERVER-IP:8090`. Any user name works; the password is the one you chose.

**Update:** `docker compose pull && docker compose up -d`

**Fixed version:** replace `latest` in `docker-compose.yml` with a version from the [releases](https://github.com/codeStruggle/local-voice-scribe/releases), for example `0.1.0`.

### Build the image locally

Use this if you changed the code or prefer not to use the published image. You need Git, about 8 GB of free disk space and internet access during the build.

```bash
git clone https://github.com/codeStruggle/local-voice-scribe
cd local-voice-scribe
echo 'APP_PASSWORD=choose-a-password' > .env
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

The build downloads about 1.1 GB of speech models and stops if a checksum does not match. The image is built for the CPU type of your machine and is called `local-voice-scribe:local`.

To update, run `git pull` and then the last command again. To avoid typing both file names, add this line to `.env`; after that, `docker compose up -d --build` is enough:

```
COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml
```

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

- On a Mac, Docker Desktop must be running. Containers there use only the CPU, not the Apple GPU or Neural Engine.
- On a 2-core test machine, one hour of audio takes about 20 to 35 minutes in Accurate mode (up to 2 GB of RAM) and about 5 minutes in Fast mode (under 1 GB).
- Accurate mode makes clearly fewer mistakes in fast speech, laughter and interjections. Its word times are estimated from the Fast model, so subtitles can be off by a fraction of a second.
- Interjections of less than about half a second, such as "yes" or "wow", usually end up with the main speaker.
- Someone who says very little may be missed by automatic detection. If you know the number of speakers, choose it: before the upload, or later on the transcript page.
- To tell speakers apart, voice prints are stored with each transcript in `./data`. They never leave your server and are deleted together with the transcript.
- When people talk at the same time, only one of them is transcribed.

## Models and licence

The code is under the [MIT licence](LICENSE). The models in the image have their own licences ([details and full texts](licenses/README.md)):
[Qwen3-ASR 0.6B](https://github.com/QwenLM/Qwen3-ASR),
[SenseVoice Small](https://github.com/FunAudioLLM/SenseVoice) (FunASR model licence),
[3D-Speaker CAM++](https://github.com/modelscope/3D-Speaker) and
[Silero VAD](https://github.com/snakers4/silero-vad).
They run on [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx).
