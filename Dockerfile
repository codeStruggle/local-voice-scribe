# 1) speech models (downloaded once while building, checked, then used offline)
FROM debian:bookworm-slim AS models
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates bzip2 && rm -rf /var/lib/apt/lists/*
WORKDIR /m
ENV B=https://github.com/k2-fsa/sherpa-onnx/releases/download
RUN set -eu; mkdir -p /models/sense-voice; \
    D=sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17; \
    curl -fsSL --retry 3 $B/asr-models/$D.tar.bz2 | tar xj; \
    mv $D/model.int8.onnx $D/tokens.txt /models/sense-voice/; \
    D=sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25; \
    curl -fsSL --retry 3 $B/asr-models/$D.tar.bz2 | tar xj; \
    mkdir /models/qwen3-asr; \
    mv $D/conv_frontend.onnx $D/encoder.int8.onnx $D/decoder.int8.onnx $D/tokenizer /models/qwen3-asr/; \
    curl -fsSL --retry 3 -o /models/vad.onnx $B/asr-models/silero_vad.onnx; \
    D=sherpa-onnx-pyannote-segmentation-3-0; \
    curl -fsSL --retry 3 $B/speaker-segmentation-models/$D.tar.bz2 | tar xj; \
    mv $D/model.onnx /models/segmentation.onnx; \
    curl -fsSL --retry 3 -o /models/speaker.onnx $B/speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx; \
    cd /models; printf '%s\n' \
    "220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079  segmentation.onnx" \
    "f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498  speaker.onnx" \
    "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6  vad.onnx" \
    "d22dc4423e0940e49884e903d2ea2f7e5567c14fc1aed97e4e26d6b8f208ef9e  qwen3-asr/conv_frontend.onnx" \
    "60748d3e6744a57c9c91e1b17424a6c2990567e8adceb0783940c03ed98fa9d9  qwen3-asr/encoder.int8.onnx" \
    "4f6885be5959ae26af3089d38ee7972c5fafbeeb1cf8d5e76eab6d8b61ca5771  qwen3-asr/decoder.int8.onnx" \
    "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5  qwen3-asr/tokenizer/merges.txt" \
    "4942d005604266809309cabc9f4e9cb89ce855d59b14681fdc0e1cc62ea26c4c  qwen3-asr/tokenizer/tokenizer_config.json" \
    "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910  qwen3-asr/tokenizer/vocab.json" \
    "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51  sense-voice/model.int8.onnx" \
    "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc  sense-voice/tokens.txt" | sha256sum -c -

# 2) the app
FROM python:3.13-slim-bookworm
COPY app/requirements.txt /app/requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg gcc libc6-dev \
 && pip install --no-cache-dir -r /app/requirements.txt \
 && apt-get purge -y gcc libc6-dev && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
COPY --from=models /models /models
COPY app /app
COPY LICENSE /licenses/LICENSE
COPY licenses /licenses
WORKDIR /app
ENV MODELS_DIR=/models DATA_DIR=/data PYTHONUNBUFFERED=1
EXPOSE 8090
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s CMD python -c "import urllib.request as u;u.urlopen('http://127.0.0.1:8090/health',timeout=4)"
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8090", "--no-access-log"]
