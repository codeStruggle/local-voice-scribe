# Third-party models in the Docker image

| File in `/models` | Model | Authors | Licence |
|---|---|---|---|
| `qwen3-asr/` | [Qwen3-ASR 0.6B](https://github.com/QwenLM/Qwen3-ASR) (int8 ONNX export by [Wasser1462](https://github.com/Wasser1462/Qwen3-ASR-onnx)) | Qwen Team, Alibaba Cloud | Apache 2.0 |
| `sense-voice/` | [SenseVoice Small](https://github.com/FunAudioLLM/SenseVoice) (int8 ONNX export by sherpa-onnx) | FunASR / FunAudioLLM, Alibaba Group | FunASR Model Open Source License 1.1 |
| `segmentation.onnx` | [pyannote segmentation 3.0](https://huggingface.co/pyannote/segmentation-3.0) (ONNX export by sherpa-onnx) | CNRS / pyannote.audio | MIT |
| `speaker.onnx` | [3D-Speaker ERes2Net base, zh-cn, 16 kHz](https://github.com/modelscope/3D-Speaker) | 3D-Speaker, Alibaba Group | Apache 2.0 |
| `vad.onnx` | [Silero VAD](https://github.com/snakers4/silero-vad) | Silero Team | MIT |

The full texts are in this folder and in the image under `/licenses`. FFmpeg and the other system packages come unchanged from Debian; their licences are in `/usr/share/doc`.
