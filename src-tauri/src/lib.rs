use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::Manager;

struct BackendProcess(Mutex<Option<Child>>);

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_process::init())
        .setup(|app| {
            let mut spawned: Option<Child> = None;
            if let Ok(exe_path) = std::env::current_exe() {
                if let Some(dir) = exe_path.parent() {
                    let sidecar = dir.join("resonance-backend.exe");
                    if sidecar.exists() {
                        #[cfg(windows)]
                        {
                            use std::os::windows::process::CommandExt;
                            const CREATE_NO_WINDOW: u32 = 0x08000000;
                            if let Ok(child) = Command::new(&sidecar)
                                .creation_flags(CREATE_NO_WINDOW)
                                .spawn()
                            {
                                spawned = Some(child);
                            }
                        }
                        #[cfg(not(windows))]
                        {
                            if let Ok(child) = Command::new(&sidecar).spawn() {
                                spawned = Some(child);
                            }
                        }
                    }
                }
            }
            app.manage(BackendProcess(Mutex::new(spawned)));
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                let state = window.state::<BackendProcess>();
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                    }
                };
            }
        })
        .build(tauri::generate_context!())
        .expect("error while building Resonance")
        .run(|app_handle, event| {
            if let tauri::RunEvent::Exit = event {
                let state = app_handle.state::<BackendProcess>();
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                    }
                };
            }
        });
}
