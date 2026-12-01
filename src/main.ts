import { getCurrentWindow } from "@tauri-apps/api/window";
import { check } from "@tauri-apps/plugin-updater";
import { relaunch } from "@tauri-apps/plugin-process";

const API_BASE = "http://127.0.0.1:8765";

interface VoiceOption {
  id: string;
  name: string;
  lang: string;
}

const state = {
  engine: "online" as "offline" | "online",
  voice: "en-US-AriaNeural",
  speed: 1.0,
  toastTimer: undefined as number | undefined,
};

const noteInput = document.getElementById("note-input") as HTMLTextAreaElement;
const charCountEl = document.getElementById("char-count") as HTMLSpanElement;
const validationMsgEl = document.getElementById("validation-msg") as HTMLSpanElement;
const generateBtn = document.getElementById("generate-btn") as HTMLButtonElement;
const pasteBtn = document.getElementById("paste-btn") as HTMLButtonElement;
const clearBtn = document.getElementById("clear-btn") as HTMLButtonElement;
const themeToggleBtn = document.getElementById("theme-toggle") as HTMLButtonElement;
const themeIconMoon = document.getElementById("theme-icon-moon");
const themeIconSun = document.getElementById("theme-icon-sun");
const statusPill = document.getElementById("backend-status") as HTMLSpanElement | null;
const statusText = statusPill?.querySelector(".status-text") as HTMLSpanElement | null;
const playerBox = document.getElementById("player-box") as HTMLDivElement;
const playerTitle = document.getElementById("player-title") as HTMLSpanElement;
const audioPlayer = document.getElementById("audio-player") as HTMLAudioElement;
const downloadLink = document.getElementById("download-link") as HTMLAnchorElement;
const toastEl = document.getElementById("toast") as HTMLDivElement;
const historyListEl = document.getElementById("history-list") as HTMLUListElement;
const clearHistoryBtn = document.getElementById("clear-history-btn") as HTMLButtonElement;

interface HistoryItem {
  text: string;
  filename: string;
  url: string;
  engine: string;
  format: string;
  createdAt: string;
}

const HISTORY_KEY = "resonance_history_v1";

function loadHistory(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    return raw ? (JSON.parse(raw) as HistoryItem[]) : [];
  } catch {
    return [];
  }
}

function saveHistory(items: HistoryItem[]): void {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(0, 10)));
  } catch {
    // Ignore storage quota errors
  }
}

function renderHistory(): void {
  const items = loadHistory();
  historyListEl.innerHTML = "";
  if (items.length === 0) {
    const empty = document.createElement("li");
    empty.className = "history-empty";
    empty.textContent = "No speech notes yet.";
    historyListEl.appendChild(empty);
    return;
  }

  items.forEach((item) => {
    const li = document.createElement("li");
    li.className = "history-item";
    li.innerHTML = `
      <div class="history-info">
        <p class="history-text"></p>
        <p class="history-meta">${item.engine.toUpperCase()} • ${item.format.toUpperCase()} • ${item.createdAt}</p>
      </div>
      <div class="history-actions">
        <button type="button" class="subtle-btn play-hist-btn">Play</button>
      </div>
    `;
    (li.querySelector(".history-text") as HTMLParagraphElement).textContent = item.text;
    (li.querySelector(".play-hist-btn") as HTMLButtonElement).addEventListener("click", () => {
      const audioUrl = `${API_BASE}${item.url}`;
      audioPlayer.src = audioUrl;
      downloadLink.href = audioUrl;
      downloadLink.download = item.filename;
      playerTitle.textContent = `${item.engine.toUpperCase()} • ${item.format.toUpperCase()}`;
      playerBox.classList.remove("hidden");
      switchTab("studio");
      void audioPlayer.play().catch(() => undefined);
    });
    historyListEl.appendChild(li);
  });
}

function showToast(message: string): void {
  if (state.toastTimer) {
    window.clearTimeout(state.toastTimer);
  }
  toastEl.textContent = message;
  toastEl.classList.remove("hidden");
  state.toastTimer = window.setTimeout(() => {
    toastEl.classList.add("hidden");
  }, 3500);
}

