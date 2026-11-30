# Resonance Project Tasks

## Completed
- [x] Git & GitHub repo setup (`Resonance` and `Resonance-PC-Releases`)
- [x] Python TTS engine (`kokoro-onnx` offline + `edge-tts` online) and FastAPI server
- [x] Offline Kokoro model files downloaded into `models/`
- [x] Tauri v2 desktop app shell + custom frameless titlebar (Minimize, Maximize, Close)
- [x] Custom Resonance logo, wordmark, and Windows app icon
- [x] Light & Dark mode, custom dropdowns, tiny custom scrollbars, hidden page scroll
- [x] Floating left icon tabs (`Create Note`, `Recent Notes`) with hover tags
- [x] Full-window responsive About page with social links & GitHub hover dropdown
- [x] Settings & Software Updates UI (checks `Resonance-PC-Releases`)
- [x] Documentation (`docs/RELEASE_GUIDE.md`, `docs/SMARTSCREEN_WARNING.md`, `web/WEB_PLAN.md`)

## Remaining Tasks
- [x] Wire `tauri-plugin-updater` + generate Tauri signing keypair for 1-click auto-updates
- [ ] Bundle Python TTS backend (`PyInstaller` sidecar) so friends don't need Python installed
- [ ] Build final Windows installer (`npm run tauri build`)
- [ ] Publish first release (`v0.1.0`) to `Resonance-PC-Releases`
- [ ] Build the Resonance landing & download website (`web/`)
- [ ] Final report: total disk space (MB) and Wi-Fi data (MB) used
