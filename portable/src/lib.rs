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
mod images;
mod mcp;
mod tools;
uniffi::setup_scaffolding!();
static NEXT: AtomicUsize = AtomicUsize::new(0);
const URLS: [&str; 2] = ["https://jarvisai.to/v1", "https://sub.omniai.cc/v1"];
// A provider may list only IDs. Only an explicit capability list restricts a
// manual override; an untouched slider never sends a reasoning parameter.
const EFFORTS: [&str; 7] = [
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
    "ultra",
    "persistent",
];
struct ModelEntry {
    id: String,
    efforts: Option<Vec<String>>,
}
impl From<&str> for ModelEntry {
    fn from(id: &str) -> Self {
        Self {
            id: id.into(),
            efforts: None,
        }
    }
}
impl ModelEntry {
    fn parse(value: &V) -> Option<Self> {
        let id = value["id"].as_str().filter(|s| !s.trim().is_empty())?;
        let levels = [
            "supported_reasoning_levels",
            "supported_reasoning_efforts",
            "supportedReasoningEfforts",
            "reasoning_efforts",
        ]
        .iter()
        .find_map(|key| value[*key].as_array());
        let efforts = if value["supports_reasoning"] == false {
            Some(vec![])
        } else {
            levels.map(|items| {
                items
                    .iter()
                    .filter_map(|item| {
                        item.as_str()
                            .or_else(|| item["effort"].as_str())
                            .or_else(|| item["reasoning_effort"].as_str())
                            .or_else(|| item["reasoningEffort"].as_str())
                            .filter(|level| EFFORTS.contains(level))
                            .map(String::from)
                    })
                    .collect()
            })
        };
        Some(Self {
            id: id.to_owned(),
            efforts,
        })
    }
    fn accepts(&self, effort: &str) -> bool {
        self.efforts
            .as_ref()
            .is_none_or(|levels| levels.iter().any(|s| s == effort))
    }
}
struct Pool {
    http: Client,
    urls: [String; 2],
    keys: [String; 2],
    models: [Vec<ModelEntry>; 2],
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
    fn supports(&self, i: usize, model: &str) -> bool {
        self.keys.get(i).is_some_and(|key| !key.is_empty())
            && self.models[i].iter().any(|m| m.id == model)
    }
    fn supports_effort(&self, i: usize, effort: &str) -> bool {
        !self.keys[i].is_empty()
            && EFFORTS.contains(&effort)
            && self.models[i]
                .iter()
                .any(|m| m.id == self.model && m.accepts(effort))
    }
    fn effort_levels(&self) -> Vec<String> {
        EFFORTS
            .into_iter()
            .filter(|level| (0..2).any(|i| self.supports_effort(i, level)))
            .map(String::from)
            .collect()
    }
    fn catalog_models(&self) -> Vec<String> {
        let mut seen = std::collections::HashSet::new();
        self.models
            .iter()
            .enumerate()
            .filter(|(i, _)| !self.keys[*i].is_empty())
            .flat_map(|(_, ids)| ids.iter().map(|entry| &entry.id))
            .filter(|id| !id.trim().is_empty() && seen.insert(id.as_str()))
            .cloned()
            .collect()
    }
    fn choose(&mut self, id: &str) -> Result<()> {
        let pin = if self.supports(self.pin, id) {
            self.pin
        } else {
            self.pin ^ 1
        };
        ensure!(self.supports(pin, id), "Model absent from catalogs");
        self.model = id.to_owned();
        self.pin = pin;
        Ok(())
    }
    fn connection_info(&self) -> String {
        let configured = self.keys.iter().filter(|key| !key.is_empty()).count();
        let ready = self.models.iter().filter(|list| !list.is_empty()).count();
        let label = if configured == 1 {
            "catalog"
        } else {
            "catalogs"
        };
        format!("{} | {ready}/{configured} {label}", self.model)
    }
    async fn catalog(&self, i: usize) -> Result<Vec<ModelEntry>> {
        // A blank field disables this provider, including model discovery.
        if self.keys[i].is_empty() {
            return Ok(Vec::new());
        }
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
            .filter_map(ModelEntry::parse)
            .collect())
    }
    async fn open(urls: [String; 2], keys: [String; 2], requested: String) -> Result<Self> {
        let keys = keys.map(|key| key.trim().to_owned());
        ensure!(
            keys.iter().any(|key| !key.is_empty()),
            "Enter a JarvisAI or OmniAI API key."
        );
        ensure!(
            keys[0] != keys[1],
            "Use a different API key for each provider."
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
            model: requested.trim().to_owned(),
            pin: NEXT.fetch_add(1, Ordering::Relaxed) % 2,
        };
        let (a, b) = tokio::join!(p.catalog(0), p.catalog(1));
        p.models = [a.unwrap_or_default(), b.unwrap_or_default()];
        let first = p
            .models
            .iter()
            .flatten()
            .next()
            .ok_or_else(|| anyhow::anyhow!("No catalog available"))?;
        let selection = if p.model.is_empty() {
            first.id.clone()
        } else {
            p.model.clone()
        };
        p.choose(&selection)?;
        Ok(p)
    }
    async fn request(&self, i: usize, body: &V) -> Result<Option<reqwest::Response>> {
        ensure!(
            body["model"].as_str() == Some(self.model.as_str()),
            "Request model does not match conversation"
        );
        if !self.supports(i, &self.model)
            || body["reasoning"]["effort"]
                .as_str()
                .is_some_and(|level| !self.supports_effort(i, level))
        {
            return Ok(None);
        }
        let req = self
            .auth(i, self.http.post(format!("{}/responses", self.urls[i])))
            .json(body);
        match req.send().await {
            Ok(r) if r.status() == 429 || r.status().is_server_error() => Ok(None),
            Ok(r) if r.status().is_success() => Ok(Some(r)),
            Ok(r)
                if matches!(r.status().as_u16(), 400 | 422) && body.get("reasoning").is_some() =>
            {
                bail!(
                    "Request rejected ({}). Try resetting model effort to Auto.",
                    r.status()
                )
            }
            Ok(r) => bail!("Request rejected: {}", r.status()),
            Err(e) if e.is_timeout() || e.is_connect() => Ok(None),
            Err(_) => bail!("Transport failed"),
        }
    }
    async fn send(&mut self, body: &V, emit: &dyn Sink) -> Result<V> {
        for i in [self.pin, self.pin ^ 1] {
            let Some(response) = self.request(i, body).await? else {
                continue;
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
    preferred: String,
}
impl Session {
    fn init(mut pool: Pool, path: String, root: PathBuf, id: String) -> Result<Self> {
        let mcp = mcp::Registry::load(&path)?;
        let db = Connection::open(path)?;
        db.execute_batch("PRAGMA journal_mode=WAL; PRAGMA mmap_size=16777216; CREATE TABLE IF NOT EXISTS summaries(chat TEXT PRIMARY KEY,cursor INTEGER,notes TEXT);CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY,chat TEXT,user TEXT,answer TEXT DEFAULT '',events TEXT DEFAULT '[]'); CREATE INDEX IF NOT EXISTS recent ON turns(chat,id);CREATE TABLE IF NOT EXISTS sent(chat TEXT,hash TEXT,PRIMARY KEY(chat,hash));CREATE TABLE IF NOT EXISTS pins(chat TEXT PRIMARY KEY,endpoint INTEGER,model TEXT);")?;
        let preferred = pool.model.clone();
        Self::restore_model(&db, &mut pool, &id, &preferred)?;
        let prefix = context::prefix(&root);
        Ok(Self {
            pool,
            db,
            root,
            id,
            prefix,
            mcp,
            preferred,
        })
    }
    // Rotate conversation state without re-reading credentials or reloading provider catalogs.
    fn restore_model(db: &Connection, pool: &mut Pool, id: &str, preferred: &str) -> Result<()> {
        use rusqlite::OptionalExtension;
        let saved = db
            .query_row("SELECT endpoint,model FROM pins WHERE chat=?", [id], |r| {
                Ok((r.get::<_, i64>(0)? as usize, r.get::<_, String>(1)?))
            })
            .optional()?;
        if saved.is_none() && pool.model == preferred {
            return Ok(());
        }
        let (pin, model) = saved.unwrap_or_else(|| (pool.pin, preferred.to_owned()));
        let valid = |i| pool.supports(i, &model);
        let endpoint = if valid(pin) {
            pin
        } else {
            (0..2)
                .find(|&i| valid(i))
                .ok_or_else(|| anyhow::anyhow!("Saved model unavailable"))?
        };
        pool.model = model;
        pool.pin = endpoint;
        Ok(())
    }
    fn switch_chat(&mut self, id: String, root: PathBuf) -> Result<()> {
        ensure!(!id.is_empty() && id.len() <= 128, "Invalid conversation");
        let fresh_mcp = if self.id != id {
            Some(mcp::Registry::load(
                self.db
                    .path()
                    .filter(|p| !p.is_empty())
                    .unwrap_or(":memory:"),
            )?)
        } else {
            None
        };
        Self::restore_model(&self.db, &mut self.pool, &id, &self.preferred)?;
        if let Some(registry) = fresh_mcp {
            self.mcp = registry;
        }
        self.prefix = context::prefix(&root);
        self.root = root;
        self.id = id;
        Ok(())
    }
    fn recent(db: &Connection, coding: bool) -> Result<Vec<ThreadEntry>> {
        let mut stmt = db.prepare(
            "SELECT chat, substr(user,1,72) FROM turns WHERE id IN (
                SELECT max(id) FROM turns WHERE (chat GLOB 'codex-*')=? GROUP BY chat
             ) ORDER BY id DESC LIMIT 60",
        )?;
        let entries = stmt.query_map([coding], |r| {
            Ok(ThreadEntry {
                chat: r.get(0)?,
                title: r.get(1)?,
            })
        })?;
        Ok(entries.collect::<rusqlite::Result<_>>()?)
    }
    fn transcript(db: &Connection, id: &str) -> Result<Vec<ChatTurn>> {
        let mut stmt =
            db.prepare("SELECT user,answer FROM turns WHERE chat=? ORDER BY id DESC LIMIT 100")?;
        let rows = stmt.query_map([id], |r| {
            Ok(ChatTurn {
                user: r.get(0)?,
                answer: r.get(1)?,
            })
        })?;
        let mut items: Vec<_> = rows.collect::<rusqlite::Result<_>>()?;
        items.reverse();
        Ok(items)
    }
    async fn turn(&mut self, user: String, sink: &dyn Sink, effort: Option<&str>) -> Result<()> {
        if let Some(level) = effort {
            ensure!(
                (0..2).any(|i| self.pool.supports_effort(i, level)),
                "Effort unavailable for this model. Reset model effort to Auto."
            );
        }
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
                effort,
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
#[derive(uniffi::Record)]
pub struct ThreadEntry {
    pub chat: String,
    pub title: String,
}
#[derive(uniffi::Record)]
pub struct ChatTurn {
    pub user: String,
    pub answer: String,
}
#[derive(Debug, thiserror::Error, uniffi::Error)]
pub enum ChatError {
    #[error("No catalog available. Check the provider key and connection.")]
    NoCatalog,
    #[error("Connect first")]
    Disconnected,
    #[error("Image generation unavailable for this provider or model")]
    ImageUnavailable,
    #[error("Cannot load this conversation. Check that its model is available.")]
    Unavailable,
}
#[derive(uniffi::Object)]
pub struct Cube(Mutex<Option<Session>>);

// Connection setup owns the discovered pool until the user picks an ID. It is consumed
// exactly once, so the clients never resubmit credentials or depend on a cached list.
#[derive(uniffi::Object)]
pub struct Catalog(Mutex<Option<Pool>>);
#[uniffi::export]
impl Catalog {
    pub fn models(&self) -> Vec<String> {
        self.0
            .lock()
            .unwrap()
            .as_ref()
            .map(Pool::catalog_models)
            .unwrap_or_default()
    }
}
#[uniffi::export]
pub fn discover_models(jarvis: String, omni: String) -> Result<Arc<Catalog>, ChatError> {
    let pool = runtime()
        .block_on(Pool::open(
            URLS.map(String::from),
            [jarvis, omni],
            String::new(),
        ))
        .map_err(|_| ChatError::NoCatalog)?;
    Ok(Arc::new(Catalog(Mutex::new(Some(pool)))))
}
impl Cube {
    // Browsing local conversations on a cold start must not require a provider or load MCP.
    fn history<T>(
        &self,
        path: String,
        read: impl FnOnce(&Connection) -> Result<Vec<T>>,
    ) -> Result<Vec<T>, ChatError> {
        let guard = self.0.lock().unwrap();
        if let Some(session) = guard.as_ref() {
            return read(&session.db).map_err(|_| ChatError::Unavailable);
        }
        if !std::path::Path::new(&path).is_file() {
            return Ok(Vec::new());
        }
        let db = Connection::open_with_flags(path, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY)
            .map_err(|_| ChatError::Unavailable)?;
        read(&db).map_err(|_| ChatError::Unavailable)
    }
}
#[uniffi::export]
impl Cube {
    #[uniffi::constructor]
    pub fn new() -> Arc<Self> {
        Arc::new(Self(Mutex::new(None)))
    }
    pub fn connect(
        &self,
        catalog: Arc<Catalog>,
        model: String,
        database: String,
        folder: String,
        chat: String,
    ) -> String {
        let r = (|| -> Result<Session> {
            let mut pool = catalog
                .0
                .lock()
                .unwrap()
                .take()
                .ok_or_else(|| anyhow::anyhow!("Load models again"))?;
            pool.choose(&model)?;
            Session::init(pool, database, folder.into(), chat)
        })();
        match r {
            Ok(s) => {
                let info = s.pool.connection_info();
                *self.0.lock().unwrap() = Some(s);
                info
            }
            Err(e) => format!("Error: {e}"),
        }
    }
    pub fn switch_chat(&self, chat: String, folder: String) -> Result<String, ChatError> {
        let mut guard = self.0.lock().unwrap();
        let s = guard.as_mut().ok_or(ChatError::Disconnected)?;
        s.switch_chat(chat, folder.into())
            .map_err(|_| ChatError::Unavailable)?;
        Ok(s.pool.model.clone())
    }
    pub fn recent_chats(
        &self,
        database: String,
        coding: bool,
    ) -> Result<Vec<ThreadEntry>, ChatError> {
        self.history(database, |db| Session::recent(db, coding))
    }
    pub fn transcript(&self, database: String, chat: String) -> Result<Vec<ChatTurn>, ChatError> {
        self.history(database, |db| Session::transcript(db, &chat))
    }
    pub fn check_mcp(&self, config: String) -> bool {
        mcp::Registry::parse(config.as_bytes()).is_ok()
    }
    pub fn create_image(&self, prompt: String) -> Result<Vec<u8>, ChatError> {
        let mut guard = self.0.lock().unwrap();
        let s = guard.as_mut().ok_or(ChatError::Disconnected)?;
        runtime()
            .block_on(s.generate_image(&prompt))
            .map_err(|_| ChatError::ImageUnavailable)
    }
    pub fn disconnect(&self) {
        self.0.lock().unwrap().take();
    }
    pub fn effort_levels(&self) -> Vec<String> {
        self.0
            .lock()
            .unwrap()
            .as_ref()
            .map(|s| s.pool.effort_levels())
            .unwrap_or_default()
    }
    pub fn ask(&self, message: String, sink: Box<dyn Sink>) -> String {
        self.ask_with_effort(message, None, sink)
    }
    pub fn ask_with_effort(
        &self,
        message: String,
        effort: Option<String>,
        sink: Box<dyn Sink>,
    ) -> String {
        let mut guard = self.0.lock().unwrap();
        let Some(s) = guard.as_mut() else {
            return "Connect first".into();
        };
        match runtime().block_on(s.turn(message, &*sink, effort.as_deref())) {
            Ok(()) => String::new(),
            Err(e) => e.to_string(),
        }
    }
}
#[cfg(test)]
mod tests;
