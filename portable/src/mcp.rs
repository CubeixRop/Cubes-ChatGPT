//! Session-local, allowlisted Streamable HTTP MCP connections. Only routing hints
//! are read at startup. Neither endpoint URLs nor session headers enter the prompt.
use super::*;
use reqwest::{Url, header::HeaderValue};
use serde::Deserialize;
use std::{collections::BTreeMap, io::Read, path::Path, time::Instant};

const PROTOCOL: &str = "2025-06-18";
const MAX_REPLY: usize = 512 * 1024;
const CACHE_TTL: Duration = Duration::from_secs(300);

#[derive(Default, Deserialize)]
pub struct Registry {
    #[serde(rename = "mcpServers")]
    servers: BTreeMap<String, Server>,
}
#[derive(Deserialize)]
struct Server {
    url: String,
    tools: BTreeMap<String, Vec<String>>,
    #[serde(skip)]
    session: Option<SessionState>,
    #[serde(skip)]
    next_id: u64,
}
struct SessionState {
    id: Option<HeaderValue>,
    version: String,
    since: Instant,
    selected: BTreeMap<String, V>,
}

fn identifier(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 128
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_.-".contains(&b))
}
impl Registry {
    pub fn load(database: &str) -> Result<Self> {
        if database == ":memory:" {
            return Ok(Self::default());
        }
        let path = Path::new(database).with_file_name("mcp.json");
        let file = match std::fs::File::open(path) {
            Ok(file) => file,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Self::default()),
            Err(e) => return Err(e.into()),
        };
        let mut bytes = Vec::new();
        file.take(65537).read_to_end(&mut bytes)?;
        Self::parse(&bytes)
    }
    pub fn parse(bytes: &[u8]) -> Result<Self> {
        ensure!(bytes.len() <= 65536, "mcp.json exceeds 64 KiB");
        let mut registry: Self =
            serde_json::from_slice(bytes.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(bytes))
                .map_err(|_| anyhow::anyhow!("Invalid mcp.json"))?;
        for (alias, server) in &mut registry.servers {
            ensure!(
                identifier(alias) && !server.tools.is_empty(),
                "Invalid MCP alias or missing tools"
            );
            let url = Url::parse(&server.url)?;
            let local = matches!(url.host_str(), Some("localhost" | "127.0.0.1" | "[::1]"));
            ensure!(
                (url.scheme() == "https" || local && url.scheme() == "http")
                    && url.username().is_empty()
                    && url.password().is_none()
                    && url.fragment().is_none(),
                "Use an HTTPS or loopback MCP URL without user info"
            );
            for (tool, phrases) in &mut server.tools {
                for phrase in phrases.iter_mut() {
                    *phrase = tools::normalize(phrase);
                }
                ensure!(
                    identifier(tool) && phrases.iter().all(|p| !p.trim().is_empty()),
                    "Invalid MCP name or empty trigger"
                );
            }
        }
        Ok(registry)
    }

    pub async fn select(
        &mut self,
        http: &Client,
        user: &str,
        query: &str,
        menu: &mut tools::Menu,
    ) -> Result<()> {
        // Resolve all matches locally first. Explicit mentions override ambiguous phrases.
        let mut named = BTreeMap::new();
        for mention in user
            .split_whitespace()
            .filter_map(|word| word.strip_prefix('@'))
        {
            let mention = mention.trim_end_matches([',', '.', ':', '!', '?']);
            let (alias, tool) = mention.split_once('/').unwrap_or((mention, ""));
            let Some(server) = self.servers.get(alias) else {
                continue;
            };
            let tool = if tool.is_empty() && server.tools.len() == 1 {
                server.tools.keys().next().unwrap()
            } else {
                tool
            };
            ensure!(
                server.tools.contains_key(tool),
                "Specify a configured tool with @{alias}/tool"
            );
            named
                .entry(alias.to_owned())
                .or_insert_with(Vec::new)
                .push(tool.to_owned());
        }
        let explicit = !named.is_empty();
        let mut requested = Vec::new();
        for (alias, server) in &mut self.servers {
            let mut wanted = if explicit {
                named.remove(alias).unwrap_or_default()
            } else {
                server
                    .tools
                    .iter()
                    .filter(|(_, phrases)| phrases.iter().any(|p| query.contains(p)))
                    .map(|(tool, _)| tool.clone())
                    .collect()
            };
            if !wanted.is_empty() {
                wanted.sort();
                wanted.dedup();
                requested.push((alias, server, wanted));
            }
        }
        ensure!(
            requested
                .iter()
                .map(|(_, _, names)| names.len())
                .sum::<usize>()
                <= 3,
            "Ask for up to three tools at once"
        );
        for (alias, server, wanted) in requested {
            let attempt =
                tokio::time::timeout(Duration::from_secs(12), server.prepare(http, &wanted)).await;
            match attempt {
                Ok(Ok(())) => (),
                Ok(Err(_)) => bail!("MCP {alias} discovery failed; check its URL and tool names"),
                Err(_) => {
                    server.session = None;
                    bail!("MCP {alias} discovery timed out");
                }
            }
            for tool in wanted {
                let spec = &server.session.as_ref().unwrap().selected[&tool];
                menu.add(
                    &format!("mcp/{alias}/{tool}"),
                    spec["description"].as_str().unwrap_or_default(),
                    spec["parameters"].clone(),
                )?;
            }
        }
        Ok(())
    }
    pub async fn call(&mut self, http: &Client, remote: &str, args: &V) -> Result<String> {
        let (alias, name) = remote
            .split_once('/')
            .ok_or_else(|| anyhow::anyhow!("Invalid MCP tool"))?;
        let server = self
            .servers
            .get_mut(alias)
            .ok_or_else(|| anyhow::anyhow!("Unknown MCP server"))?;
        ensure!(
            server
                .session
                .as_ref()
                .is_some_and(|s| s.selected.contains_key(name)),
            "MCP tool not loaded"
        );
        // Never replay a potentially side-effecting call after a transport error.
        let result = server
            .rpc(http, "tools/call", json!({"name":name,"arguments":args}))
            .await?;
        let text = result["content"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|v| v["type"] == "text")
            .filter_map(|v| v["text"].as_str())
            .collect::<Vec<_>>()
            .join("\n");
        let text = if text.is_empty() && !result["structuredContent"].is_null() {
            result["structuredContent"].to_string()
        } else {
            text
        };
        Ok(if result["isError"] == true {
            format!("Tool error: {text}")
        } else {
            text
        })
    }
}
impl Server {
    async fn prepare(&mut self, http: &Client, wanted: &[String]) -> Result<()> {
        if self
            .session
            .as_ref()
            .is_none_or(|s| s.since.elapsed() >= CACHE_TTL)
        {
            self.session = None;
            let init = json!({
                "protocolVersion":PROTOCOL,
                "capabilities":{},
                "clientInfo":{"name":"Cube GPT","version":env!("CARGO_PKG_VERSION")}
            });
            self.rpc(http, "initialize", init).await?;
            if let Err(e) = self.rpc(http, "notifications/initialized", json!({})).await {
                self.session = None;
                return Err(e);
            }
        }
        let mut params = json!({});
        for _ in 0..4 {
            if wanted
                .iter()
                .all(|name| self.session.as_ref().unwrap().selected.contains_key(name))
            {
                return Ok(());
            }
            let page = self.rpc(http, "tools/list", params).await?;
            let session = self.session.as_mut().unwrap();
            for item in page["tools"].as_array().into_iter().flatten() {
                let Some(name) = item["name"].as_str() else {
                    continue;
                };
                if !wanted.iter().any(|s| s == name) {
                    continue;
                }
                let schema = &item["inputSchema"];
                ensure!(schema["type"] == "object" && schema.to_string().len() <= 8192);
                let desc = context::clip(item["description"].as_str().unwrap_or_default(), 40);
                session
                    .selected
                    .insert(name.into(), json!({"description":desc,"parameters":schema}));
            }
            let Some(cursor) = page["nextCursor"].as_str().filter(|c| !c.is_empty()) else {
                break;
            };
            params = json!({"cursor":cursor});
        }
        ensure!(
            wanted
                .iter()
                .all(|name| self.session.as_ref().unwrap().selected.contains_key(name)),
            "MCP tool missing"
        );
        Ok(())
    }
    async fn rpc(&mut self, http: &Client, method: &str, params: V) -> Result<V> {
        let notify = method.starts_with("notifications/");
        let mut body = json!({"jsonrpc":"2.0","method":method,"params":params});
        if !notify {
            self.next_id += 1;
            body["id"] = json!(self.next_id);
        }
        let mut req = http
            .post(&self.url)
            .header("Accept", "application/json, text/event-stream")
            .timeout(Duration::from_secs(20))
            .json(&body);
        if let Some(session) = &self.session {
            req = req.header("MCP-Protocol-Version", &session.version);
            if let Some(id) = &session.id {
                req = req.header("Mcp-Session-Id", id);
            }
        }
        let response = req.send().await?;
        if response.status() == 404 {
            self.session = None;
        }
        ensure!(response.status().is_success(), "MCP HTTP request failed");
        if notify {
            return Ok(V::Null);
        }
        let session_id = response.headers().get("mcp-session-id").cloned();
        let reply = read_reply(response, self.next_id).await?;
        ensure!(
            reply["jsonrpc"] == "2.0" && reply["id"] == self.next_id && reply["result"].is_object(),
            "Invalid MCP response"
        );
        if method == "initialize" {
            let version = reply["result"]["protocolVersion"]
                .as_str()
                .unwrap_or_default();
            ensure!(
                matches!(version, PROTOCOL | "2025-03-26" | "2025-11-25")
                    && reply["result"]["capabilities"]["tools"].is_object()
            );
            self.session = Some(SessionState {
                id: session_id,
                version: version.into(),
                since: Instant::now(),
                selected: Default::default(),
            });
        }
        Ok(reply["result"].clone())
    }
}

async fn read_reply(mut response: reqwest::Response, id: u64) -> Result<V> {
    if response
        .headers()
        .get("content-type")
        .and_then(|h| h.to_str().ok())
        .is_some_and(|s| s.starts_with("text/event-stream"))
    {
        let mut size = 0;
        let stream = response.bytes_stream().map(move |chunk| -> Result<_> {
            let bytes = chunk?;
            size += bytes.len();
            ensure!(size <= MAX_REPLY);
            Ok(bytes)
        });
        let mut events = stream.eventsource();
        while let Some(event) = events.next().await {
            let v: V = serde_json::from_str(&event?.data)?;
            if v["id"] == id {
                return Ok(v);
            }
        }
        bail!("Missing MCP event");
    }
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await? {
        ensure!(bytes.len() + chunk.len() <= MAX_REPLY);
        bytes.extend(chunk);
    }
    Ok(serde_json::from_slice(&bytes)?)
}
