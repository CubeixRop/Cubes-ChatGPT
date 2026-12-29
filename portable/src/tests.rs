use super::*;
use std::{
    io::{Read, Write},
    net::TcpListener,
    thread,
};
struct Output(Mutex<String>);
impl Sink for Output {
    fn push(&self, s: String) {
        self.0.lock().unwrap().push_str(&s)
    }
}
fn endpoint(first: bool) -> (String, thread::JoinHandle<()>) {
    let server = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}", server.local_addr().unwrap());
    let handle = thread::spawn(move || {
        for index in 0..if first { 2 } else { 3 } {
            let (mut stream, _) = server.accept().unwrap();
            stream
                .set_read_timeout(Some(Duration::from_secs(5)))
                .unwrap();
            let mut buf = vec![0; 32000];
            let n = stream.read(&mut buf).unwrap();
            let request = String::from_utf8_lossy(&buf[..n]).to_lowercase();
            assert!(request.contains(if first {
                "authorization: bearer left"
            } else {
                "authorization: bearer right"
            }));
            assert_eq!(request.contains("x-openai-actor-authorization"), first);
            let (status, body) = if index == 0 {
                assert!(request.starts_with("get /models"));
                (
                    "200 OK",
                    r#"{"data":[{"id":"fixture"},{"id":"fixture"}]}"#.to_string(),
                )
            } else if first {
                ("429 Too Many Requests", String::new())
            } else {
                ("200 OK",concat!("data: {\"type\":\"response.output_text.delta\",\"delta\":\"answer\"}\n\n","data: {\"type\":\"response.completed\",\"response\":{\"usage\":{\"output_tokens\":1,\"input_tokens_details\":{\"cached_tokens\":1024}}}}\n\n").into())
            };
            write!(
                stream,
                "HTTP/1.1 {status}\r\nConnection: close\r\nContent-Length: {}\r\n\r\n{body}",
                body.len()
            )
            .unwrap();
        }
    });
    (url, handle)
}
#[tokio::test]
async fn pooled_turns() -> Result<()> {
    let (l, a) = endpoint(true);
    let (r, b) = endpoint(false);
    let mut p = Pool::open([l, r], ["left".into(), "right".into()], String::new()).await?;
    assert_eq!(p.model, "fixture");
    p.pin = 0;
    let mut s = Session::init(p, ":memory:".into(), "no-workspace".into(), "one".into())?;
    let sink = Output(Mutex::new(String::new()));
    let (body, n) = s.gate(
        &"你好 🦀".repeat(4000),
        &Default::default(),
        2200,
        800,
        None,
    )?;
    assert!(n <= 2200);
    assert_eq!(body["store"], false);
    let static_tokens = context::count(&s.prefix);
    eprintln!("static tokens {static_tokens}");
    assert!(static_tokens >= 1024);
    let (next, m) = s.gate("result", &Default::default(), 4000 - n, 600, None)?;
    assert!(n + m <= 4000);
    assert_eq!(body["instructions"], next["instructions"]);
    assert_eq!(body["tools"], next["tools"]);
    for _ in 0..2 {
        s.turn("question".into(), &sink, None).await?;
        assert_eq!(s.pool.pin, 1)
    }
    assert_eq!(*sink.0.lock().unwrap(), "answeranswer");
    a.join().unwrap();
    b.join().unwrap();
    assert_eq!(
        s.db.query_row(
            "SELECT count(*) FROM turns WHERE answer='answer'",
            [],
            |r| r.get::<_, i64>(0)
        )?,
        2
    );
    let start = std::time::Instant::now();
    for _ in 0..20 {
        s.gate("short", &Default::default(), 2200, 800, None)?;
    }
    eprintln!("warm short gate mean: {:?}", start.elapsed() / 20);
    Ok(())
}
#[tokio::test]
#[ignore = "requires a fresh CUBE_JARVIS or CUBE_OMNI key; makes two billable requests"]
async fn live_cache() -> Result<()> {
    let keys = ["CUBE_JARVIS", "CUBE_OMNI"].map(|name| std::env::var(name).unwrap_or_default());
    let p = Pool::open(
        URLS.map(String::from),
        keys,
        std::env::var("CUBE_MODEL").unwrap_or_default(),
    )
    .await?;
    ensure!(
        p.supports(p.pin, &p.model),
        "Select an available catalog model"
    );
    let mut s = Session::init(p, ":memory:".into(), "no-workspace".into(), "probe".into())?;
    let sink = Output(Mutex::new(String::new()));
    let mut route = None;
    for i in 0..2 {
        let (body, n) = s.gate(
            &format!("Reply only with the number {i}. Do not use tools."),
            &Default::default(),
            2200,
            128,
            None,
        )?;
        let response = s.pool.send(&body, &sink).await?;
        let usage = &response["usage"];
        let cached = usage["input_tokens_details"]["cached_tokens"].as_u64();
        eprintln!(
            "probe={i} endpoint={} local={n} input={} cached_tokens={cached:?}",
            s.pool.pin, usage["input_tokens"]
        );
        if let Some(previous) = route {
            ensure!(previous == s.pool.pin, "route changed during probe");
            ensure!(cached.unwrap_or_default() > 0, "no confirmed cache hit");
        }
        route = Some(s.pool.pin);
    }
    Ok(())
}

