# Resonance Release Guide

This document is the master guide for running Resonance locally, building Windows installers, and publishing updates to `Resonance-PC-Releases`.

## Two-Repository Architecture
1. **Resonance** (`https://github.com/ChaniruWeerasinghe/Resonance`): Holds the Tauri desktop app, Python TTS backend, custom 5-step installer (`installer/`), website (`docs/`), and release scripts (`scripts/`).
2. **Resonance-PC-Releases** (`https://github.com/ChaniruWeerasinghe/Resonance-PC-Releases`): Public repository exclusively for hosting Windows installers, `latest.json` update manifests, and the `models` release tag.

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

### 1. Bump Version Numbers (1-Command)
Run the bump script to update `package.json`, `Cargo.toml`, `tauri.conf.json`, `installer/`, `index.html`, and `src/main.ts`, then commit & push:
```powershell
python scripts/bump_version.py X.Y.Z
```

### 2. Rebuild Python Sidecar (if `backend/` changed)
```powershell
pyinstaller --noconfirm --onefile --noconsole `
  --name resonance-backend-x86_64-pc-windows-msvc `
  --distpath src-tauri/binaries `
  --collect-all kokoro_onnx `
  --collect-all espeakng_loader `
  --collect-all phonemizer `
  --collect-all soundfile `
  --collect-all httpx `
  --hidden-import uvicorn.logging `
  --hidden-import uvicorn.loops.auto `
  --hidden-import uvicorn.protocols.http.auto `
  --hidden-import uvicorn.lifespan.on `
  --paths . `
  backend/run_server.py
```

### 3. Build & Sign the NSIS Updater Binary
Used by the **silent in-app auto-updater** (`plugins.updater.windows.installerArgs: ["/S"]`):
```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
$env:TAURI_SIGNING_PRIVATE_KEY = (Get-Content "$env:USERPROFILE\.tauri\resonance.key" -Raw).Trim()
$env:TAURI_SIGNING_PRIVATE_KEY_PASSWORD = ""
npm run tauri build -- --bundles nsis
```
If signing needs to be run separately:
```powershell
npx tauri signer sign "src-tauri\target\release\bundle\nsis\Resonance_X.Y.Z_x64-setup.exe"
```

### 4. Build the Custom 5-Step Installer + Uninstaller
Used for **website downloads** (`Resonance-Setup-vX.Y.Z.exe`). Models are **not** bundled (they are downloaded in-app from the `models` release tag):
1. Build the installer binary:
   ```powershell
   cd installer
   $env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
   npm run tauri build -- --no-bundle
   ```
2. Pack `payload.zip` containing `resonance.exe` and `resonance-backend.exe` (from `src-tauri/target/release/resonance.exe` and `src-tauri/binaries/resonance-backend-x86_64-pc-windows-msvc.exe` renamed to `resonance-backend.exe`).
3. Append `payload.zip` **AND the 16-byte trailer** (`8-byte u64 LE payload length` + `8-byte ASCII "RESONANC"`) to `installer/src-tauri/target/release/resonance-setup.exe`:
   ```powershell
   $b1 = [System.IO.File]::ReadAllBytes("installer\src-tauri\target\release\resonance-setup.exe")
   $b2 = [System.IO.File]::ReadAllBytes("installer\payload.zip")
   $lenBytes = [System.BitConverter]::GetBytes([uint64]$b2.Length)
   $magicBytes = [System.Text.Encoding]::ASCII.GetBytes("RESONANC")

   $fsOut = [System.IO.File]::Create("Resonance-Setup-vX.Y.Z.exe")
   $fsOut.Write($b1, 0, $b1.Length)
   $fsOut.Write($b2, 0, $b2.Length)
   $fsOut.Write($lenBytes, 0, 8)
   $fsOut.Write($magicBytes, 0, 8)
   $fsOut.Close()
   ```

### 5. Generate `latest.json` (No UTF-8 BOM)
Write `latest.json` using `[System.IO.File]::WriteAllText(..., [System.Text.UTF8Encoding]::new($false))` so Tauri's JSON parser does not fail on a BOM:
```json
{
  "version": "X.Y.Z",
  "notes": "Release notes summary.",
  "pub_date": "2026-12-01T00:00:00Z",
  "platforms": {
    "windows-x86_64": {
      "signature": "<contents of .exe.sig>",
      "url": "https://github.com/ChaniruWeerasinghe/Resonance-PC-Releases/releases/download/vX.Y.Z/Resonance_X.Y.Z_x64-setup.exe"
    }
  }
}
```

### 6. Publish to `Resonance-PC-Releases`
Upload `Resonance-Setup-vX.Y.Z.exe`, `Resonance_X.Y.Z_x64-setup.exe`, `Resonance_X.Y.Z_x64-setup.exe.sig`, and `latest.json` to tag `vX.Y.Z`:
```powershell
gh release create vX.Y.Z `
  "Resonance-Setup-vX.Y.Z.exe" `
  "src-tauri\target\release\bundle\nsis\Resonance_X.Y.Z_x64-setup.exe" `
  "src-tauri\target\release\bundle\nsis\Resonance_X.Y.Z_x64-setup.exe.sig" `
  "latest.json" `
  --repo ChaniruWeerasinghe/Resonance-PC-Releases `
  --title "Resonance vX.Y.Z"
```

## Offline Voice Pack (`models` Tag)
`kokoro-v1.0.onnx` and `voices-v1.0.bin` are hosted once on the `models` release tag in `Resonance-PC-Releases` and downloaded in-app on demand. They do not need to be re-uploaded on app releases unless the model files change.
