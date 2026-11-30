"""Local FastAPI server for Resonance TTS."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.tts_engine import EngineType, OUTPUT_DIR, ResonanceTTS, TTSEngineError

app = FastAPI(title="Resonance TTS API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

tts = ResonanceTTS()


class SynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)
    engine: EngineType = "offline"
    voice: str = "af_heart"
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


@app.get("/health")
def health_check() -> dict[str, object]:
    return {
        "status": "ok",
        "offline_ready": tts.offline_models_ready(),
    }


@app.get("/voices")
async def get_voices(engine: EngineType = Query(default="offline")) -> dict[str, object]:
    try:
        voices = await tts.list_voices(engine)
        return {"engine": engine, "voices": voices}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not load voices: {exc}") from exc


@app.post("/synthesize")
async def synthesize_speech(payload: SynthesizeRequest) -> dict[str, str]:
    try:
        if payload.engine == "offline":
            result = tts.synthesize_offline(
                text=payload.text,
                voice=payload.voice,
                speed=payload.speed,
            )
        else:
            result = await tts.synthesize_online(
                text=payload.text,
                voice=payload.voice,
                speed=payload.speed,
            )

        return {
            "filename": result.filename,
            "url": f"/audio/{result.filename}",
            "format": result.audio_format,
            "engine": result.engine,
            "voice": result.voice,
        }
    except TTSEngineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unexpected synthesis error: {exc}") from exc


@app.get("/audio/{filename}")
def get_audio(filename: str) -> FileResponse:
    safe_name = filename.strip()
    if "/" in safe_name or "\\" in safe_name or ".." in safe_name:
        raise HTTPException(status_code=400, detail="Invalid filename.")

    filepath = OUTPUT_DIR / safe_name
    if not filepath.is_file():
        raise HTTPException(status_code=404, detail="Audio file not found.")

    media_type = "audio/wav" if safe_name.endswith(".wav") else "audio/mpeg"
    return FileResponse(path=str(filepath), media_type=media_type, filename=safe_name)
