#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod sidecar;

use sidecar::Backend;
use tauri::{Manager, RunEvent, State, WindowEvent};

struct Desktop(Result<Backend, String>);

#[tauri::command]
async fn get_backend_url(state: State<'_, Desktop>) -> Result<String, String> {
    let ready = state.0.as_ref().map_err(Clone::clone)?.ready.clone();
    tauri::async_runtime::spawn_blocking(move || ready.url())
        .await
        .map_err(|e| e.to_string())?
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let backend = app.path().app_data_dir().map_err(|e| e.to_string())
                .and_then(|dir| Backend::launch(dir).map_err(|e| e.to_string()));
            app.manage(Desktop(backend));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![get_backend_url])
        .build(tauri::generate_context!())
        .expect("initialize UniLife desktop")
        .run(|app, event| {
            if matches!(&event, RunEvent::WindowEvent { label, event: WindowEvent::Destroyed, .. } if label == "main")
                || matches!(event, RunEvent::Exit)
            {
                if let Ok(backend) = &app.state::<Desktop>().0 {
                    backend.stop();
                }
            }
        });
}
