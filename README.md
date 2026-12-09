# Resonance

A lightweight, free desktop text-to-speech (TTS) tool for turning written notes into spoken audio notes.

## Features
- Offline neural TTS powered by `kokoro-onnx` (`.wav` output)
- Online multi-language neural TTS powered by `edge-tts` (`.mp3` output)
- Lightweight desktop interface built with Tauri + TypeScript
- Custom light and dark themes, built-in audio player, recent history, and one-click export
- Keyboard shortcut: `Ctrl + Enter` to generate speech

## Local Development
1. Start the Python TTS backend:
   ```powershell
   uvicorn backend.server:app --host 127.0.0.1 --port 8765
   ```
2. Start the Tauri desktop app:
   ```powershell
   npm run tauri dev
   ```

## Offline Model Setup (Optional)
To use offline mode, place `kokoro-v1.0.onnx` and `voices-v1.0.bin` inside `models/`.
Online mode (`edge-tts`) works immediately without any model download.

## Packaging for Friends
Build the Windows installer (`.msi` / `.exe`) with:
```powershell
npm run tauri build
```

---
Part of [C-Stacks](https://cstacks.app) — Free web tools & utilities.

