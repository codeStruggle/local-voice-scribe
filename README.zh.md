<img src="assets/icon.svg" width="72" align="left" alt="">

# Local Voice Scribe（本地录音转文字）

在自己的服务器上把会议录音和语音消息转成文字，并区分说话人。只用 CPU，转写时不需要外网。

[English](README.md) | **中文**

<img src="assets/home.zh.png" width="300" alt="首页：上传、录音按钮和记录列表"> <img src="assets/transcript.zh.png" width="300" alt="文字记录：说话人和播放器">

## 功能

- 上传录音或视频（m4a、mp3、wav、mp4、amr、微信 silk 等），或直接在网页里录音
- 两种模式：**高准确**（Qwen3-ASR，默认）和**快速**（SenseVoice）
- 按句子分段，点时间就从那一句播放
- 区分说话人，包括较短的插话。之后可以随时改人数，立刻重新划分，不用重新转写
- 可以给说话人改名、把某一句改成别人说的，也可以修改文字
- 可复制全文，或导出 TXT、SRT 字幕
- 多条短语音可以合成一份记录
- 网页录音时每隔几秒就传到服务器，页面意外关闭也只丢一点
- 录音不离开你的服务器，只有下载镜像时需要外网

识别主要针对**中文**，也支持英语、日语、韩语和粤语，暂不支持德语。

网页界面有中文和英文，默认跟随浏览器语言，右上角可以切换。

## 安装

### 使用已发布的镜像

需要 Docker 和 Compose，以及 64 位 CPU：x86-64 或 ARM64（例如苹果芯片），Docker 会自动选对镜像。需要约 3 GB 空闲内存。

```bash
mkdir local-voice-scribe && cd local-voice-scribe
curl -fLO https://raw.githubusercontent.com/codeStruggle/local-voice-scribe/main/docker-compose.yml
echo 'APP_PASSWORD=换成你自己的密码' > .env
docker compose up -d
```

镜像里已经带有语音模型。启动后打开 `http://服务器IP:8090`，用户名随便填，密码是上面设置的那个。

**更新：** `docker compose pull && docker compose up -d`

**固定版本：** 把 `docker-compose.yml` 里的 `latest` 换成 [Releases](https://github.com/codeStruggle/local-voice-scribe/releases) 里的版本号，例如 `0.1.0`。

### 在本地构建镜像

适合改过代码，或不想用已发布镜像的情况。需要 Git、约 8 GB 空闲硬盘，构建时要能上网。

```bash
git clone https://github.com/codeStruggle/local-voice-scribe
cd local-voice-scribe
echo 'APP_PASSWORD=换成你自己的密码' > .env
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

构建时会下载约 1.1 GB 语音模型，校验不符就会停止。镜像按本机的 CPU 类型构建，名字是 `local-voice-scribe:local`。

更新时先运行 `git pull`，再运行一次最后那条命令。不想每次都写两个文件名，可以在 `.env` 里加上下面这行，以后只要 `docker compose up -d --build`：

```
COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml
```

## 网页录音需要 HTTPS

浏览器只允许 HTTPS 页面使用麦克风，所以前面要有反向代理。Nginx 或 Nginx Proxy Manager 的 Advanced 里加上：

```nginx
client_max_body_size 2100m;
proxy_request_buffering off;
proxy_read_timeout 600s;
```

录音时保持屏幕亮着，不要离开页面。很长的会议更适合用手机自带的录音机，结束后再上传。

没有设密码就不要开放到外网。录音前请征得所有人同意，在很多国家私自录音是犯罪。

## 设置

在 `docker-compose.yml` 里：

| 设置 | 含义 |
|---|---|
| `APP_PASSWORD` | 密码，留空就没有密码；写在 `.env` 里 |
| `THREADS`、`cpus` | 转写最多占用多少 CPU |
| `MAX_UPLOAD_GB` | 每条记录的上传上限 |
| `mem_limit` | 很长的录音提示内存不足时调大 |

文字和压缩后的音频（每小时约 21 MB）保存在 `./data`。原始文件转写成功后删除；删除一条记录会删掉它的全部内容。

## 须知

- 在 Mac 上要保持 Docker Desktop 运行。容器只能用 CPU，用不到苹果的 GPU 和神经引擎。
- 在双核测试机上，1 小时录音用高准确模式约需 20–35 分钟（内存最多约 2 GB），快速模式约 5 分钟（不到 1 GB）。
- 说话快、有笑声或插话时，高准确模式的错字明显更少。它的时间是借快速模型估算的，字幕可能差零点几秒。
- 不到半秒的插话（“对”“哇”）通常会算到主讲人头上。
- 说得很少的人，自动判断可能会漏掉。知道人数就直接选：可以在上传前选，也可以之后在记录页面改。
- 为了区分说话人，每条记录会在 `./data` 里保存声纹数据。它不会离开你的服务器，删除记录时一起删除。
- 几个人同时说话时，只会转写其中一人。

## 模型和许可

代码使用 [MIT 许可证](LICENSE)。镜像里的模型各有自己的许可（[说明和全文](licenses/README.md)）：
[Qwen3-ASR 0.6B](https://github.com/QwenLM/Qwen3-ASR)、
[SenseVoice Small](https://github.com/FunAudioLLM/SenseVoice)（FunASR 模型许可）、
[3D-Speaker CAM++](https://github.com/modelscope/3D-Speaker)、
[Silero VAD](https://github.com/snakers4/silero-vad)，
由 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 运行。