function validateNote(): boolean {
  const text = noteInput.value;
  charCountEl.textContent = `${text.length.toLocaleString()} / 20,000`;

  if (!text.trim()) {
    validationMsgEl.textContent = "Enter a note to generate speech.";
    return false;
  }
  if (text.length >= 19500) {
    validationMsgEl.textContent = "Approaching 20,000 character limit.";
    return true;
  }
  validationMsgEl.textContent = "";
  return true;
}

function setupDropdown(
  containerId: string,
  onSelect: (value: string, label: string) => void
): void {
  const container = document.getElementById(containerId);
  if (!container) return;
  const trigger = container.querySelector(".dropdown-trigger") as HTMLButtonElement;
  const valueSpan = container.querySelector(".dropdown-value") as HTMLSpanElement;
  const menu = container.querySelector(".dropdown-menu") as HTMLUListElement;

  trigger.addEventListener("click", (e) => {
    e.stopPropagation();
    document.querySelectorAll(".custom-dropdown.open").forEach((el) => {
      if (el !== container) el.classList.remove("open");
    });
    const isOpen = container.classList.toggle("open");
    trigger.setAttribute("aria-expanded", String(isOpen));
  });

  menu.addEventListener("click", (e) => {
    const target = (e.target as HTMLElement).closest(".dropdown-item") as HTMLLIElement | null;
    if (!target) return;
    const val = target.dataset.value ?? "";
    const label = target.textContent ?? val;
    menu.querySelectorAll(".dropdown-item").forEach((item) => item.classList.remove("selected"));
    target.classList.add("selected");
    valueSpan.textContent = label;
    container.classList.remove("open");
    trigger.setAttribute("aria-expanded", "false");
    onSelect(val, label);
  });
}

document.addEventListener("click", () => {
  document.querySelectorAll(".custom-dropdown.open").forEach((el) => {
    el.classList.remove("open");
  });
});

async function loadVoices(engine: "offline" | "online"): Promise<void> {
  const voiceContainer = document.getElementById("voice-dropdown");
  if (!voiceContainer) return;
  const menu = voiceContainer.querySelector(".dropdown-menu") as HTMLUListElement;
  const valueSpan = voiceContainer.querySelector(".dropdown-value") as HTMLSpanElement;

  try {
    const res = await fetch(`${API_BASE}/voices?engine=${engine}`);
    if (!res.ok) throw new Error("Failed to fetch voices");
    const data = (await res.json()) as { voices: VoiceOption[] };
    const voices = data.voices;

    menu.innerHTML = "";
    voices.forEach((v, idx) => {
      const li = document.createElement("li");
      li.className = idx === 0 ? "dropdown-item selected" : "dropdown-item";
      li.dataset.value = v.id;
      li.textContent = `${v.name} (${v.lang})`;
      menu.appendChild(li);
    });

    if (voices.length > 0) {
      state.voice = voices[0].id;
      valueSpan.textContent = `${voices[0].name} (${voices[0].lang})`;
    }
  } catch {
    valueSpan.textContent = "Engine offline";
    showToast("Could not reach local TTS engine.");
  }
}

async function checkHealth(): Promise<void> {
  if (!statusPill || !statusText) return;
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (!res.ok) throw new Error("Health check failed");
    const data = (await res.json()) as { status: string; offline_ready: boolean };
    statusText.textContent = data.offline_ready ? "Ready" : "Online Only";
    statusPill.className = "status-dot-pill status-ok";
  } catch {
    statusText.textContent = "Offline";
    statusPill.className = "status-dot-pill status-error";
  }
}

