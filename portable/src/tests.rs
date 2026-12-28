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
