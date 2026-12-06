use command_group::{CommandGroup, GroupChild};
use std::{
    fs,
    io::{self, BufRead, BufReader},
    net::TcpListener,
    path::PathBuf,
    process::{Command, Stdio},
    sync::{Arc, Condvar, Mutex},
    thread,
    time::{Duration, Instant},
};

#[derive(Default)]
pub struct Ready {
    result: Mutex<Option<Result<String, String>>>,
    changed: Condvar,
}

impl Ready {
    fn set(&self, value: Result<String, String>) {
        *self.result.lock().unwrap() = Some(value);
        self.changed.notify_all();
    }

    pub fn url(&self) -> Result<String, String> {
        let (result, _) = self
            .changed
            .wait_timeout_while(
                self.result.lock().unwrap(),
                Duration::from_secs(120),
                |state| state.is_none(),
            )
            .unwrap();
        result
            .clone()
            .unwrap_or_else(|| Err("本机服务启动超时，请重试。".into()))
    }
}

pub struct Backend {
    child: Mutex<Option<GroupChild>>,
    pub ready: Arc<Ready>,
}

impl Backend {
    pub fn launch(data_dir: PathBuf) -> io::Result<Self> {
        fs::create_dir_all(&data_dir)?;
        let executable = std::env::current_exe()?
            .with_file_name(format!("unilife-backend{}", std::env::consts::EXE_SUFFIX));
        let port = TcpListener::bind(("127.0.0.1", 0))?.local_addr()?.port();
        let mut cmd = Command::new(executable);
        cmd.env("UNILIFE_PORT", port.to_string())
            .env("UNILIFE_DATA_DIR", data_dir)
            .env("UNILIFE_DESKTOP", if tauri::is_dev() { "dev" } else { "1" })
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        let mut group = cmd.group();
        // Assign the suspended bootloader to a kill-on-close job before its Python worker starts.
        #[cfg(windows)]
        group.kill_on_drop(true).creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        let mut child = group.spawn()?;
        let stdout = child.inner().stdout.take().expect("piped backend stdout");
        let ready = Arc::new(Ready::default());
        let notify = ready.clone();
        thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if let Some(port) = line
                    .strip_prefix("UNILIFE_READY ")
                    .and_then(|s| s.parse::<u16>().ok())
                    .filter(|p| *p != 0)
                {
                    notify.set(Ok(format!("http://127.0.0.1:{port}")));
                }
            }
            notify.set(Err("本机后端已退出，请重新打开 UniLife-OS。".into()));
        });
        Ok(Self {
            child: Mutex::new(Some(child)),
            ready,
        })
    }

    pub fn stop(&self) {
        let Some(mut child) = self.child.lock().unwrap().take() else {
            return;
        };
        // EOF lets Uvicorn finish its lifespan and PyInstaller remove its extraction directory.
        drop(child.inner().stdin.take());
        let deadline = Instant::now() + Duration::from_secs(4);
        while Instant::now() < deadline {
            if matches!(child.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        // POSIX process group / Windows job: includes the one-file worker, not other Python apps.
        if let Err(error) = child.kill() {
            eprintln!("stop backend group: {error}");
        }
        if let Err(error) = child.wait() {
            eprintln!("reap backend: {error}");
        }
    }
}

impl Drop for Backend {
    fn drop(&mut self) {
        self.stop();
    }
}
