"""Core TTS engine supporting offline (kokoro-onnx) and online (edge-tts) synthesis."""

from __future__ import annotations

import os
import re
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

EngineType = Literal["offline", "online"]

if getattr(sys, "frozen", False):
    EXE_DIR = Path(sys.executable).resolve().parent
    APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Resonance"
    BASE_DIR = EXE_DIR
    _default_models = EXE_DIR / "models" if (EXE_DIR / "models").exists() else APP_DATA_DIR / "models"
    _default_output = APP_DATA_DIR / "output"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    _default_models = BASE_DIR / "models"
    _default_output = BASE_DIR / "output"

MODELS_DIR = Path(os.environ.get("RESONANCE_MODELS_DIR", _default_models))
OUTPUT_DIR = Path(os.environ.get("RESONANCE_OUTPUT_DIR", _default_output))

KOKORO_MODEL_PATH = MODELS_DIR / "kokoro-v1.0.onnx"
KOKORO_VOICES_PATH = MODELS_DIR / "voices-v1.0.bin"

OFFLINE_VOICES: list[dict[str, str]] = [
    {"id": "af_heart", "name": "Heart (US Female)", "lang": "en-us"},
    {"id": "af_sarah", "name": "Sarah (US Female)", "lang": "en-us"},
    {"id": "af_bella", "name": "Bella (US Female)", "lang": "en-us"},
    {"id": "af_nicole", "name": "Nicole (US Female)", "lang": "en-us"},
    {"id": "am_adam", "name": "Adam (US Male)", "lang": "en-us"},
    {"id": "am_michael", "name": "Michael (US Male)", "lang": "en-us"},
    {"id": "bf_emma", "name": "Emma (UK Female)", "lang": "en-gb"},
    {"id": "bm_george", "name": "George (UK Male)", "lang": "en-gb"},
]

ONLINE_VOICES_DEFAULT: list[dict[str, str]] = [
    {"id": "en-US-AriaNeural", "name": "Aria (US Female)", "lang": "en-US"},
    {"id": "en-US-GuyNeural", "name": "Guy (US Male)", "lang": "en-US"},
    {"id": "en-GB-SoniaNeural", "name": "Sonia (UK Female)", "lang": "en-GB"},
    {"id": "en-GB-RyanNeural", "name": "Ryan (UK Male)", "lang": "en-GB"},
    {"id": "si-LK-ThiliniNeural", "name": "Thilini (Sinhala Female)", "lang": "si-LK"},
    {"id": "si-LK-SameeraNeural", "name": "Sameera (Sinhala Male)", "lang": "si-LK"},
    {"id": "ta-LK-SaranyaNeural", "name": "Saranya (Tamil Female)", "lang": "ta-LK"},
    {"id": "ta-LK-KumarNeural", "name": "Kumar (Tamil Male)", "lang": "ta-LK"},
]


@dataclass
class SynthesisResult:
    filename: str
    filepath: Path
    audio_format: str
    engine: EngineType
    voice: str


class TTSEngineError(Exception):
    """Raised when TTS synthesis or configuration fails."""


