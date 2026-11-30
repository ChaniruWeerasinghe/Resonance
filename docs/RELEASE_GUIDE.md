# Resonance Release Guide

This guide explains how Resonance uses a two-repository setup for safe public updates and how to publish new Windows releases.

## Two-Repository Architecture
1. **Resonance** (Source Code): Holds the Tauri desktop app and Python TTS backend.
2. **Resonance-PC-Releases** (Public): Dedicated public repository for hosting Windows `.msi` / `.exe` installers and `latest.json` update manifests.

## Local Development
1. Start the Python TTS backend:
   ```powershell
   uvicorn backend.server:app --host 127.0.0.1 --port 8765
   ```
2. Start the Tauri desktop app:
   ```powershell
   npm run tauri dev
   ```

## Building a Release
1. Bump the version in `package.json` and `src-tauri/tauri.conf.json`.
2. Build the Windows installer:
   ```powershell
   npm run tauri build
   ```
3. Upload the generated `.msi` / `.exe` and `latest.json` to a new GitHub Release in `Resonance-PC-Releases`.
