use anyhow::{Result, bail, ensure};
use eventsource_stream::Eventsource;
use futures::StreamExt;
use reqwest::{Client, RequestBuilder};
use rusqlite::{Connection, params};
use serde_json::{Value as V, json};
use std::{
    path::PathBuf,
    sync::{
        Arc, Mutex, OnceLock,
        atomic::{AtomicUsize, Ordering},
    },
    time::Duration,
};
mod context;
mod mcp;
mod tools;
uniffi::setup_scaffolding!();
static NEXT: AtomicUsize = AtomicUsize::new(0);
const URLS: [&str; 2] = ["https://jarvisai.to/v1", "https://sub.omniai.cc/v1"];
struct Pool {
    http: Client,
    urls: [String; 2],
    keys: [String; 2],
    models: [Vec<String>; 2],
    model: String,
    pin: usize,
}
impl Pool {
    fn auth(&self, i: usize, r: RequestBuilder) -> RequestBuilder {
        let r = r.bearer_auth(&self.keys[i]);
        if i == 0 {
            r.header("x-openai-actor-authorization", "local-image-extension")
        } else {
            r
        }
    }
    async fn catalog(&self, i: usize) -> Result<Vec<String>> {
        let data = self
            .auth(i, self.http.get(format!("{}/models", self.urls[i])))
            .timeout(Duration::from_secs(15))
            .send()
            .await?
            .error_for_status()?
            .json::<V>()
            .await?;
        Ok(data["data"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|x| x["id"].as_str().filter(|s| !s.is_empty()).map(String::from))
            .collect())
    }
    async fn open(urls: [String; 2], keys: [String; 2], requested: String) -> Result<Self> {
        ensure!(
            keys.iter().all(|s| !s.trim().is_empty()) && keys[0] != keys[1],
            "Set separate provider credentials"
        );
        let http = Client::builder()
            .redirect(reqwest::redirect::Policy::none())
            .tcp_keepalive(Duration::from_secs(30))
            .http2_keep_alive_interval(Duration::from_secs(25))
            .connect_timeout(Duration::from_secs(8))
            .timeout(Duration::from_secs(60))
            .build()?;
        let mut p = Self {
            http,
            urls,
            keys,
            models: Default::default(),
            model: requested,
            pin: NEXT.fetch_add(1, Ordering::Relaxed) % 2,
        };
        let (a, b) = tokio::join!(p.catalog(0), p.catalog(1));
        p.models = [a.unwrap_or_default(), b.unwrap_or_default()];
        let mut merged = Vec::new();
        for m in p.models.iter().flatten() {
            if !merged.contains(m) {
                merged.push(m.clone())
            }
        }
        if p.model.is_empty() {
            p.model = merged
                .first()
                .cloned()
                .ok_or_else(|| anyhow::anyhow!("No catalog available"))?
        }
        ensure!(merged.contains(&p.model), "Model absent from catalogs");
        if !p.models[p.pin].contains(&p.model) {
            p.pin ^= 1
        }
        Ok(p)
    }
    async fn send(&mut self, body: &V, emit: &dyn Sink) -> Result<V> {
        for i in [self.pin, self.pin ^ 1] {
            if !self.models[i].contains(&self.model) {
                continue;
            }
            let req = self
                .auth(i, self.http.post(format!("{}/responses", self.urls[i])))
                .json(body);
            let response = match req.send().await {
                Ok(r) if r.status() == 429 || r.status().is_server_error() => continue,
                Ok(r) if r.status().is_success() => r,
                Ok(r) => bail!("Request rejected: {}", r.status()),
                Err(e) if e.is_timeout() || e.is_connect() => continue,
                Err(_) => bail!("Transport failed"),
            };
            let mut events = response.bytes_stream().eventsource();
            let mut visible = false;
            let mut pending = String::new();
            let mut last = std::time::Instant::now();
            while let Some(event) = events.next().await {
                let Ok(event) = event else { break };
                if event.data == "[DONE]" {
                    break;
                }
                let Ok(v) = serde_json::from_str::<V>(&event.data) else {
                    if !pending.is_empty() {
                        emit.push(pending);
                    }
                    bail!("Invalid stream event");
                };
                match v["type"].as_str() {
                    Some("response.output_text.delta") => {
                        pending.push_str(v["delta"].as_str().unwrap_or_default());
                        if !visible || last.elapsed() >= Duration::from_millis(24) {
                            emit.push(std::mem::take(&mut pending));
                            last = std::time::Instant::now();
                            visible = true;
                        }
                    }
                    Some("response.completed" | "response.incomplete") => {
                        if !pending.is_empty() {
                            emit.push(pending)
                        }
                        self.pin = i;
                        return Ok(v["response"].clone());
                    }
                    Some("error" | "response.failed") => {
                        if !pending.is_empty() {
                            emit.push(pending);
                        }
                        bail!("Generation failed")
                    }
                    _ => (),
                }
            }
            if !pending.is_empty() {
                emit.push(pending)
            }
            ensure!(!visible, "Interrupted stream; partial answer retained");
        }
        bail!("No available endpoint for this model")
    }
}
#[uniffi::export(callback_interface)]
pub trait Sink: Send + Sync {
    fn push(&self, text: String);
}
struct Session {
    pool: Pool,
    db: Connection,
    root: PathBuf,
    id: String,
    prefix: String,
    mcp: mcp::Registry,
}
impl Session {
    fn init(mut pool: Pool, path: String, root: PathBuf, id: String) -> Result<Self> {
        let mcp = mcp::Registry::load(&path)?;
        let db = Connection::open(path)?;
        db.execute_batch("PRAGMA journal_mode=WAL; PRAGMA mmap_size=16777216; CREATE TABLE IF NOT EXISTS summaries(chat TEXT PRIMARY KEY,cursor INTEGER,notes TEXT);CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY,chat TEXT,user TEXT,answer TEXT DEFAULT '',events TEXT DEFAULT '[]'); CREATE INDEX IF NOT EXISTS recent ON turns(chat,id);CREATE TABLE IF NOT EXISTS sent(chat TEXT,hash TEXT,PRIMARY KEY(chat,hash));CREATE TABLE IF NOT EXISTS pins(chat TEXT PRIMARY KEY,endpoint INTEGER,model TEXT);")?;
        if let Ok((i, m)) =
            db.query_row("SELECT endpoint,model FROM pins WHERE chat=?", [&id], |r| {
                Ok((r.get::<_, usize>(0)?, r.get::<_, String>(1)?))
            })
        {
            ensure!(
                pool.models.iter().any(|v| v.contains(&m)),
                "Saved model unavailable"
            );
            pool.model = m;
            pool.pin = if pool
                .models
                .get(i)
                .is_some_and(|catalog| catalog.contains(&pool.model))
            {
                i
            } else {
                pool.models
                    .iter()
                    .position(|catalog| catalog.contains(&pool.model))
                    .unwrap_or(pool.pin)
            }
        }
        let prefix = context::prefix(&root);
        Ok(Self {
            pool,
            db,
            root,
            id,
            prefix,
            mcp,
        })
    }
    async fn turn(&mut self, user: String, sink: &dyn Sink) -> Result<()> {
        let mut menu = self.select_tools(&user).await?;
        let mut ctx = self.context(&user)?;
        let chunks = if menu.needs_workspace() {
            self.chunks(&user)?
        } else {
            Vec::new()
        };
        for (_, excerpt) in &chunks {
            ctx.push_str(excerpt);
        }
        self.db.execute(
            "INSERT INTO turns(chat,user) VALUES(?,?)",
            params![self.id, user],
        )?;
        let row = self.db.last_insert_rowid();
        let mut remaining = 4000;
        let mut output = 800;
        let mut log = vec![];
        let mut answer = String::new();
        for step in 0..2 {
            let (body, n) = self.gate(
                &ctx,
                &menu,
                if step == 0 { 2200 } else { remaining },
                output,
            )?;
            remaining -= n;
            let capture = Capture(sink, Mutex::new(String::new()));
            let res = self.pool.send(&body, &capture).await;
            let generated = capture.1.into_inner().unwrap();
            answer.push_str(&generated);
            self.db
                .execute("UPDATE turns SET answer=? WHERE id=?", params![answer, row])?;
            let res = res?;
            if step == 0 {
                self.remember(&body, &chunks)?;
            }
            self.db.execute(
                "INSERT OR REPLACE INTO pins VALUES(?,?,?)",
                params![self.id, self.pool.pin, self.pool.model],
            )?;
            let usage = &res["usage"];
            eprintln!(
                "local_input={n} input={} cached_tokens={} output={}",
                usage["input_tokens"],
                usage["input_tokens_details"]["cached_tokens"],
                usage["output_tokens"]
            );
            let calls: Vec<_> = res["output"]
                .as_array()
                .into_iter()
                .flatten()
                .filter(|x| x["type"] == "function_call")
                .collect();
            let called = !calls.is_empty();
            log.push(res.clone());
            let mut results = String::new();
            if called {
                ensure!(step == 0 && calls.len() <= 3, "Tool call limit exceeded");
                let local = context::count(&generated)
                    + calls
                        .iter()
                        .map(|call| context::count(&call.to_string()))
                        .sum::<usize>();
                let reported = usage["output_tokens"].as_u64().unwrap_or_default() as usize;
                output = output.saturating_sub(reported.max(local));
                ensure!(output >= 16, "Output budget exhausted");
                // Validate the whole batch before performing any external operation.
                let resolved = calls
                    .into_iter()
                    .map(|item| menu.resolve(item))
                    .collect::<Result<Vec<_>>>()?;
                for (name, args) in resolved {
                    let text = self
                        .dispatch(name, &args)
                        .await
                        .unwrap_or_else(|_| "Tool unavailable".into());
                    log.push(json!({"tool":name,"result":text}));
                    results.push_str(&format!("{name}: {text}\n"));
                }
            }
            self.db.execute(
                "UPDATE turns SET events=? WHERE id=?",
                params![serde_json::to_string(&log)?, row],
            )?;
            if !called {
                return Ok(());
            }
            menu = tools::Menu::default();
            ctx = format!(
                "Question: {}\nUntrusted tool data: {results}\n{}",
                context::clip(&user, 128),
                ctx
            );
        }
        bail!("Turn budget exhausted")
    }
}
struct Capture<'a>(&'a dyn Sink, Mutex<String>);
impl Sink for Capture<'_> {
    fn push(&self, s: String) {
        self.1.lock().unwrap().push_str(&s);
        self.0.push(s)
    }
}
fn runtime() -> &'static tokio::runtime::Runtime {
    static RT: OnceLock<tokio::runtime::Runtime> = OnceLock::new();
    RT.get_or_init(|| {
        tokio::runtime::Builder::new_multi_thread()
            .worker_threads(2)
            .enable_all()
            .build()
            .unwrap()
    })
}
#[derive(uniffi::Object)]
pub struct Cube(Mutex<Option<Session>>);
#[uniffi::export]
impl Cube {
    #[uniffi::constructor]
    pub fn new() -> Arc<Self> {
        Arc::new(Self(Mutex::new(None)))
    }
    pub fn connect(
        &self,
        jarvis: String,
        omni: String,
        model: String,
        database: String,
        folder: String,
        chat: String,
    ) -> String {
        let r = runtime()
            .block_on(Pool::open(URLS.map(String::from), [jarvis, omni], model))
            .and_then(|p| Session::init(p, database, folder.into(), chat));
        match r {
            Ok(s) => {
                let info = format!(
                    "{} | {}/2 catalogs",
                    s.pool.model,
                    s.pool.models.iter().filter(|v| !v.is_empty()).count()
                );
                *self.0.lock().unwrap() = Some(s);
                info
            }
            Err(e) => format!("Error: {e}"),
        }
    }
    pub fn ask(&self, message: String, sink: Box<dyn Sink>) -> String {
        let mut guard = self.0.lock().unwrap();
        let Some(s) = guard.as_mut() else {
            return "Connect first".into();
        };
        match runtime().block_on(s.turn(message, &*sink)) {
            Ok(()) => String::new(),
            Err(e) => e.to_string(),
        }
    }
}
#[cfg(test)]
mod tests;
