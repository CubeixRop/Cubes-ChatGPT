//! Explicit Images screen only. Keep image bytes, history and source context out of chat prompts.
use super::*;
use base64::{Engine, engine::general_purpose::STANDARD};

impl Session {
    pub(super) async fn generate_image(&mut self, prompt: &str) -> Result<Vec<u8>> {
        ensure!(
            !self.id.starts_with("codex-") && !prompt.trim().is_empty(),
            "Use Images in ChatGPT"
        );
        let body = json!({
            "model": self.pool.model, "instructions": self.prefix, "input": prompt,
            "max_output_tokens": 800, "store": false, "stream": false,
            "tools": [{"type":"image_generation"}], "tool_choice":{"type":"image_generation"}
        });
        ensure!(
            context::count(&body.to_string()) <= 4000,
            "Image prompt too long"
        );
        for i in [self.pool.pin, self.pool.pin ^ 1] {
            let Some(mut response) = self.pool.request(i, &body).await? else {
                continue;
            };
            let mut data = Vec::new();
            while let Some(chunk) = response.chunk().await? {
                ensure!(
                    data.len() + chunk.len() <= 16 * 1024 * 1024,
                    "Image response too large"
                );
                data.extend_from_slice(&chunk);
            }
            let response: V = serde_json::from_slice(&data)?;
            let image = response["output"]
                .as_array()
                .into_iter()
                .flatten()
                .find(|item| item["type"] == "image_generation_call")
                .and_then(|item| item["result"].as_str())
                .ok_or_else(|| anyhow::anyhow!("No generated image"))?;
            let bytes = STANDARD.decode(image)?;
            ensure!(!bytes.is_empty(), "Empty image");
            self.pool.pin = i;
            self.db.execute(
                "INSERT OR REPLACE INTO pins VALUES(?,?,?)",
                params![self.id, i, self.pool.model],
            )?;
            return Ok(bytes);
        }
        bail!("Image tool unavailable")
    }
}
