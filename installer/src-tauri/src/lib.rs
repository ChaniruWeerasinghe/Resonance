use serde::Serialize;
use std::fs::{self, File};
use std::io::{self, Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};
use std::process::Command;
use tauri::{Emitter, Window};
use zip::ZipArchive;

const TRAILER_MAGIC: &[u8; 8] = b"RESONANC";

#[derive(Clone, Serialize)]
struct ProgressPayload {
    percent: u8,
    status: String,
}

#[tauri::command]
fn get_default_install_dir() -> String {
    let base = std::env::var("LOCALAPPDATA")
        .unwrap_or_else(|_| std::env::var("USERPROFILE").unwrap_or_else(|_| "C:\\Users\\Public".into()));
    PathBuf::from(base).join("Resonance").to_string_lossy().to_string()
}

fn emit_progress(window: &Window, percent: u8, status: &str) {
    let _ = window.emit(
        "install-progress",
        ProgressPayload {
            percent,
            status: status.to_string(),
        },
    );
}

struct SubReader {
    file: File,
    pos: u64,
    start: u64,
    len: u64,
}

impl SubReader {
    fn open_payload(exe_path: &Path) -> Result<Self, String> {
        let mut file = File::open(exe_path).map_err(|e| format!("Cannot open installer: {e}"))?;
        let total_len = file.metadata().map_err(|e| format!("Metadata error: {e}"))?.len();
        if total_len < 16 {
            return Err("Installer payload trailer missing.".into());
        }
        file.seek(SeekFrom::End(-16)).map_err(|e| format!("Seek error: {e}"))?;
        let mut trailer = [0u8; 16];
        file.read_exact(&mut trailer).map_err(|e| format!("Read trailer error: {e}"))?;
        if &trailer[8..16] != TRAILER_MAGIC {
            return Err("Installer payload not attached.".into());
        }
        let payload_len = u64::from_le_bytes(trailer[0..8].try_into().unwrap());
        let start = total_len
            .checked_sub(16 + payload_len)
            .ok_or_else(|| "Corrupt payload size.".to_string())?;
        file.seek(SeekFrom::Start(start)).map_err(|e| format!("Seek start error: {e}"))?;
        Ok(Self {
            file,
            pos: 0,
            start,
            len: payload_len,
        })
    }
}

impl Read for SubReader {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        let remaining = self.len.saturating_sub(self.pos) as usize;
        if remaining == 0 {
            return Ok(0);
        }
        let to_read = buf.len().min(remaining);
        let n = self.file.read(&mut buf[..to_read])?;
        self.pos += n as u64;
        Ok(n)
    }
}

impl Seek for SubReader {
    fn seek(&mut self, style: SeekFrom) -> io::Result<u64> {
        let next = match style {
            SeekFrom::Start(offset) => offset as i64,
            SeekFrom::End(offset) => self.len as i64 + offset,
            SeekFrom::Current(offset) => self.pos as i64 + offset,
        };
        if next < 0 {
            return Err(io::Error::new(io::ErrorKind::InvalidInput, "Negative seek"));
        }
        let clamped = (next as u64).min(self.len);
        self.file.seek(SeekFrom::Start(self.start + clamped))?;
        self.pos = clamped;
        Ok(self.pos)
    }
}

#[tauri::command]
fn start_install(window: Window, install_dir: String, create_shortcut: bool) -> Result<(), String> {
    let target_dir = PathBuf::from(install_dir.trim());
    if target_dir.as_os_str().is_empty() {
        return Err("Install directory cannot be empty.".into());
    }

    std::thread::spawn(move || {
        emit_progress(&window, 5, "Creating install directory...");
        if let Err(e) = fs::create_dir_all(&target_dir) {
            emit_progress(&window, 0, &format!("Error: {e}"));
            return;
        }

        let exe_path = match std::env::current_exe() {
            Ok(p) => p,
            Err(e) => {
                emit_progress(&window, 0, &format!("Error locating installer: {e}"));
                return;
            }
        };

        let reader = match SubReader::open_payload(&exe_path) {
            Ok(r) => r,
            Err(e) => {
                emit_progress(&window, 0, &e);
                return;
            }
        };

        let mut archive = match ZipArchive::new(reader) {
            Ok(a) => a,
            Err(e) => {
                emit_progress(&window, 0, &format!("Archive error: {e}"));
                return;
            }
        };

        let total = archive.len().max(1);
        for i in 0..archive.len() {
            let mut file = match archive.by_index(i) {
                Ok(f) => f,
                Err(_) => continue,
            };

            let rel_path = match file.enclosed_name() {
                Some(p) => p.to_path_buf(),
                None => continue,
            };

            let out_path = target_dir.join(&rel_path);
            let pct = 10 + (((i + 1) * 80) / total) as u8;
            emit_progress(&window, pct.min(90), &format!("Extracting {}", rel_path.display()));

            if file.is_dir() {
                let _ = fs::create_dir_all(&out_path);
            } else {
                if let Some(parent) = out_path.parent() {
                    let _ = fs::create_dir_all(parent);
                }
                if let Ok(mut outfile) = File::create(&out_path) {
                    let _ = io::copy(&mut file, &mut outfile);
                }
            }
        }

        emit_progress(&window, 94, "Creating shortcuts...");
        create_windows_shortcuts(&target_dir, create_shortcut);
        emit_progress(&window, 100, "Installation complete");
    });

    Ok(())
}

fn create_windows_shortcuts(install_dir: &Path, create_desktop: bool) {
    let exe_path = install_dir.join("resonance.exe");
    let exe_str = exe_path.to_string_lossy().replace('\'', "''");
    let work_str = install_dir.to_string_lossy().replace('\'', "''");

    let desktop_cmd = if create_desktop {
        format!(
            "$ws = New-Object -ComObject WScript.Shell; \
             $d = $ws.CreateShortcut(\"$env:USERPROFILE\\Desktop\\Resonance.lnk\"); \
             $d.TargetPath = '{exe_str}'; $d.WorkingDirectory = '{work_str}'; $d.Save();"
        )
    } else {
        String::new()
    };

    let start_cmd = format!(
        "$ws = New-Object -ComObject WScript.Shell; \
         $sm = \"$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs\\Resonance.lnk\"; \
         $s = $ws.CreateShortcut($sm); \
         $s.TargetPath = '{exe_str}'; $s.WorkingDirectory = '{work_str}'; $s.Save();"
    );

    let full_cmd = format!("{desktop_cmd} {start_cmd}");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x08000000;
        let _ = Command::new("powershell")
            .args(["-NoProfile", "-Command", &full_cmd])
            .creation_flags(CREATE_NO_WINDOW)
            .output();
    }
}

#[tauri::command]
fn launch_app(install_dir: String) -> Result<(), String> {
    let exe = PathBuf::from(install_dir.trim()).join("resonance.exe");
    if !exe.exists() {
        return Err("Resonance executable not found.".into());
    }
    Command::new(exe)
        .spawn()
        .map_err(|e| format!("Failed to launch Resonance: {e}"))?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            get_default_install_dir,
            start_install,
            launch_app
        ])
        .run(tauri::generate_context!())
        .expect("error while running Resonance Setup");
}