async function generateSpeech(): Promise<void> {
  if (!validateNote()) {
    showToast("Please write or paste a note first.");
    return;
  }

  generateBtn.disabled = true;
  generateBtn.classList.add("is-generating");

  try {
    const res = await fetch(`${API_BASE}/synthesize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: noteInput.value,
        engine: state.engine,
        voice: state.voice,
        speed: state.speed,
      }),
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Synthesis failed");
    }

    const audioUrl = `${API_BASE}${data.url}`;
    audioPlayer.src = audioUrl;
    downloadLink.href = audioUrl;
    downloadLink.download = data.filename;
    playerTitle.textContent = `${data.engine.toUpperCase()} • ${data.format.toUpperCase()}`;
    playerBox.classList.remove("hidden");
    await audioPlayer.play().catch(() => undefined);

    const history = loadHistory();
    history.unshift({
      text: noteInput.value.trim(),
      filename: data.filename,
      url: data.url,
      engine: data.engine,
      format: data.format,
      createdAt: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    });
    saveHistory(history);
    renderHistory();

    showToast("Speech note ready.");
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Could not generate speech.";
    showToast(msg);
  } finally {
    generateBtn.disabled = false;
    generateBtn.classList.remove("is-generating");
    generateBtn.textContent = "Generate Speech Note";
  }
}

themeToggleBtn.addEventListener("click", () => {
  const html = document.documentElement;
  const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
  themeIconMoon?.classList.toggle("hidden", next === "dark");
  themeIconSun?.classList.toggle("hidden", next !== "dark");
});

pasteBtn.addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    noteInput.value = text;
    validateNote();
    showToast("Pasted from clipboard.");
  } catch {
    showToast("Clipboard access unavailable.");
  }
});

clearBtn.addEventListener("click", () => {
  noteInput.value = "";
  validateNote();
});

noteInput.addEventListener("input", validateNote);
noteInput.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.key === "Enter") {
    void generateSpeech();
  }
});
generateBtn.addEventListener("click", generateSpeech);
clearHistoryBtn.addEventListener("click", () => {
  saveHistory([]);
  renderHistory();
  showToast("History cleared.");
});

setupDropdown("engine-dropdown", (val) => {
  state.engine = val === "online" ? "online" : "offline";
  void loadVoices(state.engine);
  void checkModelStatus();
});

setupDropdown("voice-dropdown", (val) => {
  state.voice = val;
});

setupDropdown("speed-dropdown", (val) => {
  state.speed = parseFloat(val) || 1.0;
  audioPlayer.playbackRate = state.speed;
});

validateNote();
renderHistory();
void checkHealth();
void loadVoices(state.engine);

// Custom frameless window controls
try {
  const appWindow = getCurrentWindow();
  document.getElementById("win-min")?.addEventListener("click", () => void appWindow.minimize());
  document.getElementById("win-max")?.addEventListener("click", () => void appWindow.toggleMaximize());
  document.getElementById("win-close")?.addEventListener("click", () => void appWindow.close());
} catch {
  // Ignore when running in browser preview
}

// Sidebar tabs
const navTabs = document.querySelectorAll<HTMLButtonElement>(".nav-tab");
const tabStudio = document.getElementById("tab-studio") as HTMLDivElement;
const tabHistory = document.getElementById("tab-history") as HTMLDivElement;

function switchTab(tab: "studio" | "history"): void {
  navTabs.forEach((btn) => btn.classList.toggle("active", btn.dataset.tab === tab));
  tabStudio.classList.toggle("hidden", tab !== "studio");
  tabHistory.classList.toggle("hidden", tab !== "history");
}

navTabs.forEach((btn) => {
  btn.addEventListener("click", () => {
    const target = btn.dataset.tab === "history" ? "history" : "studio";
    switchTab(target);
  });
});

// Info & Settings modals
const infoModal = document.getElementById("info-modal") as HTMLDivElement;
const settingsModal = document.getElementById("settings-modal") as HTMLDivElement;
const checkUpdateBtn = document.getElementById("check-update-btn") as HTMLButtonElement;
const updateStatusMsg = document.getElementById("update-status-msg") as HTMLParagraphElement;

document.getElementById("info-btn")?.addEventListener("click", () => infoModal.classList.remove("hidden"));
document.getElementById("close-info-btn")?.addEventListener("click", () => infoModal.classList.add("hidden"));
infoModal.addEventListener("click", (e) => {
  if (e.target === infoModal) infoModal.classList.add("hidden");
});

document.getElementById("settings-btn")?.addEventListener("click", () => settingsModal.classList.remove("hidden"));
document.getElementById("close-settings-btn")?.addEventListener("click", () => settingsModal.classList.add("hidden"));
settingsModal.addEventListener("click", (e) => {
  if (e.target === settingsModal) settingsModal.classList.add("hidden");
});

const updateProgressWrap = document.getElementById("update-progress-wrap") as HTMLDivElement;
const updateProgressFill = document.getElementById("update-progress-fill") as HTMLDivElement;
let pendingUpdate: Awaited<ReturnType<typeof check>> = null;

checkUpdateBtn.addEventListener("click", async () => {
  if (pendingUpdate) {
    checkUpdateBtn.disabled = true;
    checkUpdateBtn.textContent = "Downloading...";
    updateProgressWrap.classList.remove("hidden");
    let downloaded = 0;
    let total = 0;

    try {
      await pendingUpdate.downloadAndInstall((event) => {
        if (event.event === "Started") {
          total = event.data.contentLength ?? 0;
        } else if (event.event === "Progress") {
          downloaded += event.data.chunkLength;
          const dlMb = (downloaded / (1024 * 1024)).toFixed(1);
          if (total > 0) {
            const totalMb = (total / (1024 * 1024)).toFixed(1);
            const pct = Math.min(100, Math.round((downloaded / total) * 100));
            updateProgressFill.style.width = `${pct}%`;
            updateStatusMsg.textContent = `Downloading v${pendingUpdate?.version}... ${dlMb} MB / ${totalMb} MB (${pct}%)`;
          } else {
            updateStatusMsg.textContent = `Downloading v${pendingUpdate?.version}... ${dlMb} MB`;
          }
        } else if (event.event === "Finished") {
          updateProgressFill.style.width = "100%";
              updateProgressFill.style.width = "100%";
          updateStatusMsg.textContent = "Update installed. Restarting in a moment...";
        }
      });
      await relaunch();
    } catch {
      updateStatusMsg.textContent = "Update download failed.";
      checkUpdateBtn.disabled = false;
      checkUpdateBtn.textContent = "Download & Install";
    }
    return;
  }

  checkUpdateBtn.disabled = true;
  updateStatusMsg.textContent = "Checking for updates...";
  try {
    const update = await check();
    if (update) {
      pendingUpdate = update;
      updateStatusMsg.textContent = `Update v${update.version} is available.`;
      checkUpdateBtn.textContent = "Download & Install";
    } else {
      updateStatusMsg.textContent = "You are on the latest version (v0.1.10).";
    }
  } catch {
    updateStatusMsg.textContent = "No published releases found yet (v0.1.10).";
  } finally {
    checkUpdateBtn.disabled = false;
  }
});

// ---------------------------------------------------------------------------
// Model download (in-app offline voice pack)
// ---------------------------------------------------------------------------
const modelBanner = document.getElementById("model-download-banner") as HTMLDivElement;
const modelDlProgress = document.getElementById("model-dl-progress") as HTMLDivElement;
const modelDownloadBtn = document.getElementById("model-download-btn") as HTMLButtonElement;
const modelDlLabel = document.getElementById("model-dl-label") as HTMLSpanElement;
const modelDlPct = document.getElementById("model-dl-pct") as HTMLSpanElement;
const modelDlFill = document.getElementById("model-dl-fill") as HTMLDivElement;
const modelDlBytes = document.getElementById("model-dl-bytes") as HTMLSpanElement;

async function checkModelStatus(): Promise<void> {
  if (state.engine !== "offline") {
    modelBanner.classList.add("hidden");
    modelDlProgress.classList.add("hidden");
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/models/status`);
    if (!res.ok) return;
    const data = (await res.json()) as { ready: boolean };
    if (!data.ready) {
      modelBanner.classList.remove("hidden");
      modelDlProgress.classList.add("hidden");
    } else {
      modelBanner.classList.add("hidden");
      modelDlProgress.classList.add("hidden");
    }
  } catch {
    // backend not running yet — don't show banner
  }
}

