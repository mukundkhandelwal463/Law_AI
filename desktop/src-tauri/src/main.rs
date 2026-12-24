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

const LOOPBACK_ADDR: &str = "127.0.0.1:8000";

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
    // If user already has the local engine running on loopback, reuse it safely.
    if TcpStream::connect(LOOPBACK_ADDR).is_ok() {
        return None;
    }

    let sidecar_path = find_sidecar_binary()?;
    let mut cmd = Command::new(sidecar_path);
    cmd.stdin(Stdio::null())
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

fn kill_child(state: &Arc<Mutex<Option<Child>>>) {
    if let Ok(mut guard) = state.lock() {
        if let Some(mut child) = guard.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

fn main() {
    let child_state = Arc::new(Mutex::new(spawn_local_backend()));
    wait_for_backend(Duration::from_secs(20));

    let cleanup_state = Arc::clone(&child_state);
    let app = tauri::Builder::default()
        .setup(|app| {
            if let Some(window) = app.get_webview_window("main") {
                if let Ok(url) = "http://127.0.0.1:8000/".parse() {
                    let _ = window.navigate(url);
                }
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build BharatLaw AI Desktop application");

    app.run(move |_handle, event| {
        if let RunEvent::Exit | RunEvent::ExitRequested { .. } = event {
            kill_child(&cleanup_state);
        }
    });
}
