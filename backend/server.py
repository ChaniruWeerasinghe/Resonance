"""Local FastAPI server for Resonance TTS."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.tts_engine import (
    EngineType,
    MODELS_DIR,
    KOKORO_MODEL_PATH,
    KOKORO_VOICES_PATH,
    OUTPUT_DIR,
    ResonanceTTS,
    TTSEngineError,
)

# Public URLs for model files (hosted on GitHub Releases)
MODEL_FILES = {
    "kokoro-v1.0.onnx": (
        "https://github.com/ChaniruWeerasinghe/Resonance-PC-Releases"
        "/releases/download/models/kokoro-v1.0.onnx"
    ),
    "voices-v1.0.bin": (
        "https://github.com/ChaniruWeerasinghe/Resonance-PC-Releases"
        "/releases/download/models/voices-v1.0.bin"
    ),
}

# Track active download task so we can report progress
_download_state: dict = {"active": False, "file": "", "downloaded": 0, "total": 0, "error": ""}
_download_lock = asyncio.Lock()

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


# ---------------------------------------------------------------------------
# Model management endpoints
# ---------------------------------------------------------------------------

@app.get("/models/status")
def models_status() -> dict:
    """Return whether each model file exists and total bytes ready."""
    files = {}
    total_bytes = 0
    for fname in MODEL_FILES:
        p = MODELS_DIR / fname
        exists = p.is_file()
        size = p.stat().st_size if exists else 0
        files[fname] = {"exists": exists, "bytes": size}
        if exists:
            total_bytes += size
    return {
        "ready": tts.offline_models_ready(),
        "files": files,
        "models_dir": str(MODELS_DIR),
    }


@app.get("/models/download/progress")
def models_download_progress() -> dict:
    """Poll download progress (non-streaming fallback)."""
    return dict(_download_state)


@app.get("/models/download/stream")
async def models_download_stream():
    """
    Server-Sent Events stream: downloads model files one by one and
    emits progress events that the frontend can consume.
    Format per line:  data: <json>\n\n
    """
    async def event_generator():
        global _download_state

        async with _download_lock:
            if _download_state["active"]:
                yield "data: {\"event\":\"busy\"}\n\n"
                return

            _download_state = {
                "active": True,
                "file": "",
                "downloaded": 0,
                "total": 0,
                "error": "",
            }

        import json

        try:
            MODELS_DIR.mkdir(parents=True, exist_ok=True)

            async with httpx.AsyncClient(follow_redirects=True, timeout=None) as client:
                for fname, url in MODEL_FILES.items():
                    dest = MODELS_DIR / fname
                    if dest.is_file():
                        yield f"data: {json.dumps({'event':'skip','file':fname})}\n\n"
                        await asyncio.sleep(0)
                        continue

                    _download_state["file"] = fname
                    _download_state["downloaded"] = 0
                    _download_state["total"] = 0

                    tmp = dest.with_suffix(".tmp")
                    try:
                        async with client.stream("GET", url) as resp:
                            resp.raise_for_status()
                            total = int(resp.headers.get("content-length", 0))
                            _download_state["total"] = total
                            downloaded = 0

                            with open(tmp, "wb") as fh:
                                async for chunk in resp.aiter_bytes(65536):
                                    fh.write(chunk)
                                    downloaded += len(chunk)
                                    _download_state["downloaded"] = downloaded
                                    pct = (
                                        round(downloaded / total * 100)
                                        if total > 0
                                        else 0
                                    )
                                    payload = json.dumps({
                                        "event": "progress",
                                        "file": fname,
                                        "downloaded": downloaded,
                                        "total": total,
                                        "pct": pct,
                                    })
                                    yield f"data: {payload}\n\n"
                                    await asyncio.sleep(0)

                        tmp.replace(dest)
                        yield f"data: {json.dumps({'event':'file_done','file':fname})}\n\n"
                        await asyncio.sleep(0)

                    except Exception as exc:
                        if tmp.exists():
                            tmp.unlink(missing_ok=True)
                        raise RuntimeError(f"Failed to download {fname}: {exc}") from exc

            # Reset kokoro instance so next synthesis uses fresh model
            tts._kokoro = None
            yield f"data: {json.dumps({'event':'done'})}\n\n"

        except Exception as exc:
            _download_state["error"] = str(exc)
            import json as _json
            yield f"data: {_json.dumps({'event':'error','message':str(exc)})}\n\n"
        finally:
            _download_state["active"] = False

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

