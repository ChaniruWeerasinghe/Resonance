# Resonance Release Guide

This document is the master guide for running Resonance locally, building Windows installers, and publishing updates to `Resonance-PC-Releases`.

## Two-Repository Architecture
1. **Resonance** (`https://github.com/ChaniruWeerasinghe/Resonance`): Holds the Tauri desktop app, Python TTS backend, and documentation.
2. **Resonance-PC-Releases** (`https://github.com/ChaniruWeerasinghe/Resonance-PC-Releases`): Public repository exclusively for hosting Windows `.msi` / `.exe` installers and `latest.json` update manifests.

## Local Development
1. Start the Python TTS backend:
   ```powershell
   uvicorn backend.server:app --host 127.0.0.1 --port 8765
   ```
2. Start the Tauri desktop app:
   ```powershell
   $env:PATH = "$env:USERPROFILE\.cargo\bin;" + $env:PATH
   npm run tauri dev
   ```

## How to Publish a New Release
1. **Bump Version Numbers** in:
   - `package.json` (`"version"`)
   - `src-tauri/tauri.conf.json` (`"version"`)
   - `src-tauri/Cargo.toml` (`version`)
   - `index.html` (About & Settings modal version text)
   - `src/main.ts` (update check version string)
2. **Build the Windows Installer:**
   ```powershell
   $env:PATH = "$env:USERPROFILE\.cargo\bin;" + $env:PATH
   npm run tauri build
   ```
   Installers are generated in `src-tauri/target/release/bundle/msi/` and `src-tauri/target/release/bundle/nsis/`.
3. **Create `latest.json`** alongside the release assets:
   ```json
   {
     "version": "0.1.0",
     "notes": "Initial Windows release with offline Kokoro and online Edge TTS.",
     "pub_date": "2026-11-30T00:00:00Z",
     "url": "https://github.com/ChaniruWeerasinghe/Resonance-PC-Releases/releases/latest/download/Resonance_0.1.0_x64-setup.exe"
   }
   ```
4. **Create a GitHub Release** in `Resonance-PC-Releases`:
   - Tag: `v0.1.0`
   - Upload the `.exe` / `.msi` installer and `latest.json`.

## Release Title & Description Examples
- **Release Title:** `Resonance v0.1.0 - Offline & Online Text-to-Speech`
- **Release Description:**
  ```markdown
  ### What's New in v0.1.0
  - Offline neural TTS powered by Kokoro-82M (.wav export)
  - Online multi-language neural TTS powered by Edge TTS (.mp3 export)
  - Frameless desktop UI with Light & Dark mode, custom dropdowns, and Recent History

  ### Installation
  Download and run the Windows installer below. If Windows SmartScreen appears, click **More info** -> **Run anyway**.
  ```
