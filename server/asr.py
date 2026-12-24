"""Local Chinese speech-to-text with faster-whisper (lazy loaded)."""
from __future__ import annotations

import os
import threading
from typing import Any

import config  # noqa: F401  (loads optional .env)

MODEL_NAME = os.environ.get("ASR_MODEL", "large-v3-turbo")
MODEL_DIR = os.path.expanduser(os.environ.get("ASR_MODEL_DIR") or os.path.join(config.ROOT_DIR, "models"))

_lock = threading.Lock()
_model = None

# Domain vocabulary hint improves recognition of room / feng-shui terms.
INITIAL_PROMPT = (
    "以下是一段用普通话介绍家里环境的语音，可能提到：客厅、卧室、主卧、次卧、卫生间、厨房、阳台、玄关、"
    "落地窗、飘窗、朝南、坐北朝南、采光、通风、楼梯、旋转楼梯、复式、灶台、水槽、马桶、洗手台、床头、"
    "横梁、横梁压顶、吊灯、镜子、镜子对床、衣柜、鞋柜、绿植、鱼缸、电视墙、沙发、茶几、餐桌、缺角、"
    "实墙、靠山、有靠、走廊、门对门、穿堂煞、穿堂风、明堂、户型、装修、入住、干湿分离、油烟机、防滑。"
)


def _get_model():
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel

            local_path = os.path.join(MODEL_DIR, MODEL_NAME)
            if os.path.isfile(os.path.join(local_path, "model.bin")):
                model_src = local_path
            else:
                model_src = MODEL_NAME
            _model = WhisperModel(
                model_src,
                device="cpu",
                compute_type="int8",
                cpu_threads=max(4, (os.cpu_count() or 8) - 2),
                download_root=MODEL_DIR,
            )
    return _model


def _read_wav(path: str):
    """Mono 16k PCM16 WAV → float32 numpy array (avoids PyAV/ffmpeg decode)."""
    import wave

    import numpy as np

    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        raise ValueError(f"unsupported wav sample width: {sw}")
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        # linear resample (audio is already extracted at 16k; this is just a safety net)
        n = int(len(arr) * 16000 / sr)
        x = np.linspace(0, len(arr) - 1, n)
        arr = np.interp(x, np.arange(len(arr)), arr).astype(np.float32)
    return np.ascontiguousarray(arr)


def transcribe(wav_path: str) -> dict[str, Any]:
    """Return {'segments': [{start, end, text}], 'text': str, 'language': str}."""
    model = _get_model()
    audio = _read_wav(wav_path)
    segments, info = model.transcribe(
        audio,
        language="zh",
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200},
        initial_prompt=INITIAL_PROMPT,
        condition_on_previous_text=True,
        no_speech_threshold=0.6,
    )
    out = []
    for s in segments:
        text = (s.text or "").strip()
        if text:
            out.append({"start": round(float(s.start), 2), "end": round(float(s.end), 2), "text": text})
    return {
        "segments": out,
        "text": "".join(seg["text"] for seg in out),
        "language": getattr(info, "language", "zh"),
        "duration": round(float(getattr(info, "duration", 0) or 0), 2),
    }
