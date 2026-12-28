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
    let (body, n) = s.gate(&"你好 🦀".repeat(4000), 2200, 800)?;
    assert!(n <= 2200);
    assert_eq!(body["store"], false);
    let static_tokens = context::count(&format!("{}{}", s.prefix, s.tools));
    eprintln!("static tokens {static_tokens}");
    assert!(static_tokens >= 1024);
    let (next, m) = s.gate("result", 4000 - n, 600)?;
    assert!(n + m <= 4000);
    assert_eq!(body["instructions"], next["instructions"]);
    assert_eq!(body["tools"], next["tools"]);
    for _ in 0..2 {
        s.turn("question".into(), &sink).await?;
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
        s.gate("short", 2200, 800)?;
    }
    eprintln!("warm short gate mean: {:?}", start.elapsed() / 20);
    Ok(())
}
#[tokio::test]
#[ignore = "requires fresh CUBE_JARVIS and CUBE_OMNI credentials; makes two billable requests"]
async fn live_cache() -> Result<()> {
    let keys = [std::env::var("CUBE_JARVIS")?, std::env::var("CUBE_OMNI")?];
    let p = Pool::open(
        URLS.map(String::from),
        keys,
        std::env::var("CUBE_MODEL").unwrap_or_default(),
    )
    .await?;
    ensure!(
        p.models.iter().all(|m| m.contains(&p.model)),
        "Select a model present in both catalogs"
    );
    let mut s = Session::init(p, ":memory:".into(), "no-workspace".into(), "probe".into())?;
    let sink = Output(Mutex::new(String::new()));
    let mut route = None;
    for i in 0..2 {
        let (body, n) = s.gate(
            &format!("Reply only with the number {i}. Do not use tools."),
            2200,
            128,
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
    let ctx = make_context()?;
    assert!(ctx.contains("User: question 994") && !ctx.contains("User: question 993"));
    s.gate(&ctx, 2200, 800)?;
    let cold = start.elapsed();
    let mut times = Vec::new();
    for _ in 0..25 {
        let t = std::time::Instant::now();
        let (_, tokens) = s.gate(&make_context()?, 2200, 800)?;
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
        models: [vec![String::new()], vec![]],
        model: String::new(),
        pin: 0,
    };
    let sink = Output(Mutex::new(String::new()));
    assert!(p.send(&json!({}), &sink).await.is_err());
    fixture.join().unwrap();
    assert_eq!(*sink.0.lock().unwrap(), "first second");
    Ok(())
}
