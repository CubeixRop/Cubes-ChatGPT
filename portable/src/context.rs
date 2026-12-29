use super::*;
use rusqlite::OptionalExtension;
use std::{collections::HashSet, path::Path};
pub fn count(s: &str) -> usize {
    tiktoken_rs::o200k_base_singleton().encode_ordinary(s).len()
}
pub fn clip(s: &str, n: usize) -> String {
    let b = tiktoken_rs::o200k_base_singleton();
    let mut ids = b.encode_ordinary(s);
    if ids.len() <= n {
        return s.into();
    }
    ids.truncate(n);
    loop {
        if let Ok(t) = b.decode(&ids) {
            return t;
        }
        ids.pop();
    }
}
pub fn prefix(root: &Path) -> String {
    let map = files(root).take(60).collect::<Vec<_>>().join("\n");
    format!(
        "{}Workspace index (relative paths, possibly partial):\n{}",
        include_str!("instructions.txt").replace("\r\n", "\n"),
        clip(&map, 160)
    )
}
pub fn files(root: &Path) -> impl Iterator<Item = String> + '_ {
    ignore::WalkBuilder::new(root)
        .max_filesize(Some(512 * 1024))
        .filter_entry(|e| {
            let s = e.file_name().to_string_lossy().to_lowercase();
            !matches!(
                s.as_str(),
                "target"
                    | "build"
                    | "dist"
                    | "node_modules"
                    | "generated"
                    | "vendor"
                    | "graphify-out"
                    | "secrets"
                    | "credentials"
                    | "package-lock.json"
                    | "local.properties"
            ) && !s.ends_with(".lock")
                && !s.contains(".min.")
                && !s.contains(".generated.")
                && !s.contains("lock.yaml")
        })
        .build()
        .flatten()
        .filter(|e| e.file_type().is_some_and(|t| t.is_file()))
        .filter_map(move |e| {
            Some(
                e.path()
                    .strip_prefix(root)
                    .ok()?
                    .to_str()?
                    .replace('\\', "/"),
            )
        })
        .filter(|s| {
            matches!(
                s.rsplit('.').next(),
                Some(
                    "rs" | "kt"
                        | "java"
                        | "py"
                        | "cs"
                        | "md"
                        | "ts"
                        | "tsx"
                        | "js"
                        | "c"
                        | "cpp"
                        | "h"
                        | "go"
                        | "css"
                        | "html"
                        | "swift"
                )
            )
        })
        .take(600)
}
// Sparse hashed bag-of-words embedding, no remote encoder.
fn embed(s: &str) -> HashSet<u64> {
    use std::hash::{DefaultHasher, Hash, Hasher};
    s.split(|c: char| !c.is_alphanumeric())
        .filter(|w| w.len() > 2)
        .map(|w| {
            let mut h = DefaultHasher::new();
            w.to_lowercase().hash(&mut h);
            h.finish()
        })
        .collect()
}
impl Session {
    pub fn chunks(&self, q: &str) -> Result<Vec<(String, String)>> {
        let query = embed(q);
        let mut best: Vec<(usize, String, String)> = vec![];
        let mut bytes = 0;
        for file in files(&self.root) {
            let Ok(text) = std::fs::read_to_string(self.root.join(&file)) else {
                continue;
            };
            bytes += text.len();
            if bytes > 2_000_000 {
                break;
            }
            for (i, part) in text.as_bytes().chunks(900).enumerate() {
                let s = String::from_utf8_lossy(part);
                let v = embed(&s);
                let hits = query.intersection(&v).count();
                if hits == 0 {
                    continue;
                }
                let score = hits * hits * 1000 / v.len();
                if best.len() < 3 || score > best[2].0 {
                    best.push((score, format!("{file}@{}", i * 900), s.into_owned()));
                    best.sort_by_key(|x| std::cmp::Reverse(x.0));
                    best.truncate(3)
                }
            }
        }
        let mut out = Vec::new();
        let mut seen = HashSet::new();
        for (_, file, s) in best {
            let hash = blake3::hash(
                s.split_whitespace()
                    .collect::<Vec<_>>()
                    .join(" ")
                    .as_bytes(),
            )
            .to_hex()
            .to_string();
            let known: bool = self.db.query_row(
                "SELECT EXISTS(SELECT 1 FROM sent WHERE chat=? AND hash=?)",
                params![self.id, hash],
                |r| r.get(0),
            )?;
            if !seen.insert(hash.clone()) {
                continue;
            }
            let excerpt = if known { String::new() } else { clip(&s, 145) };
            out.push((hash.clone(), format!("\n{file} [{hash}] {excerpt}")));
        }
        Ok(out)
    }
    pub fn context(&self, user: &str) -> Result<String> {
        let mut stmt = self
            .db
            .prepare("SELECT user,answer FROM turns WHERE chat=? ORDER BY id DESC LIMIT 6")?;
        let mut recent = String::new();
        for row in stmt.query_map([&self.id], |r| {
            Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?))
        })? {
            let (u, a) = row?;
            recent += &format!("\nUser: {u}\nAssistant: {a}");
        }
        let (cursor, mut older) = self
            .db
            .query_row(
                "SELECT cursor,notes FROM summaries WHERE chat=?",
                [&self.id],
                |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?)),
            )
            .optional()?
            .unwrap_or_default();
        let mut next = cursor;
        let mut history=self.db.prepare("SELECT id,user,answer FROM turns WHERE chat=?1 AND id>?2 AND id <= (SELECT id FROM turns WHERE chat=?1 ORDER BY id DESC LIMIT 1 OFFSET 6) ORDER BY id")?;
        for row in history.query_map(params![self.id, cursor], |r| {
            Ok((
                r.get::<_, i64>(0)?,
                r.get::<_, String>(1)?,
                r.get::<_, String>(2)?,
            ))
        })? {
            let (id, u, a) = row?;
            older = clip(
                &format!("{} -> {}\n{older}", clip(&u, 25), clip(&a, 35)),
                500,
            );
            next = id;
        }
        if next != cursor {
            self.db.execute(
                "INSERT OR REPLACE INTO summaries VALUES(?,?,?)",
                params![self.id, next, older],
            )?;
        }

        Ok(format!(
            "Current user: {user}\nRecent (newest first):{recent}\nOlder notes: {}\nWorkspace:",
            clip(&older, 500)
        ))
    }
    // Record only complete, locally selected excerpts present in the accepted request.
    pub fn remember(&self, body: &V, chunks: &[(String, String)]) -> Result<()> {
        let input = body["input"].as_str().unwrap_or_default();
        for (hash, excerpt) in chunks {
            if input.contains(excerpt) {
                self.db.execute(
                    "INSERT OR IGNORE INTO sent VALUES(?,?)",
                    params![self.id, hash],
                )?;
            }
        }
        Ok(())
    }
    pub fn gate(
        &self,
        ctx: &str,
        menu: &tools::Menu,
        remaining: usize,
        output: usize,
        effort: Option<&str>,
    ) -> Result<(V, usize)> {
        let mut front = menu.render();
        if self.id.starts_with("codex-") {
            front.push_str("Coding workspace: inspect the selected source when relevant. Cite paths and lines, propose concrete changes in fenced code or unified diffs with validation steps. Files are read-only; never claim to have edited or run them.\n");
        }
        let mut body = json!({"model":self.pool.model,"instructions":self.prefix,"tools":tools::dispatcher(),"stream":true,"store":false,"tool_choice":if menu.is_empty(){"none"}else{"auto"},"max_output_tokens":output,"input":front});
        if let Some(level) = effort {
            body["reasoning"] = json!({"effort":level});
        }
        let base = count(&body.to_string());
        let mut n = remaining.saturating_sub(base + 20);
        while n >= 16 {
            body["input"] = V::String(format!("{front}{}", clip(ctx, n)));
            let actual = count(&body.to_string());
            if actual <= remaining {
                return Ok((body, actual));
            }
            n = n.saturating_sub(actual - remaining + 5)
        }
        bail!("Input budget exhausted")
    }
}
