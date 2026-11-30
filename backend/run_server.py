"""Standalone entrypoint for the bundled Resonance TTS backend."""

import os
import sys
import uvicorn
from backend.server import app

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8765, log_config=None)