function formatMb(bytes: number): string {
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

modelDownloadBtn.addEventListener("click", () => {
  modelBanner.classList.add("hidden");
  modelDlProgress.classList.remove("hidden");
  modelDownloadBtn.disabled = true;
  modelDlLabel.textContent = "Connecting...";
  modelDlPct.textContent = "0%";
  modelDlFill.style.width = "0%";
  modelDlBytes.textContent = "";

  const es = new EventSource(`${API_BASE}/models/download/stream`);

  es.onmessage = (e) => {
    try {
      const msg = JSON.parse(e.data) as {
        event: string;
        file?: string;
        downloaded?: number;
        total?: number;
        pct?: number;
        message?: string;
      };

      if (msg.event === "busy") {
        modelDlLabel.textContent = "Download already in progress...";
        return;
      }

      if (msg.event === "skip") {
        modelDlLabel.textContent = `Skipping ${msg.file ?? ""}...`;
        return;
      }

      if (msg.event === "progress") {
        const pct = msg.pct ?? 0;
        const dl = msg.downloaded ?? 0;
        const tot = msg.total ?? 0;
        modelDlFill.style.width = `${pct}%`;
        modelDlPct.textContent = `${pct}%`;
        modelDlLabel.textContent = `Downloading ${msg.file ?? ""}...`;
        modelDlBytes.textContent =
          tot > 0 ? `${formatMb(dl)} / ${formatMb(tot)}` : formatMb(dl);
        return;
      }

      if (msg.event === "file_done") {
        modelDlLabel.textContent = `${msg.file ?? "File"} ready.`;
        return;
      }

      if (msg.event === "done") {
        es.close();
        modelDlFill.style.width = "100%";
        modelDlPct.textContent = "100%";
        modelDlLabel.textContent = "Voice pack installed.";
        modelDlBytes.textContent = "";
        showToast("Offline voice pack ready. You can now use Offline mode.");
        // Reload voices now that models exist
        void loadVoices("offline");
        setTimeout(() => {
          modelDlProgress.classList.add("hidden");
        }, 3000);
        return;
      }

      if (msg.event === "error") {
        es.close();
        modelDlLabel.textContent = `Download failed: ${msg.message ?? "unknown error"}`;
        modelDlPct.textContent = "";
        modelDownloadBtn.disabled = false;
        // Show banner again so user can retry
        setTimeout(() => {
          modelDlProgress.classList.add("hidden");
          modelBanner.classList.remove("hidden");
        }, 4000);
      }
    } catch {
      // ignore parse errors
    }
  };

  es.onerror = () => {
    es.close();
    modelDlLabel.textContent = "Connection to backend lost. Please retry.";
    modelDlPct.textContent = "";
    modelDownloadBtn.disabled = false;
    setTimeout(() => {
      modelDlProgress.classList.add("hidden");
      modelBanner.classList.remove("hidden");
    }, 3000);
  };
});

// Check model status on startup
void checkModelStatus();

// Silent startup update check
void (async () => {
  try {
    const update = await check();
    if (update) {
      pendingUpdate = update;
      updateStatusMsg.textContent = `Update v${update.version} is available.`;
      checkUpdateBtn.textContent = "Download & Install";
      document.getElementById("settings-btn")?.classList.add("has-update");
      showToast(`Update v${update.version} available — open Settings to install.`);
    }
  } catch {
    // Ignore startup check failures (e.g. offline)
  }
})();

// ---------------------------------------------------------------------------
// Custom Audio Player
// ---------------------------------------------------------------------------
const playerPlayBtn = document.getElementById("player-play-btn") as HTMLButtonElement;
const playIcon = document.getElementById("play-icon") as unknown as SVGElement;
const pauseIcon = document.getElementById("pause-icon") as unknown as SVGElement;
const playerSeek = document.getElementById("player-seek") as HTMLInputElement;
const playerTime = document.getElementById("player-time") as HTMLSpanElement;

function fmtTime(sec: number): string {
  if (!isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s < 10 ? "0" : ""}${s}`;
}

function syncPlayIcons(): void {
  const playing = !audioPlayer.paused && !audioPlayer.ended;
  playIcon.classList.toggle("hidden", playing);
  pauseIcon.classList.toggle("hidden", !playing);
}

playerPlayBtn.addEventListener("click", () => {
  if (audioPlayer.paused) {
    void audioPlayer.play().catch(() => undefined);
  } else {
    audioPlayer.pause();
  }
});

audioPlayer.addEventListener("play", syncPlayIcons);
audioPlayer.addEventListener("pause", syncPlayIcons);
audioPlayer.addEventListener("ended", () => {
  syncPlayIcons();
  playerSeek.value = "0";
});

audioPlayer.addEventListener("loadedmetadata", () => {
  playerTime.textContent = `0:00 / ${fmtTime(audioPlayer.duration)}`;
  playerSeek.value = "0";
});

audioPlayer.addEventListener("timeupdate", () => {
  const dur = audioPlayer.duration || 0;
  const cur = audioPlayer.currentTime || 0;
  playerSeek.value = dur > 0 ? String((cur / dur) * 100) : "0";
  playerTime.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;
});

playerSeek.addEventListener("input", () => {
  const dur = audioPlayer.duration || 0;
  if (dur > 0) {
    audioPlayer.currentTime = (parseFloat(playerSeek.value) / 100) * dur;
  }
});