#[test]
#[ignore = "run with one CPU via the performance script"]
fn constrained_history() -> Result<()> {
    let p = Pool {
        http: Client::new(),
        urls: URLS.map(String::from),
        keys: Default::default(),
        models: Default::default(),
        model: String::new(),
        pin: 0,
    };
    let s = Session::init(p, ":memory:".into(), "src".into(), "bench".into())?;
    for i in 0..1000 {
        s.db.execute(
            "INSERT INTO turns(chat,user,answer) VALUES('bench',?,?)",
            params![format!("question {i}"), "answer ".repeat(64)],
        )?;
    }
    let start = std::time::Instant::now();
    let query = "Where is tool routing defined?";
    let make_context = || -> Result<String> {
        let mut ctx = s.context(query)?;
        for (_, excerpt) in s.chunks(query)? {
            ctx.push_str(&excerpt);
        }
        Ok(ctx)
    };
    let mut menu = tools::Menu::default();
    menu.add_builtins(query, &tools::normalize(query));
    let ctx = make_context()?;
    assert!(ctx.contains("User: question 994") && !ctx.contains("User: question 993"));
    s.gate(&ctx, &menu, 2200, 800, None)?;
    let cold = start.elapsed();
    let mut times = Vec::new();
    for _ in 0..25 {
        let t = std::time::Instant::now();
        let (_, tokens) = s.gate(&make_context()?, &menu, 2200, 800, None)?;
        ensure!(tokens <= 2200);
        times.push(t.elapsed());
    }
    times.sort();
    eprintln!(
        "1000 turns, context + gate: cold={cold:?} p50={:?} p95={:?}",
        times[12], times[23]
    );
    Ok(())
}
#[test]
fn remember_only_complete_excerpts() -> Result<()> {
    let p = Pool {
        http: Client::new(),
        urls: URLS.map(String::from),
        keys: Default::default(),
        models: Default::default(),
        model: String::new(),
        pin: 0,
    };
    let s = Session::init(p, ":memory:".into(), "src".into(), "dedup".into())?;
    let chunks = s.chunks("Session")?;
    let (hash, excerpt) = chunks.first().expect("Session source excerpt");
    let partial = format!(
        "user: [{}]\nWorkspace:{}]",
        "a".repeat(64),
        excerpt.split_once(']').unwrap().0
    );
    s.remember(&json!({"input":partial}), &chunks)?;
    let count = || {
        s.db.query_row("SELECT count(*) FROM sent", [], |r| r.get::<_, usize>(0))
    };
    assert_eq!(count()?, 0);
    s.remember(&json!({"input":excerpt}), &chunks)?;
    assert_eq!(count()?, 1);
    assert_eq!(
        s.db.query_row("SELECT hash FROM sent", [], |r| r.get::<_, String>(0))?,
        *hash
    );
    Ok(())
}
#[tokio::test]
async fn failed_stream_preserves_buffered_text() -> Result<()> {
    let server = TcpListener::bind("127.0.0.1:0")?;
    let url = format!("http://{}", server.local_addr()?);
    let fixture = thread::spawn(move || {
        let (mut stream, _) = server.accept().unwrap();
        let mut buf = [0; 4096];
        let _ = stream.read(&mut buf).unwrap();
        let body = [
            json!({"type":"response.output_text.delta","delta":"first"}),
            json!({"type":"response.output_text.delta","delta":" second"}),
            json!({"type":"response.failed"}),
        ]
        .map(|v| format!("data: {v}\n\n"))
        .join("");
        write!(
            stream,
            "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
            body.len()
        )
        .unwrap();
    });
    let mut p = Pool {
        http: Client::new(),
        urls: [url, String::new()],
        keys: ["local".into(), String::new()],
        models: [vec!["fixture".into()], vec![]],
        model: "fixture".into(),
        pin: 0,
    };
    let sink = Output(Mutex::new(String::new()));
    assert!(p.send(&json!({"model":"fixture"}), &sink).await.is_err());
    fixture.join().unwrap();
    assert_eq!(*sink.0.lock().unwrap(), "first second");
    Ok(())
}
fn local_session(url: String) -> Result<Session> {
    let p = Pool {
        http: Client::builder()
            .no_proxy()
            .timeout(Duration::from_secs(5))
            .build()?,
        urls: [url, String::new()],
        keys: ["local".into(), String::new()],
        models: [vec!["fixture".into()], vec![]],
        model: "fixture".into(),
        pin: 0,
    };
    Session::init(p, ":memory:".into(), "src".into(), "tools".into())
}
fn tool_call(name: &str, args: V) -> V {
    json!({"type":"function_call","name":"use_tool","arguments":json!({"name":name,"arguments":args}).to_string()})
}
#[tokio::test]
async fn lazy_builtin_menu_and_budget() -> Result<()> {
    let mut s = local_session(String::new())?;
    let chat = s.select_tools("Hi, how are you?").await?;
    assert!(
        s.select_tools("Write a poem in four lines")
            .await?
            .is_empty()
    );
    let code = s.select_tools("Where is tool routing defined?").await?;
    assert!(code.render().contains("code_search"));
    let web = s.select_tools("Read https://example.org/").await?;
    let read = s.select_tools("Read lines 1 to 10 of lib.rs").await?;
    assert!(chat.is_empty() && !web.needs_workspace() && read.needs_workspace());
    assert!(web.render().contains("browser_fetch") && !web.render().contains("code_search"));
    assert!(read.render().contains("read_lines") && !read.render().contains("browser_fetch"));
    let call = tool_call("read_lines", json!({"path":"lib.rs","start":1,"end":2}));
    assert!(chat.resolve(&call).is_err() && web.resolve(&call).is_err());
    assert!(
        read.resolve(&tool_call("read_lines", json!({"path":"lib.rs"})))
            .is_err()
    );
    let (name, args) = read.resolve(&call)?;
    assert!(s.dispatch(name, &args).await?.contains("use anyhow"));
    let (a, plain) = s.gate("hello", &chat, 2200, 800, None)?;
    let (b, with_tools) = s.gate("hello", &web, 2200, 800, None)?;
    let (c, n) = s.gate(&"long input ".repeat(3000), &read, 2200, 800, None)?;
    let (d, m) = s.gate(&"tool result ".repeat(3000), &chat, 4000 - n, 500, None)?;
    assert_eq!(a["tool_choice"], "none");
    assert_eq!(b["tool_choice"], "auto");
    assert_eq!(d["tool_choice"], "none");
    for body in [&b, &c, &d] {
        assert_eq!(body["tools"], a["tools"]);
        assert_eq!(body["instructions"], a["instructions"]);
    }
    assert!(plain < with_tools && n + m <= 4000 && n <= 2200);
    assert!(c["input"].as_str().unwrap().starts_with(&read.render()));
    eprintln!("plain={plain} fetch={with_tools} max_turn={}+{}", n, m);
    Ok(())
}

