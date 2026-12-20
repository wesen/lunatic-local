//! Same-owner local control. One bounded request per connection.
use super::*;
use std::{
    fs,
    io::{Read, Write},
    os::unix::{
        fs::MetadataExt,
        net::{UnixListener, UnixStream},
    },
    path::{Path, PathBuf},
    time::Duration,
};

pub struct Server(PathBuf);
impl Drop for Server {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

fn handle(reg: &Registry, stream: &mut UnixStream) -> Result<Value> {
    let mut size = [0; 4];
    stream.read_exact(&mut size)?;
    let len = u32::from_be_bytes(size) as usize;
    ensure!(len <= 2 * MAX_BYTES, "frame exceeds budget");
    let mut buf = vec![0; len];
    stream.read_exact(&mut buf)?;
    let req: Value = serde_json::from_slice(&buf)?;
    let name = req["name"].as_str().unwrap_or("");
    let expected = req["expected"].as_u64();
    match req["action"].as_str() {
        Some("list") => Ok(reg.list()),
        Some("drain") => reg.drain(name),
        Some("inspect") => reg.inspect(name),
        Some("attach" | "replace") => {
            ensure!(
                (req["action"] == "replace") == expected.is_some(),
                "expected revision required on replace"
            );
            let rev = reg.attach(name, &serde_json::to_vec(&req["file"])?, expected)?;
            Ok(json!({"name":name,"revision":rev}))
        }
        Some("detach") => {
            reg.detach(name, expected.context("revision required")?)?;
            Ok(json!({"detached":name}))
        }
        _ => bail!("unknown action"),
    }
}
pub fn serve(path: &Path) -> Result<Server> {
    let meta = fs::metadata(path.parent().context("expected private socket directory")?)?;
    ensure!(
        meta.uid() == unsafe { libc::geteuid() } && meta.mode() & 0o077 == 0,
        "socket directory must be private and owned by this user"
    );
    let listener = UnixListener::bind(path)?;
    let guard = Server(path.into());
    let reg = Arc::new(Registry::default());
    ACTIVE
        .set(reg.clone())
        .map_err(|_| anyhow::anyhow!("registry already started"))?;
    std::thread::Builder::new()
        .name("inference-control".into())
        .spawn(move || {
            for conn in listener.incoming() {
                let Ok(mut stream) = conn else { break };
                // Private directory restricts connects. Bound stalls on the local operator channel.
                let timeout = Some(Duration::from_secs(5));
                if stream.set_read_timeout(timeout).is_err()
                    || stream.set_write_timeout(timeout).is_err()
                {
                    continue;
                }
                let result =
                    handle(&reg, &mut stream).unwrap_or_else(|e| json!({"error":format!("{e:#}")}));
                let _ = serde_json::to_writer(&mut stream, &result);
            }
        })?;
    Ok(guard)
}

fn query(path: &Path, request: Value) -> Result<Value> {
    let mut s = UnixStream::connect(path)?;
    let body = serde_json::to_vec(&request)?;
    ensure!(body.len() <= 2 * MAX_BYTES, "frame exceeds budget");
    s.write_all(&(body.len() as u32).to_be_bytes())?;
    s.write_all(&body)?;
    let reply: Value = serde_json::from_reader(s.take((2 * MAX_BYTES) as u64))?;
    if let Some(msg) = reply["error"].as_str() {
        bail!("{msg}")
    }
    Ok(reply)
}
fn artifact(path: &Path) -> Result<Value> {
    let bytes = if path.extension().is_some_and(|s| s == "ts") {
        let result = std::process::Command::new("node")
            .arg("tools/decoding-compiler/programs.mjs")
            .arg(path)
            .output()?;
        ensure!(
            result.status.success(),
            "{}",
            String::from_utf8_lossy(&result.stderr)
        );
        result.stdout
    } else {
        ensure!(
            fs::metadata(path)?.len() <= MAX_BYTES as u64,
            "artifact too large"
        );
        fs::read(path)?
    };
    Ok(serde_json::from_slice(&bytes)?)
}
pub fn cli(path: &Path, args: &[String]) -> Result<()> {
    let (action, rest) = args.split_first().context("expected program command")?;
    let mut name = rest.first().map_or("", String::as_str);
    let mut request = json!({"action":action});
    match (action.as_str(), rest.len()) {
        ("watch", 1) => loop {
            let v = query(path, json!({"action":"drain","name":name}))?;
            if v["events"].as_array().is_some_and(|e| !e.is_empty()) {
                println!("{v}");
            } else {
                std::thread::sleep(Duration::from_millis(100));
            }
        },
        ("list", 0) | ("inspect" | "drain", 1) => (),
        ("attach", 1 | 2) => {
            let file = Path::new(rest.last().unwrap());
            if rest.len() == 1 {
                name = file
                    .file_stem()
                    .and_then(|n| n.to_str())
                    .context("bad name")?;
            }
            request["file"] = artifact(file)?;
        }
        ("replace", 2) | ("detach", 1) => {
            request["expected"] =
                query(path, json!({"action":"inspect","name":name}))?["revision"].clone();
            if rest.len() == 2 {
                request["file"] = artifact(Path::new(&rest[1]))?;
            }
        }
        _ => {
            bail!("use list | inspect NAME | attach [NAME] FILE | replace NAME FILE | detach NAME")
        }
    }
    request["name"] = json!(name);
    println!("{}", query(path, request)?);
    Ok(())
}