class ResonanceTTS:
    """Manages offline (kokoro-onnx) and online (edge-tts) speech synthesis."""

    def __init__(self) -> None:
        self._kokoro = None
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        MODELS_DIR.mkdir(parents=True, exist_ok=True)

    def offline_models_ready(self) -> bool:
        return KOKORO_MODEL_PATH.is_file() and KOKORO_VOICES_PATH.is_file()

    def _get_kokoro(self):
        if self._kokoro is not None:
            return self._kokoro

        if not self.offline_models_ready():
            raise TTSEngineError(
                f"Offline model files not found in {MODELS_DIR}. "
                "Please place kokoro-v1.0.onnx and voices-v1.0.bin there."
            )

        try:
            from kokoro_onnx import Kokoro
            self._kokoro = Kokoro(str(KOKORO_MODEL_PATH), str(KOKORO_VOICES_PATH))
            return self._kokoro
        except ImportError as exc:
            raise TTSEngineError("kokoro-onnx is not installed. Run pip install -r backend/requirements.txt.") from exc
        except Exception as exc:
            raise TTSEngineError(f"Failed to load offline Kokoro model: {exc}") from exc

    async def list_voices(self, engine: EngineType) -> list[dict[str, str]]:
        if engine == "offline":
            return OFFLINE_VOICES

        try:
            import edge_tts
            voices = await edge_tts.list_voices()
            top_ids = {v["id"] for v in ONLINE_VOICES_DEFAULT}
            rest = [
                {
                    "id": v["ShortName"],
                    "name": f"{v['FriendlyName'].replace('Microsoft ', '').replace(' Online (Natural)', '')}",
                    "lang": v["Locale"],
                }
                for v in voices
                if v["ShortName"] not in top_ids
            ]
            return ONLINE_VOICES_DEFAULT + rest if rest else ONLINE_VOICES_DEFAULT
        except Exception:
            return ONLINE_VOICES_DEFAULT

    def _clean_text_for_speech(self, text: str) -> str:
        # Remove fenced code block markers
        text = re.sub(r"```[\w]*\n?", "", text)
        # Remove inline code backticks
        text = text.replace("`", "")
        # Remove markdown headings (#, ##, ...)
        text = re.sub(r"^\s*#{1,6}\s+", "", text, flags=re.MULTILINE)
        # Remove blockquote markers (>)
        text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
        # Remove bullet list prefixes (*, -, +, •)
        text = re.sub(r"^\s*[-*+•]\s+", "", text, flags=re.MULTILINE)
        # Remove horizontal rules (---, ***, ___)
        text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
        # Remove bold/italic/strikethrough markers (*, _, ~)
        text = re.sub(r"[*_~]{1,3}", "", text)
        # Collapse excessive blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _validate_inputs(self, text: str, speed: float) -> str:
        cleaned = self._clean_text_for_speech(text)
        if not cleaned:
            raise TTSEngineError("Text cannot be empty.")
        if not (0.5 <= speed <= 2.0):
            raise TTSEngineError("Speed must be between 0.5 and 2.0.")
        return cleaned

    def synthesize_offline(self, text: str, voice: str = "af_heart", speed: float = 1.0) -> SynthesisResult:
        cleaned = self._validate_inputs(text, speed)
        kokoro = self._get_kokoro()

        lang = "en-gb" if voice.startswith("b") else "en-us"
        try:
            import soundfile as sf
            samples, sample_rate = kokoro.create(cleaned, voice=voice, speed=speed, lang=lang)
            filename = f"resonance_{uuid.uuid4().hex[:10]}.wav"
            filepath = OUTPUT_DIR / filename
            sf.write(str(filepath), samples, sample_rate)
            return SynthesisResult(
                filename=filename,
                filepath=filepath,
                audio_format="wav",
                engine="offline",
                voice=voice,
            )
        except TTSEngineError:
            raise
        except Exception as exc:
            raise TTSEngineError(f"Offline synthesis failed: {exc}") from exc

    async def synthesize_online(
        self, text: str, voice: str = "en-US-AriaNeural", speed: float = 1.0
    ) -> SynthesisResult:
        cleaned = self._validate_inputs(text, speed)
        rate_percent = int(round((speed - 1.0) * 100))
        rate_str = f"{rate_percent:+d}%"

        try:
            import edge_tts
            filename = f"resonance_{uuid.uuid4().hex[:10]}.mp3"
            filepath = OUTPUT_DIR / filename
            communicate = edge_tts.Communicate(cleaned, voice, rate=rate_str)
            await communicate.save(str(filepath))
            return SynthesisResult(
                filename=filename,
                filepath=filepath,
                audio_format="mp3",
                engine="online",
                voice=voice,
            )
        except Exception as exc:
            raise TTSEngineError(f"Online synthesis failed (check internet connection): {exc}") from exc