// Read all bytes, including bodies that arrive separately from the HTTP headers.
fn receive(server: &TcpListener) -> (std::net::TcpStream, String, V) {
    use std::io::{BufRead, BufReader};
    let (socket, _) = server.accept().unwrap();
    socket
        .set_read_timeout(Some(Duration::from_secs(5)))
        .unwrap();
    let mut input = BufReader::new(&socket);
    let mut headers = String::new();
    while !headers.ends_with("\r\n\r\n") {
        assert!(input.read_line(&mut headers).unwrap() > 0);
    }
    let headers = headers.to_ascii_lowercase();
    let n = headers
        .lines()
        .find_map(|s| s.strip_prefix("content-length: "))
        .unwrap()
        .parse()
        .unwrap();
    let mut bytes = vec![0; n];
    input.read_exact(&mut bytes).unwrap();
    (socket, headers, serde_json::from_slice(&bytes).unwrap())
}
fn reply(mut socket: std::net::TcpStream, kind: &str, extra: &str, body: &str) {
    let status = if body.is_empty() {
        "202 Accepted"
    } else {
        "200 OK"
    };
    write!(socket,"HTTP/1.1 {status}\r\nConnection: close\r\nContent-Type: {kind}\r\n{extra}Content-Length: {}\r\n\r\n{body}",body.len()).unwrap();
}
#[tokio::test]
async fn lazy_mcp_discovery_reuse_and_dispatch() -> Result<()> {
    let mcp = TcpListener::bind("127.0.0.1:0")?;
    let other = TcpListener::bind("127.0.0.1:0")?;
    let provider = TcpListener::bind("127.0.0.1:0")?;
    let mut s = local_session(format!("http://{}", provider.local_addr()?))?;
    let config = json!({"mcpServers":{
        "weather":{"url":format!("http://{}/mcp",mcp.local_addr()?),"tools":{"forecast":["local weather"],"alerts":[]}},
        "other":{"url":format!("http://{}/mcp",other.local_addr()?),"tools":{"unused":["other service"]}}
    }});
    s.mcp = mcp::Registry::parse(config.to_string().as_bytes())?;
    let sink = Output(Mutex::new(String::new()));
    let model = thread::spawn(move || {
        let mut requests = Vec::new();
        for i in 0..4 {
            let (socket, headers, body) = receive(&provider);
            assert!(headers.contains("authorization: bearer local"));
            assert!(!headers.contains("mcp-session-id"));
            if i == 1 || i == 2 {
                assert_eq!(body["reasoning"], json!({"effort":"high"}));
            } else {
                assert!(body.get("reasoning").is_none());
            }
            let input = body["input"].as_str().unwrap();
            assert!(
                !input.contains("127.0.0.1")
                    && !input.contains("alerts")
                    && !input.contains("unused")
            );
            let result = if i == 1 {
                assert!(input.starts_with("Tool menu: ") && input.contains("mcp/weather/forecast"));
                json!({"usage":{"output_tokens":90},"output":[tool_call("mcp/weather/forecast",json!({"city":"Oslo"}))]})
            } else {
                assert_eq!(body["tool_choice"], "none");
                assert!(!input.starts_with("Tool menu: "));
                if i == 2 {
                    assert!(input.contains("sunny"));
                    assert_eq!(body["max_output_tokens"], 710);
                }
                json!({"usage":{"output_tokens":2},"output":[]})
            };
            requests.push(body);
            let event = json!({"type":"response.completed","response":result});
            reply(
                socket,
                "text/event-stream",
                "",
                &format!("data: {event}\n\n"),
            );
        }
        assert_eq!(requests[0]["instructions"], requests[1]["instructions"]);
        assert_eq!(requests[0]["tools"], requests[1]["tools"]);
        assert!(
            context::count(&requests[1].to_string()) + context::count(&requests[2].to_string())
                <= 4000
        );
    });
    s.turn("Tell me a joke".into(), &sink, None).await?;
    assert!(s.select_tools("No tools: local weather").await?.is_empty());
    mcp.set_nonblocking(true)?;
    assert_eq!(
        mcp.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
    mcp.set_nonblocking(false)?;
    let service = thread::spawn(move || {
        for method in [
            "initialize",
            "notifications/initialized",
            "tools/list",
            "tools/list",
            "tools/call",
        ] {
            let (socket, headers, msg) = receive(&mcp);
            assert_eq!(msg["method"], method);
            assert!(!headers.contains("authorization"));
            if method != "initialize" {
                assert!(
                    headers.contains("mcp-session-id: fixture-id")
                        && headers.contains("mcp-protocol-version: 2025-06-18")
                );
            }
            let result = match method {
                "initialize" => json!({"protocolVersion":"2025-06-18","capabilities":{"tools":{}}}),
                "notifications/initialized" => {
                    assert!(msg.get("id").is_none());
                    reply(socket, "application/json", "", "");
                    continue;
                }
                "tools/list" if msg["params"]["cursor"].is_null() => {
                    json!({"tools":[{"name":"alerts","inputSchema":{"type":"object"}}],"nextCursor":"page2"})
                }
                "tools/list" => {
                    assert_eq!(msg["params"]["cursor"], "page2");
                    json!({"tools":[{"name":"forecast","description":"Weather","inputSchema":{"type":"object","required":["city"],"properties":{"city":{"type":"string"}}}}]})
                }
                _ => {
                    assert_eq!(
                        msg["params"],
                        json!({"name":"forecast","arguments":{"city":"Oslo"}})
                    );
                    json!({"content":[{"type":"text","text":"sunny"}]})
                }
            };
            let rpc = json!({"jsonrpc":"2.0","id":msg["id"],"result":result});
            if method == "tools/call" {
                reply(socket, "text/event-stream", "", &format!("data: {rpc}\n\n"));
            } else {
                reply(
                    socket,
                    "application/json",
                    "Mcp-Session-Id: fixture-id\r\n",
                    &rpc.to_string(),
                );
            }
        }
    });
    s.turn("Check local weather in Oslo".into(), &sink, Some("high"))
        .await?;
    service.join().unwrap();
    // The fixture has shut down: rediscovering this tool would now fail.
    let cached = s
        .select_tools("@weather/forecast Oslo instead of other service")
        .await?;
    assert!(cached.render().contains("mcp/weather/forecast"));
    assert!(
        cached
            .resolve(&tool_call("mcp/weather/alerts", json!({})))
            .is_err()
    );
    s.turn("Thanks".into(), &sink, None).await?;
    model.join().unwrap();
    other.set_nonblocking(true)?;
    assert_eq!(
        other.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
    eprintln!("MCP: plain=0, other=0, initialize=1, pages=2, calls=1, cached selection=1");
    Ok(())
}
#[tokio::test]
async fn mobile_modes_restore_history_and_isolate_source() -> Result<()> {
    let mut s = local_session(String::new())?;
    let initial = s.pool.model.clone();
    s.pool.keys[1] = "other-key".into();
    s.pool.models[1] = vec!["other-fixture".into()];
    s.db.execute("INSERT INTO turns(chat,user,answer) VALUES('default','general','hello'),('codex-a','inspect','one'),('codex-a','explain','two')",[])?;
    s.db.execute("INSERT INTO pins VALUES('codex-a',1,'other-fixture')", [])?;
    s.db.execute("INSERT INTO pins VALUES('unavailable',1,'missing')", [])?;
    s.switch_chat("codex-a".into(), "src".into())?;
    assert_eq!(s.pool.pin, 1);
    assert_eq!(Session::transcript(&s.db, &s.id)?[0].answer, "one");
    assert_eq!(Session::recent(&s.db, true)?.len(), 1);
    assert_eq!(Session::recent(&s.db, true)?[0].title, "explain");
    assert_eq!(Session::recent(&s.db, false)?[0].chat, "default");
    let menu = s.select_tools("Explain this").await?;
    assert!(menu.needs_workspace());
    let (code, n) = s.gate("Explain this", &menu, 2200, 800, None)?;
    assert!(
        n <= 2200
            && code["input"]
                .as_str()
                .unwrap()
                .contains("Coding workspace:")
    );
    assert!(s.select_tools("no tools: explain this").await?.is_empty());
    assert!(
        s.switch_chat("unavailable".into(), "elsewhere".into())
            .is_err()
    );
    assert_eq!(s.id, "codex-a");
    s.switch_chat("default".into(), "no-workspace".into())?;
    assert_eq!(s.pool.model, initial);
    assert_eq!(Session::transcript(&s.db, &s.id)?.len(), 1);
    assert_eq!(Session::transcript(&s.db, &s.id)?[0].user, "general");
    let menu = s.select_tools("Explain this").await?;
    assert!(menu.is_empty());
    let (chat, _) = s.gate("Explain this", &menu, 2200, 800, None)?;
    assert!(
        !chat.to_string().contains("Coding workspace:") && !chat.to_string().contains("lib.rs")
    );
    Ok(())
}

#[test]
fn mobile_history_before_connect() -> Result<()> {
    let path = std::env::temp_dir().join(format!("cube-history-{}.db", std::process::id()));
    let database = path.to_string_lossy().to_string();
    let cube = Cube::new();
    assert!(cube.recent_chats(database.clone(), false)?.is_empty());
    assert!(!path.exists());
    {
        let db = Connection::open(&path)?;
        db.execute_batch("CREATE TABLE turns(id INTEGER PRIMARY KEY,chat TEXT,user TEXT,answer TEXT);
            INSERT INTO turns(chat,user,answer) VALUES('default','old chat','restored'),('codex-b','source','a diff');")?;
    }
    assert_eq!(
        cube.recent_chats(database.clone(), true)?[0].chat,
        "codex-b"
    );
    assert_eq!(
        cube.transcript(database, "default".into())?[0].answer,
        "restored"
    );
    assert!(cube.switch_chat("default".into(), String::new()).is_err());
    std::fs::remove_file(path)?;
    Ok(())
}

#[tokio::test]
async fn images_use_selected_catalog_and_no_chat_text() -> Result<()> {
    let provider = TcpListener::bind("127.0.0.1:0")?;
    let mut s = local_session(format!("http://{}", provider.local_addr()?))?;
    s.switch_chat("default".into(), "no-workspace".into())?;
    s.db.execute(
        "INSERT INTO turns(chat,user) VALUES('default','unrelated text')",
        [],
    )?;
    let model = thread::spawn(move || {
        let (socket, headers, body) = receive(&provider);
        assert!(headers.contains("authorization: bearer local"));
        assert_eq!(body["model"], "fixture");
        assert_eq!(body["input"], "draw a mountain");
        assert_eq!(body["tools"][0]["type"], "image_generation");
        assert!(!body.to_string().contains("unrelated text"));
        assert!(context::count(&body.to_string()) <= 4000 && body["max_output_tokens"] == 800);
        reply(
            socket,
            "application/json",
            "",
            r#"{"output":[{"type":"image_generation_call","result":"YWJj"}]}"#,
        );
    });
    assert!(s.generate_image(&"a ".repeat(4500)).await.is_err());
    assert_eq!(s.generate_image("draw a mountain").await?, b"abc");
    model.join().unwrap();
    s.switch_chat("codex-a".into(), "src".into())?;
    assert!(s.generate_image("draw a mountain").await.is_err());
    Ok(())
}

#[tokio::test]
async fn omni_images_use_dedicated_model_and_leave_chat_pinned() -> Result<()> {
    let jarvis = TcpListener::bind("127.0.0.1:0")?;
    let omni = TcpListener::bind("127.0.0.1:0")?;
    let mut s = local_session(format!("http://{}/v1", jarvis.local_addr()?))?;
    s.pool.urls[1] = format!("http://{}/v1", omni.local_addr()?);
    s.pool.keys[1] = "omni-fixture".into();
    s.pool.models[1] = vec!["different-chat-model".into()];
    s.pool.pin = 1;
    let server = thread::spawn(move || {
        let (socket, headers, body) = receive(&omni);
        assert!(headers.starts_with("post /v1/images/generations "));
        assert!(headers.contains("authorization: bearer omni-fixture"));
        assert!(!headers.contains("x-openai-actor-authorization"));
        assert_eq!(
            body,
            json!({"model":"openai/gpt-image-2.6-flare","prompt":"draw a mountain"})
        );
        reply(
            socket,
            "application/json",
            "",
            r#"{"data":[{"b64_json":"YWJj"}]}"#,
        );

        let (mut socket, _, _) = receive(&omni);
        write!(
            socket,
            "HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
        )
        .unwrap();
    });
    assert_eq!(s.generate_image("draw a mountain").await?, b"abc");
    assert!(s.generate_image("draw a mountain").await.is_err());
    assert_eq!(s.pool.model, "fixture");
    assert_eq!(s.pool.pin, 0);
    jarvis.set_nonblocking(true)?;
    assert_eq!(
        jarvis.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
    server.join().unwrap();
    Ok(())
}

#[tokio::test]
async fn omni_image_http_failures_do_not_fall_back_or_send_to_jarvis() -> Result<()> {
    let jarvis = TcpListener::bind("127.0.0.1:0")?;
    jarvis.set_nonblocking(true)?;
    let omni = TcpListener::bind("127.0.0.1:0")?;
    let mut s = local_session(format!("http://{}", jarvis.local_addr()?))?;
    s.pool.urls[1] = format!("http://{}", omni.local_addr()?);
    s.pool.keys[1] = "omni-fixture".into();
    s.pool.models[1] = vec!["another-model".into()];
    s.pool.pin = 1;
    let server = thread::spawn(move || {
        let (socket, headers, body) = receive(&omni);
        assert!(headers.contains("authorization: bearer omni-fixture"));
        assert_eq!(body["model"], "openai/gpt-image-2.6-flare");
        reply(socket, "application/json", "", r#"{"error":"no access"}"#);
    });
    assert!(s.generate_image("draw a mountain").await.is_err());
    assert_eq!(s.pool.pin, 0);
    assert_eq!(s.pool.model, "fixture");
    server.join().unwrap();
    assert_eq!(
        jarvis.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
    Ok(())
}

#[tokio::test]
async fn either_provider_alone_uses_only_its_catalog() -> Result<()> {
    use std::io::{BufRead, BufReader};
    let unused = TcpListener::bind("127.0.0.1:0")?;
    let disabled = format!("http://{}", unused.local_addr()?);
    for active in 0..2 {
        let listener = TcpListener::bind("127.0.0.1:0")?;
        let mut urls = [disabled.clone(), disabled.clone()];
        urls[active] = format!("http://{}", listener.local_addr()?);
        let mut keys = ["  ".to_owned(), "  ".to_owned()];
        keys[active] = format!(" key-{active} ");
        let model = format!("catalog-{active}-{}", listener.local_addr()?.port());
        let expected = model.clone();
        let service = thread::spawn(move || {
            for probe in 0..3 {
                let (socket, _) = listener.accept().unwrap();
                socket
                    .set_read_timeout(Some(Duration::from_secs(5)))
                    .unwrap();
                let mut input = BufReader::new(&socket);
                let mut header = String::new();
                while !header.ends_with("\r\n\r\n") {
                    assert!(input.read_line(&mut header).unwrap() > 0);
                }
                let lower = header.to_lowercase();
                assert!(lower.starts_with("get /models "));
                assert!(lower.contains(&format!("authorization: bearer key-{active}\r\n")));
                assert_eq!(lower.contains("x-openai-actor-authorization"), active == 0);
                let catalog = if probe == 0 {
                    json!({"data":[{"id":" "}, {"id":null}]})
                } else {
                    json!({"data":[{"id":expected}]})
                };
                reply(socket, "application/json", "", &catalog.to_string());
            }
            let (socket, header, body) = receive(&listener);
            assert!(header.contains(&format!("authorization: bearer key-{active}\r\n")));
            assert_eq!(body["model"], expected);
            reply(
                socket,
                "text/event-stream",
                "",
                r#"data: {"type":"response.completed","response":{"output":[],"usage":{"output_tokens":0}}}

"#,
            );
        });
        assert!(
            Pool::open(urls.clone(), keys.clone(), String::new())
                .await
                .is_err()
        );
        assert!(
            Pool::open(urls.clone(), keys.clone(), "not-in-catalog".into())
                .await
                .is_err()
        );
        let request = if active == 0 {
            String::new()
        } else {
            model.clone()
        };
        let pool = Pool::open(urls, keys, request).await?;
        assert_eq!(pool.pin, active);
        assert_eq!(pool.connection_info(), format!("{model} | 1/1 catalog"));
        assert!(
            pool.request(active, &json!({"model":"wrong"}))
                .await
                .is_err()
        );
        let mut session = Session::init(
            pool,
            ":memory:".into(),
            "no-workspace".into(),
            "default".into(),
        )?;
        session.db.execute(
            "INSERT INTO pins VALUES('codex-only',?,?)",
            params![active ^ 1, model],
        )?;
        session.switch_chat("codex-only".into(), "no-workspace".into())?;
        assert_eq!(session.pool.pin, active);
        session
            .turn("hello".into(), &Output(Mutex::new(String::new())), None)
            .await?;
        service.join().unwrap();
        eprintln!("PASS: provider {active} only; one matching catalog, pinned route restored");
    }
    for keys in [[" ", ""], ["same", " same "]] {
        assert!(
            Pool::open(
                [disabled.clone(), disabled.clone()],
                keys.map(String::from),
                String::new()
            )
            .await
            .is_err()
        );
    }
    unused.set_nonblocking(true)?;
    assert_eq!(
        unused.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
    Ok(())
}

#[test]
fn catalog_picker_only_offers_returned_ids() -> Result<()> {
    let mut pool = local_session(String::new())?.pool;
    pool.models = [
        vec!["6.3 Astra".into(), "6.3 Astra".into()],
        vec!["6.1 Sol".into()],
    ];
    pool.choose("6.3 Astra")?;
    assert_eq!(pool.catalog_models(), ["6.3 Astra"]);
    assert!(pool.choose("6.1 Sol").is_err());
    assert_eq!(pool.model, "6.3 Astra");
    pool.keys[1] = "enabled".into();
    pool.models[1] = vec!["6.3 Astra".into(), "second-only".into()];
    let catalog = Arc::new(Catalog(Mutex::new(Some(pool))));
    assert_eq!(catalog.models(), ["6.3 Astra", "second-only"]);
    let client = Cube::new();
    let info = client.connect(
        catalog.clone(),
        "second-only".into(),
        ":memory:".into(),
        "no-workspace".into(),
        "default".into(),
    );
    assert_eq!(info, "second-only | 2/2 catalogs");
    assert_eq!(client.0.lock().unwrap().as_ref().unwrap().pool.pin, 1);
    assert!(catalog.models().is_empty());
    eprintln!(
        "PASS: only 6.3 Astra offered when 6.1 Sol absent; duplicate IDs collapsed; exclusive model routes to second provider"
    );
    Ok(())
}

#[test]
fn mobile_effort_is_bounded_and_applies_only_to_eligible_routes() -> Result<()> {
    let first = TcpListener::bind("127.0.0.1:0")?;
    let other = TcpListener::bind("127.0.0.1:0")?;
    let mut s = local_session(format!("http://{}", first.local_addr()?))?;
    s.pool.urls[1] = format!("http://{}", other.local_addr()?);
    s.pool.keys[1] = "other".into();
    s.pool.models[0] = vec![ModelEntry::parse(&json!({
        "id":"fixture", "supported_reasoning_levels":[{"effort":"medium"}, {"effort":"high"}, {"effort":"bad"}]
    })).unwrap()];
    s.pool.models[1] =
        vec![ModelEntry::parse(&json!({
        "id":"fixture", "supportedReasoningEfforts":[{"reasoningEffort":"high"},"persistent"]
    })).unwrap()];
    assert_eq!(s.pool.effort_levels(), ["medium", "high", "persistent"]);
    s.pool.keys[1].clear();
    assert_eq!(s.pool.effort_levels(), ["medium", "high"]);
    s.pool.keys[1] = "other".into();
    let cube = Cube(Mutex::new(Some(s)));
    let send = |level: Option<&str>| {
        cube.ask_with_effort(
            "No tools: hello".into(),
            level.map(str::to_owned),
            Box::new(Output(Mutex::new(String::new()))),
        )
    };
    assert!(send(Some("ultra")).contains("unavailable"));
    assert!(send(Some("custom")).contains("unavailable"));
    assert_eq!(
        cube.0.lock().unwrap().as_ref().unwrap().db.query_row(
            "SELECT COUNT(*) FROM turns",
            [],
            |r| r.get::<_, i64>(0)
        )?,
        0
    );
    let provider = thread::spawn(move || {
        for (index, (listener, effort)) in [
            (&first, Some("medium")),
            (&first, Some("high")),
            (&other, Some("high")),
            (&other, Some("persistent")),
            (&other, None),
        ]
        .into_iter()
        .enumerate()
        {
            let (mut socket, headers, body) = receive(listener);
            assert_eq!(body["model"], "fixture");
            assert_eq!(body["reasoning"]["effort"].as_str(), effort);
            assert_eq!(body.get("reasoning").is_some(), effort.is_some());
            assert_eq!(body["max_output_tokens"], 800);
            assert!(context::count(&body.to_string()) <= 2200);
            assert!(headers.contains(if index < 2 {
                "authorization: bearer local"
            } else {
                "authorization: bearer other"
            }));
            if index == 1 {
                write!(socket,"HTTP/1.1 429 Too Many Requests\r\nConnection: close\r\nContent-Length: 0\r\n\r\n").unwrap();
            } else {
                reply(
                    socket,
                    "text/event-stream",
                    "",
                    "data: {\"type\":\"response.completed\",\"response\":{\"output\":[]}}\n\n",
                );
            }
        }
    });
    for level in [Some("medium"), Some("high"), Some("persistent"), None] {
        assert_eq!(send(level), "");
    }
    provider.join().unwrap();
    assert_eq!(cube.0.lock().unwrap().as_ref().unwrap().pool.pin, 1);
    eprintln!(
        "PASS: model effort, same-model 429 retry, Persistent, reset, scoped capabilities and token budgets"
    );
    Ok(())
}
