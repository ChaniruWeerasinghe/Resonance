use serde::Serialize;
use std::fs::{self, File};
use std::io::{self, Read, Seek, SeekFrom, Write};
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
fn is_uninstall_mode() -> bool {
    std::env::args().any(|a| a == "--uninstall")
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

fn write_uninstaller_binary(exe_path: &Path, target_dir: &Path, header_len: u64) {
    let uninstaller_path = target_dir.join("resonance-uninstall.exe");
    if let (Ok(mut src), Ok(mut dst)) = (File::open(exe_path), File::create(&uninstaller_path)) {
        let mut remaining = header_len;
        let mut buf = [0u8; 65536];
        while remaining > 0 {
            let chunk = (remaining as usize).min(buf.len());
            if let Ok(n) = src.read(&mut buf[..chunk]) {
                if n == 0 {
                    break;
                }
                let _ = dst.write_all(&buf[..n]);
                remaining -= n as u64;
            } else {
                break;
            }
        }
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
        let header_len = reader.start;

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
            let pct = 10 + (((i + 1) * 78) / total) as u8;
            emit_progress(&window, pct.min(88), &format!("Extracting {}", rel_path.display()));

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

        emit_progress(&window, 92, "Registering uninstaller & shortcuts...");
        write_uninstaller_binary(&exe_path, &target_dir, header_len);
        create_windows_shortcuts_and_reg(&target_dir, create_shortcut);
        emit_progress(&window, 100, "Installation complete");
    });

    Ok(())
}

fn create_windows_shortcuts_and_reg(install_dir: &Path, create_desktop: bool) {
    let exe_path = install_dir.join("resonance.exe");
    let uninst_path = install_dir.join("resonance-uninstall.exe");
    let exe_str = exe_path.to_string_lossy().replace('\'', "''");
    let uninst_str = uninst_path.to_string_lossy().replace('\'', "''");
    let work_str = install_dir.to_string_lossy().replace('\'', "''");

    let desktop_cmd = if create_desktop {
        format!(
            "$ws = New-Object -ComObject WScript.Shell; \
             $desk = [Environment]::GetFolderPath('Desktop'); \
             $d = $ws.CreateShortcut(\"$desk\\Resonance.lnk\"); \
             $d.TargetPath = '{exe_str}'; $d.WorkingDirectory = '{work_str}'; $d.Save();"
        )
    } else {
        String::new()
    };

    let start_cmd = format!(
        "$ws = New-Object -ComObject WScript.Shell; \
         $sm = \"$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs\\Resonance.lnk\"; \
         $s = $ws.CreateShortcut($sm); \
         $s.TargetPath = '{exe_str}'; $s.WorkingDirectory = '{work_str}'; $s.Save(); \
         $reg = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Resonance'; \
         New-Item -Path $reg -Force | Out-Null; \
         Set-ItemProperty -Path $reg -Name 'DisplayName' -Value 'Resonance'; \
         Set-ItemProperty -Path $reg -Name 'DisplayVersion' -Value '0.1.10'; \
         Set-ItemProperty -Path $reg -Name 'Publisher' -Value 'Chaniru Weerasinghe'; \
         Set-ItemProperty -Path $reg -Name 'DisplayIcon' -Value '{exe_str}'; \
         Set-ItemProperty -Path $reg -Name 'InstallLocation' -Value '{work_str}'; \
         Set-ItemProperty -Path $reg -Name 'UninstallString' -Value '\"{uninst_str}\" --uninstall'; \
         Set-ItemProperty -Path $reg -Name 'NoModify' -Value 1 -Type DWord; \
         Set-ItemProperty -Path $reg -Name 'NoRepair' -Value 1 -Type DWord;"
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
fn start_uninstall(window: Window, remove_data: bool) -> Result<(), String> {
    std::thread::spawn(move || {
        emit_progress(&window, 20, "Stopping Resonance...");
        let install_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(|d| d.to_path_buf()))
            .unwrap_or_else(|| PathBuf::from(get_default_install_dir()));

        let dir_str = install_dir.to_string_lossy().replace('\'', "''");
        let remove_data_cmd = if remove_data {
            format!("Remove-Item -Recurse -Force '{dir_str}\\output' -ErrorAction SilentlyContinue;")
        } else {
            String::new()
        };

        let ps_cmd = format!(
            "Stop-Process -Name 'resonance','resonance-backend' -Force -ErrorAction SilentlyContinue; \
             Remove-Item -Force \"$env:USERPROFILE\\Desktop\\Resonance.lnk\", \"$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs\\Resonance.lnk\" -ErrorAction SilentlyContinue; \
             Remove-Item -Recurse -Force 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Resonance' -ErrorAction SilentlyContinue; \
             Remove-Item -Force '{dir_str}\\resonance.exe', '{dir_str}\\resonance-backend.exe' -ErrorAction SilentlyContinue; \
             Remove-Item -Recurse -Force '{dir_str}\\models' -ErrorAction SilentlyContinue; \
             {remove_data_cmd}"
        );

        emit_progress(&window, 65, "Removing files & shortcuts...");
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x08000000;
            let _ = Command::new("powershell")
                .args(["-NoProfile", "-Command", &ps_cmd])
                .creation_flags(CREATE_NO_WINDOW)
                .output();

            // Schedule cleanup of resonance-uninstall.exe after it exits
            let _ = Command::new("cmd")
                .args(["/C", &format!("ping 127.0.0.1 -n 3 > nul & rmdir /s /q \"{}\"", install_dir.display())])
                .creation_flags(CREATE_NO_WINDOW)
                .spawn();
        }

        emit_progress(&window, 100, "Uninstall complete");
    });

    Ok(())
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
            is_uninstall_mode,
            get_default_install_dir,
            start_install,
            start_uninstall,
            launch_app
        ])
        .run(tauri::generate_context!())
        .expect("error while running Resonance Setup");
}
