#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::process::Command;

fn main() {
    // Launch Tauri 2 desktop window pointing at the local BharatLaw AI offline backend/frontend.
    // To bundle a standalone Python sidecar in production releases, compile FastAPI with PyInstaller
    // and register it under tauri.conf.json -> bundle.externalBin.
    let _ = Command::new("powershell")
        .args(["-NoProfile", "-Command", "Write-Output 'BharatLaw AI Offline Window Initialized'"]);

    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("error while running BharatLaw AI Offline Desktop application");
}
