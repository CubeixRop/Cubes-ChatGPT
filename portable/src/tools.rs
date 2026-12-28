use super::*;
use reqwest::Url;
use scraper::{Html, Selector};
use std::process::Command;
pub fn definitions() -> V {
    let mut list = vec![];
    for (name, desc, fields) in [
        (
            "code_search",
            "Find matching source snippets by file glob and regex in a single pass. Use this for unfamiliar symbols and cross-file references.",
            "pattern query",
        ),
        (
            "fs_glob",
            "List relative source paths matching a workspace glob. Use ** for recursive matches and narrow the extension where possible.",
            "pattern",
        ),
        (
            "read_lines",
            "Read a small inclusive range of numbered lines from one indexed source path. Lines are one-based. Maximum 80 lines.",
            "path start end",
        ),
        (
            "grep_regex",
            "Find a regular expression in indexed text. Returns at most fifty matches with one line before and after each hit.",
            "query",
        ),
        (
            "diff_summary",
            "Summarize tracked non-whitespace edits by path, changed hunk and enclosing symbol. No patch bodies are returned.",
            "",
        ),
        (
            "run_lint_test",
            "Run the configured workspace checks and return exit status plus at most twenty diagnostic lines. Only use when requested.",
            "",
        ),
        (
            "browser_search",
            "Find five public web addresses matching a short public query. Do not include private user details or source snippets.",
            "query",
        ),
        (
            "browser_fetch",
            "Read public HTTPS content as compact markdown with numbered links. Prefer this method to browser automation.",
            "url",
        ),
        (
            "browser_click",
            "Click one CSS selector only when static retrieval indicates a JavaScript-only page. Return updated visible text.",
            "url selector",
        ),
        (
            "browser_type",
            "Enter public search text into a CSS selected field on a JavaScript-only page. Do not enter sensitive information.",
            "url selector text",
        ),
    ] {
        let mut props = json!({});
        let keys: Vec<_> = fields.split_whitespace().collect();
        for k in &keys {
            props[*k] = json!({"type":if matches!(*k,"start"|"end"){"integer"}else{"string"}})
        }
        list.push(json!({"type":"function","name":name,"description":desc,"parameters":{"type":"object","properties":props,"required":keys,"additionalProperties":false}}))
    }
    V::Array(list)
}
fn compact(s: &str, n: usize) -> String {
    let id = blake3::hash(s.as_bytes()).to_hex();
    format!(
        "[{}] {}",
        &id[..12],
        s.chars().take(n - 15).collect::<String>()
    )
}
fn public(s: &str) -> Result<Url> {
    let u = Url::parse(s)?;
    ensure!(
        u.scheme() == "https"
            && u.domain().is_some_and(|h| h.contains('.')
                && !h.ends_with(".local")
                && !h.ends_with(".localhost"))
            && u.port().is_none()
            && u.username().is_empty()
            && u.password().is_none()
    );
    Ok(u)
}
async fn page(http: &Client, url: &Url) -> Result<String> {
    let mut r = http.get(url.clone()).send().await?.error_for_status()?;
    ensure!(r.status().is_success());
    let mut data = vec![];
    while let Some(c) = r.chunk().await? {
        ensure!(data.len() + c.len() <= 2_000_000);
        data.extend(c)
    }
    Ok(String::from_utf8_lossy(&data).into_owned())
}
fn extract(html: &str, url: &Url, search: bool) -> Result<String> {
    use lol_html::{RewriteStrSettings, element, rewrite_str};
    let clean = rewrite_str(
        html,
        RewriteStrSettings {
            element_content_handlers: vec![element!(
                "script,style,nav,footer,aside,form,noscript",
                |e| {
                    e.remove();
                    Ok(())
                }
            )],
            ..Default::default()
        },
    )?;
    let doc = Html::parse_document(&clean);
    let select = |s| Selector::parse(s).unwrap();
    let node = doc
        .select(&select("article,main,[role=main]"))
        .max_by_key(|e| e.text().map(str::len).sum::<usize>())
        .unwrap_or(doc.root_element());
    let mut links = vec![];
    for a in node.select(&select("a[href]")) {
        let Ok(mut u) = url.join(a.value().attr("href").unwrap()) else {
            continue;
        };
        if search {
            let redirect = u
                .query_pairs()
                .find(|p| p.0 == "uddg")
                .map(|p| p.1.into_owned());
            if let Some(s) = redirect {
                u = Url::parse(&s)?
            }
            if u.host_str().unwrap_or("").ends_with("duckduckgo.com") {
                continue;
            }
        }
        if !matches!(u.scheme(), "http" | "https") {
            continue;
        }
        let line = if search {
            u.to_string()
        } else {
            format!(
                "[{}] {} -> {u}",
                links.len() + 1,
                a.text().collect::<String>().trim()
            )
        };
        if !links.contains(&line) {
            links.push(line)
        }
        if links.len() == 5 {
            break;
        }
    }
    if search {
        return Ok(links.join("\n"));
    }
    Ok(format!(
        "{}\n{}",
        htmd::convert(&node.html())?
            .chars()
            .take(3000)
            .collect::<String>(),
        links.join("\n")
    ))
}
impl Session {
    pub async fn run(&self, name: &str, a: &V) -> Result<String> {
        let field = |k: &str| a[k].as_str().unwrap_or_default();
        let mut out = String::new();
        match name {
            "fs_glob" | "grep_regex" | "read_lines" | "code_search" => {
                let pattern = if field("pattern").is_empty() {
                    "**"
                } else {
                    field("pattern")
                };
                let glob = globset::Glob::new(pattern)?.compile_matcher();
                let re = regex::Regex::new(field("query"))?;
                let start = a["start"].as_u64().unwrap_or(1).max(1) as usize;
                let end = a["end"].as_u64().unwrap_or(0) as usize;
                let mut hits = 0;
                'files: for f in context::files(&self.root).filter(|p| glob.is_match(p)) {
                    if name == "fs_glob" {
                        out += &format!("{f}\n");
                        if out.len() > 2000 {
                            break;
                        }
                        continue;
                    }
                    if name == "read_lines" && f != field("path") {
                        continue;
                    }
                    let Ok(body) = std::fs::read_to_string(self.root.join(&f)) else {
                        continue;
                    };
                    let lines = body.lines().collect::<Vec<_>>();
                    for (i, line) in lines.iter().enumerate() {
                        if name == "read_lines" {
                            if i + 1 >= start && i < end.min(start.saturating_add(79)) {
                                out += &format!("{} {line}\n", i + 1)
                            }
                        } else if re.is_match(line) {
                            hits += 1;
                            out += &format!(
                                "{f}:{} {}\n",
                                i + 1,
                                lines[i.saturating_sub(1)..(i + 2).min(lines.len())].join("\n")
                            )
                        }
                        if hits >= 50 || out.len() >= 2000 {
                            break 'files;
                        }
                    }
                }
            }
            "diff_summary" => {
                let d = Command::new("git")
                    .current_dir(&self.root)
                    .args([
                        "diff",
                        "--unified=1",
                        "-w",
                        "--no-ext-diff",
                        "--no-textconv",
                        "--",
                        ".",
                        ":!*.lock",
                        ":!*lock.json",
                        ":!*generated*",
                        ":!dist/**",
                        ":!build/**",
                    ])
                    .output()?;
                ensure!(d.status.success());
                out = String::from_utf8_lossy(&d.stdout)
                    .lines()
                    .filter(|l| l.starts_with("diff --git") || l.starts_with("@@"))
                    .take(50)
                    .collect::<Vec<_>>()
                    .join("\n")
            }
            "run_lint_test" => {
                ensure!(std::env::var("CUBE_TRUST_CHECKS").as_deref() == Ok("1"));
                for cmd in ["clippy", "test"] {
                    let mut c = Command::new("cargo");
                    c.current_dir(&self.root)
                        .args([cmd, "--offline", "--locked", "--quiet"]);
                    for (k, _) in std::env::vars_os()
                        .filter(|(k, _)| k.to_string_lossy().starts_with("CUBE_"))
                    {
                        c.env_remove(k);
                    }
                    let r = c.output()?;
                    out += &format!(
                        "{cmd} {}\n{}{}",
                        r.status,
                        String::from_utf8_lossy(&r.stderr),
                        String::from_utf8_lossy(&r.stdout)
                    )
                }
                out = out.lines().take(20).collect::<Vec<_>>().join("\n")
            }
            "browser_search" | "browser_fetch" => {
                let search = name == "browser_search";
                let url = if search {
                    Url::parse_with_params(
                        "https://html.duckduckgo.com/html/",
                        [("q", field("query"))],
                    )?
                } else {
                    public(field("url"))?
                };
                out = extract(&page(&self.pool.http, &url).await?, &url, search)?
            }
            #[cfg(feature = "pc")]
            "browser_click" | "browser_type" => {
                let u = public(field("url"))?;
                let raw = page(&self.pool.http, &u).await?;
                ensure!(extract(&raw, &u, false)?.trim().len() < 200);
                out = js(u.as_str(), field("selector"), field("text")).await?
            }
            _ => bail!("Unavailable tool"),
        };
        Ok(compact(
            &out,
            if name == "browser_fetch" { 4000 } else { 2000 },
        ))
    }
}
#[cfg(feature = "pc")]
async fn js(url: &str, selector: &str, text: &str) -> Result<String> {
    use chromiumoxide::{Browser, BrowserConfig, Page};
    static ENGINE: tokio::sync::Mutex<Option<(Browser, Page, String)>> =
        tokio::sync::Mutex::const_new(None);
    let mut slot = ENGINE.lock().await;
    if slot.is_none() {
        let mut config = BrowserConfig::builder();
        if let Ok(path) = std::env::var("CUBE_CHROME") {
            config = config.chrome_executable(path)
        }
        let (browser, mut events) =
            Browser::launch(config.build().map_err(anyhow::Error::msg)?).await?;
        tokio::spawn(async move { while let Some(Ok(_)) = events.next().await {} });
        let page = browser.new_page("about:blank").await?;
        *slot = Some((browser, page, String::new()))
    }
    let (_, page, last) = slot.as_mut().unwrap();
    if last != url {
        page.goto(url).await?;
        *last = url.into()
    }
    let element = page.find_element(selector).await?;
    element.click().await?;
    if !text.is_empty() {
        element.type_str(text).await?;
    }
    Ok(page
        .evaluate("document.body.innerText")
        .await?
        .into_value()?)
}
#[cfg(all(test, feature = "pc"))]
#[tokio::test]
#[ignore = "requires installed headless Chromium"]
async fn javascript() -> Result<()> {
    let url =
        "data:text/html,<button id='go' onclick=\"document.body.innerText='ready'\">start</button>";
    assert!(js(url, "#go", "").await?.contains("ready"));
    Ok(())
}
