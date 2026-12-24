#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};
use tauri::{Manager, RunEvent};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

// Dedicated loopback port so installed desktop app never collides with dev backend on 8000.
const DESKTOP_PORT: &str = "18421";
const LOOPBACK_ADDR: &str = "127.0.0.1:18421";
const LOOPBACK_URL: &str = "http://127.0.0.1:18421/";

fn find_sidecar_binary() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?;
    for candidate in [
        "bharatlaw-backend.exe",
        "bharatlaw-backend-x86_64-pc-windows-msvc.exe",
        "bharatlaw-backend",
    ] {
        let p = dir.join(candidate);
        if p.exists() {
            return Some(p);
        }
    }
    None
}

fn spawn_local_backend() -> Option<Child> {
    if TcpStream::connect(LOOPBACK_ADDR).is_ok() {
        return None;
    }

    let sidecar_path = find_sidecar_binary()?;
    let mut cmd = Command::new(sidecar_path);
    cmd.env("BHARATLAW_DESKTOP_PORT", DESKTOP_PORT)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());

    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);

    cmd.spawn().ok()
}

fn wait_for_backend(timeout: Duration) {
    let start = Instant::now();
    while start.elapsed() < timeout {
        if TcpStream::connect(LOOPBACK_ADDR).is_ok() {
            return;
        }
        thread::sleep(Duration::from_millis(200));
    }
}

fn kill_child_tree(state: &Arc<Mutex<Option<Child>>>) {
    if let Ok(mut guard) = state.lock() {
        if let Some(mut child) = guard.take() {
            #[cfg(target_os = "windows")]
            {
                let pid = child.id().to_string();
                let _ = Command::new("taskkill")
                    .args(["/F", "/T", "/PID", &pid])
                    .creation_flags(CREATE_NO_WINDOW)
                    .stdin(Stdio::null())
                    .stdout(Stdio::null())
                    .stderr(Stdio::null())
                    .status();
            }
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

fn main() {
    let child_state = Arc::new(Mutex::new(spawn_local_backend()));
    wait_for_backend(Duration::from_secs(30));

    let cleanup_state = Arc::clone(&child_state);
    let app = tauri::Builder::default()
        .setup(|app| {
            if let Some(window) = app.get_webview_window("main") {
                if let Ok(url) = LOOPBACK_URL.parse() {
                    let _ = window.navigate(url);
                }
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build BharatLaw AI Desktop application");

    app.run(move |_handle, event| {
        if let RunEvent::Exit | RunEvent::ExitRequested { .. } = event {
            kill_child_tree(&cleanup_state);
        }
    });
}
