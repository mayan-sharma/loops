//! Claude through the Anthropic Messages API: list models, and chat with one.
//!
//! `GET /v1/models` lists the models; only those with adaptive thinking and
//! effort control are offered. `POST /v1/messages` streams a reply as
//! server-sent events, which [`EventStream`] turns into the same
//! [`ChatDelta`]s LM Studio's stream becomes, so the agent cannot tell the two
//! apart. Thinking blocks are never sent back to the model: the API allows
//! dropping them, and replaying them would tie a conversation to one model.
//!
//! The API key comes from `ANTHROPIC_API_KEY`, else from the saved keys (see
//! [`crate::auth`]), and can be changed while running ([`Anthropic::set_key`]).
//! It never appears in an error, a log line or `Debug` output.

use std::{
    collections::HashMap,
    fmt,
    sync::{Mutex, MutexGuard, PoisonError},
};

use anyhow::{Context, Result, anyhow, bail};
use reqwest::{
    StatusCode,
    header::{HeaderMap, HeaderValue, RETRY_AFTER},
};
use serde::Deserialize;
use serde_json::{Value, json};
use tokio::sync::mpsc;

pub use crate::lmstudio::HTTP_TIMEOUT;
use crate::{
    Message, Role,
    auth::{self, ANTHROPIC, Credentials},
    backend::{BoxFuture, ModelBackend, Provider},
    chat::{ChatDelta, RequestOptions, SseParser, Thinking},
    lmstudio::{ModelInfo, ModelState},
    tools::ToolSpec,
};

/// Where the API lives.
pub const BASE_URL: &str = "https://api.anthropic.com";

/// The API version every request asks for.
pub const API_VERSION: &str = "2026-10-21";

/// Reply cap when nobody chose one: the API's guidance for streamed requests.
pub const DEFAULT_MAX_TOKENS: u64 = 64_000;

/// The most any model may write in one reply, for a model whose own cap is unknown.
pub const MAX_OUTPUT_TOKENS: u64 = 128_000;

/// What a call that needs a key says without one.
const NOT_SIGNED_IN: &str = "not signed in to Anthropic: /login";

/// Client for the Anthropic API, signed in or not.
pub struct Anthropic {
    base_url: String,
    http: reqwest::Client,
    /// The API key; `None` when signed out.
    key: Mutex<Option<String>>,
    /// The last listing, by id, for each model's output cap.
    models: Mutex<HashMap<String, ModelInfo>>,
}

/// Says whether a key is set, never what it is.
impl fmt::Debug for Anthropic {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let key = if self.signed_in() { "set" } else { "unset" };
        f.debug_struct("Anthropic")
            .field("base_url", &self.base_url)
            .field("key", &format_args!("{key}"))
            .field("models", &lock(&self.models).len())
            .finish()
    }
}

impl Default for Anthropic {
    fn default() -> Self {
        Self::new()
    }
}

/// Locks `mutex`, ignoring poisoning: what it guards is never left half-written.
fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

impl Anthropic {
    /// A client with no key: it lists nothing and cannot chat until
    /// [`Anthropic::set_key`] gives it one.
    pub fn new() -> Self {
        Self::with_base_url(BASE_URL)
    }

    /// A client for the API at `base_url` (e.g. a local test server), with no key.
    pub fn with_base_url(base_url: &str) -> Self {
        Self {
            base_url: base_url.trim_end_matches('/').to_owned(),
            http: reqwest::Client::new(),
            key: Mutex::new(None),
            models: Mutex::default(),
        }
    }

    /// A client with the key from [`auth::ENV_KEY`], else the one saved in
    /// `~/.loops/auth.json`, else none.
    pub fn resolve() -> Self {
        Self::resolve_from(auth::env_key().as_deref(), &Credentials::load())
    }

    /// A client with the key `env` (the environment's), else the one saved in
    /// `file`, else none. Blank keys count as none.
    pub fn resolve_from(env: Option<&str>, file: &Credentials) -> Self {
        let anthropic = Self::new();
        let env = env.filter(|key| !key.trim().is_empty());
        anthropic.set_key(env.or_else(|| file.get(ANTHROPIC)).map(str::to_owned));
        anthropic
    }

    /// Signs in with `key` (trimmed; blank means none), or out with `None`.
    /// Requests already sent keep the key they started with.
    pub fn set_key(&self, key: Option<String>) {
        let key = key
            .map(|key| key.trim().to_owned())
            .filter(|key| !key.is_empty());
        *lock(&self.key) = key;
    }

    /// Whether a key is set. It may still be wrong; only a request tells.
    pub fn signed_in(&self) -> bool {
        lock(&self.key).is_some()
    }

    /// The last four characters of the key, to show which one is in use.
    pub fn key_tail(&self) -> Option<String> {
        let key = lock(&self.key);
        let chars: Vec<char> = key.as_deref()?.chars().collect();
        Some(chars[chars.len().saturating_sub(4)..].iter().collect())
    }

    /// The key, or the error a call without one fails with.
    fn key(&self) -> Result<String> {
        lock(&self.key)
            .clone()
            .ok_or_else(|| anyhow!(NOT_SIGNED_IN))
    }

    /// The headers every request carries. The key is marked sensitive, so
    /// it is left out if the headers are ever printed.
    fn headers(key: &str) -> Result<HeaderMap> {
        let mut key = HeaderValue::from_str(key)
            .map_err(|_| anyhow!("the Anthropic API key holds characters a header cannot carry"))?;
        key.set_sensitive(true);
        let mut headers = HeaderMap::new();
        headers.insert("x-api-key", key);
        headers.insert("anthropic-version", HeaderValue::from_static(API_VERSION));
        Ok(headers)
    }

    /// The models that can run here (see [`supported`]), in the API's order.
    /// Without a key, none.
    pub async fn list_models(&self) -> Result<Vec<ModelInfo>> {
        let Some(key) = lock(&self.key).clone() else {
            return Ok(Vec::new());
        };
        let url = format!("{}/v1/models?limit=1000", self.base_url);
        let response = self
            .http
            .get(&url)
            .headers(Self::headers(&key)?)
            .timeout(HTTP_TIMEOUT)
            .send()
            .await
            .context("GET /v1/models")?;
        let response = check(response, "GET /v1/models").await?;
        let list: ModelList = response
            .json()
            .await
            .context("unexpected response from GET /v1/models")?;
        let models = models_from(list);
        let mut cache = lock(&self.models);
        cache.clear();
        cache.extend(models.iter().map(|m| (m.id.clone(), m.clone())));
        Ok(models)
    }

    /// The listed entry for `id`, listing first if it has not been seen.
    pub async fn load_model(&self, id: &str) -> Result<ModelInfo> {
        self.key()?;
        if let Some(model) = lock(&self.models).get(id).cloned() {
            return Ok(model);
        }
        self.list_models()
            .await?
            .into_iter()
            .find(|m| m.id == id)
            .ok_or_else(|| anyhow!("Anthropic does not offer {id}"))
    }

    /// Streams a reply from `model` into `sink`: deltas, one `Done`, then
    /// `Usage`. A refusal fails after its `Done`.
    ///
    /// No overall timeout: a long reply is legitimately slow, and the caller
    /// cancels by dropping this future. Returns early if `sink` is closed.
    pub async fn chat(
        &self,
        model: &str,
        messages: &[Message],
        tools: &[ToolSpec],
        options: &RequestOptions,
        sink: mpsc::Sender<ChatDelta>,
    ) -> Result<()> {
        let key = self.key()?;
        let cap = lock(&self.models)
            .get(model)
            .and_then(|m| m.max_output_tokens);
        let body = anthropic_body(model, messages, tools, options, cap);
        let url = format!("{}/v1/messages", self.base_url);
        let response = self
            .http
            .post(&url)
            .headers(Self::headers(&key)?)
            .json(&body)
            .send()
            .await
            .context("POST /v1/messages")?;
        let mut response = check(response, "POST /v1/messages").await?;

        let mut parser = SseParser::new();
        let mut events = EventStream::default();
        while let Some(bytes) = response
            .chunk()
            .await
            .context("reading the reply from POST /v1/messages")?
        {
            for payload in parser.push(&bytes) {
                for delta in events.parse(&payload)? {
                    if sink.send(delta).await.is_err() {
                        // Nobody is listening any more.
                        return Ok(());
                    }
                }
                if events.stopped {
                    return events.outcome();
                }
            }
        }
        bail!("the reply from POST /v1/messages ended before it said it was done")
    }
}

impl ModelBackend for Anthropic {
    /// Nothing to start: the API is always up, or a request says otherwise.
    fn start(&self) -> BoxFuture<'_, Result<Option<ModelInfo>>> {
        Box::pin(async { Ok(None) })
    }

    fn list_models(&self) -> BoxFuture<'_, Result<Vec<ModelInfo>>> {
        Box::pin(Anthropic::list_models(self))
    }

    fn load_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<ModelInfo>> {
        Box::pin(Anthropic::load_model(self, id))
    }

    /// Nothing to unload: the model runs remotely.
    fn unload_model<'a>(&'a self, _id: &'a str) -> BoxFuture<'a, Result<()>> {
        Box::pin(async { Ok(()) })
    }

    fn chat<'a>(
        &'a self,
        model: &'a str,
        messages: &'a [Message],
        tools: &'a [ToolSpec],
        options: &'a RequestOptions,
        sink: mpsc::Sender<ChatDelta>,
    ) -> BoxFuture<'a, Result<()>> {
        Box::pin(Anthropic::chat(self, model, messages, tools, options, sink))
    }
}

/// `response` if it succeeded, else an error with the API's own message, and
/// how long to wait when rate-limited.
async fn check(response: reqwest::Response, what: &str) -> Result<reqwest::Response> {
    let status = response.status();
    if status.is_success() {
        return Ok(response);
    }
    let retry_after = response
        .headers()
        .get(RETRY_AFTER)
        .and_then(|value| value.to_str().ok())
        .map(str::to_owned);
    let text = response.text().await.unwrap_or_default();
    let message = serde_json::from_str::<Value>(&text)
        .ok()
        .and_then(|body| body.pointer("/error/message")?.as_str().map(str::to_owned))
        .unwrap_or_else(|| text.trim().to_owned());
    let mut error = format!("{what} returned {status}: {message}");
    if status == StatusCode::TOO_MANY_REQUESTS
        && let Some(seconds) = retry_after
    {
        error.push_str(&format!(" (retry after {seconds}s)"));
    }
    Err(anyhow!(error))
}

/// Body of `GET /v1/models`. Entries are read loosely, since only a few
/// fields matter and the capabilities tree may grow.
#[derive(Debug, Deserialize)]
struct ModelList {
    data: Vec<Value>,
}

/// The listed models that can run here, as [`ModelInfo`]s.
fn models_from(list: ModelList) -> Vec<ModelInfo> {
    list.data
        .iter()
        .filter(|entry| supported(entry))
        .filter_map(|entry| {
            let id = entry["id"].as_str()?.to_owned();
            let window = entry["max_input_tokens"].as_u64();
            Some(ModelInfo {
                id,
                kind: "llm".to_owned(),
                arch: Some("anthropic".to_owned()),
                quantization: None,
                state: ModelState::Loaded,
                max_context_length: window,
                loaded_context_length: window,
                capabilities: vec!["tool_use".to_owned()],
                provider: Provider::Anthropic,
                max_output_tokens: entry["max_tokens"].as_u64(),
            })
        })
        .collect()
}

/// Whether a listed model has what the request needs: adaptive thinking and
/// effort control. Without a capabilities tree, judged by its id: Claude
/// models other than the 4.5 generation and Haiku 4.
fn supported(entry: &Value) -> bool {
    let yes = |pointer: &str| entry.pointer(pointer) == Some(&Value::Bool(true));
    match entry.get("capabilities") {
        Some(capabilities) if !capabilities.is_null() => {
            yes("/capabilities/thinking/types/adaptive/supported")
                && yes("/capabilities/effort/supported")
        }
        _ => entry["id"].as_str().is_some_and(|id| {
            id.starts_with("claude-") && !id.contains("-4-5") && !id.contains("haiku-4")
        }),
    }
}

/// The `output_config.effort` for a thinking level; `None` leaves it out.
/// Thinking cannot be turned off, so `Off` asks for the least.
fn effort(thinking: Thinking) -> Option<&'static str> {
    match thinking {
        Thinking::Default => None,
        Thinking::Off | Thinking::Low => Some("low"),
        Thinking::Medium => Some("medium"),
        Thinking::High => Some("high"),
    }
}

/// A streaming `POST /v1/messages` body.
///
/// System messages become one `system` text block marked for caching. The
/// reply cap is the user's cap (else [`DEFAULT_MAX_TOKENS`]), no more than the
/// model's own (`model_cap`, else [`MAX_OUTPUT_TOKENS`]) nor than the room
/// left in the window (`options.max_tokens`). Thinking is always adaptive;
/// `output_config` is sent only when the level asks for an effort.
pub fn anthropic_body(
    model: &str,
    messages: &[Message],
    tools: &[ToolSpec],
    options: &RequestOptions,
    model_cap: Option<u64>,
) -> Value {
    let max_tokens = options
        .user_max_tokens
        .unwrap_or(DEFAULT_MAX_TOKENS)
        .min(model_cap.unwrap_or(MAX_OUTPUT_TOKENS))
        .min(options.max_tokens.unwrap_or(u64::MAX))
        .max(1);
    let mut body = json!({
        "model": model,
        "max_tokens": max_tokens,
        "messages": to_anthropic_messages(messages),
        "thinking": { "type": "adaptive" },
        "stream": true,
    });
    let system: Vec<&str> = messages
        .iter()
        .filter(|m| m.role == Role::System && !m.content.trim().is_empty())
        .map(|m| m.content.as_str())
        .collect();
    if !system.is_empty() {
        body["system"] = json!([{
            "type": "text",
            "text": system.join("\n\n"),
            "cache_control": { "type": "ephemeral" },
        }]);
    }
    if !tools.is_empty() {
        body["tools"] = tools
            .iter()
            .map(|tool| {
                json!({
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.parameters,
                })
            })
            .collect();
    }
    if let Some(effort) = effort(options.thinking) {
        body["output_config"] = json!({ "effort": effort });
    }
    body
}

/// The `messages` array of a request. System and harness messages are left
/// out; tool results become `tool_result` blocks of a user message. Blank text
/// is dropped, since the API refuses it. Every run of messages with the same
/// role becomes one message, since the API wants them to alternate; in a
/// merged user message the tool results come first.
pub fn to_anthropic_messages(messages: &[Message]) -> Value {
    let mut turns: Vec<(&str, Vec<Value>)> = Vec::new();
    for message in messages {
        let (role, blocks) = match message.role {
            Role::System | Role::Harness => continue,
            Role::User => ("user", text_block(&message.content).into_iter().collect()),
            Role::Assistant => {
                let mut blocks: Vec<Value> = text_block(&message.content).into_iter().collect();
                blocks.extend(message.tool_calls.iter().map(|call| {
                    let input = serde_json::from_str::<Value>(&call.arguments)
                        .ok()
                        .filter(Value::is_object)
                        .unwrap_or_else(|| json!({}));
                    json!({ "type": "tool_use", "id": call.id, "name": call.name, "input": input })
                }));
                ("assistant", blocks)
            }
            Role::Tool => {
                let mut block = json!({
                    "type": "tool_result",
                    "tool_use_id": message.tool_call_id.as_deref().unwrap_or_default(),
                });
                if !message.content.trim().is_empty() {
                    block["content"] = json!(message.content);
                }
                ("user", vec![block])
            }
        };
        if blocks.is_empty() {
            continue;
        }
        match turns.last_mut() {
            Some((last, merged)) if *last == role => merged.extend(blocks),
            _ => turns.push((role, blocks)),
        }
    }
    turns
        .into_iter()
        .map(|(role, mut blocks)| {
            // Stable, so each kind keeps its order.
            blocks.sort_by_key(|block| block["type"] != "tool_result");
            json!({ "role": role, "content": blocks })
        })
        .collect()
}

/// A text block, or `None` for blank text.
fn text_block(text: &str) -> Option<Value> {
    (!text.trim().is_empty()).then(|| json!({ "type": "text", "text": text }))
}

/// Turns the events of one streamed reply into [`ChatDelta`]s.
#[derive(Debug, Default)]
struct EventStream {
    /// Everything the model read: input plus cached input, read or written.
    prompt_tokens: u64,
    /// What it wrote so far, thinking included.
    output_tokens: u64,
    stop_reason: Option<String>,
    /// `stop_details.category` of a refusal.
    refusal_category: Option<String>,
    /// For each content block that is a tool call, which call it is.
    tool_calls: HashMap<u64, usize>,
    /// Whether `message_stop` has arrived.
    stopped: bool,
}

impl EventStream {
    /// The deltas one event's `data:` payload stands for. An `error` event,
    /// or a stop the harness cannot continue from, is an error.
    fn parse(&mut self, payload: &str) -> Result<Vec<ChatDelta>> {
        let event: Value = serde_json::from_str(payload)
            .with_context(|| format!("bad stream event: {payload}"))?;
        let text = |value: &Value| value.as_str().unwrap_or_default().to_owned();
        let mut deltas = Vec::new();
        match event["type"].as_str().unwrap_or_default() {
            "message_start" => self.count_input(&event["message"]["usage"]),
            "content_block_start" => {
                let block = &event["content_block"];
                match block["type"].as_str() {
                    Some("tool_use") => {
                        let call = self.tool_calls.len();
                        let index = event["index"].as_u64().unwrap_or_default();
                        self.tool_calls.insert(index, call);
                        deltas.push(ChatDelta::ToolCall {
                            index: call,
                            id: block["id"].as_str().map(str::to_owned),
                            name: block["name"].as_str().map(str::to_owned),
                            arguments: String::new(),
                        });
                    }
                    Some("text") if !text(&block["text"]).is_empty() => {
                        deltas.push(ChatDelta::Content(text(&block["text"])));
                    }
                    // Thinking blocks start empty; redacted ones never show.
                    _ => {}
                }
            }
            "content_block_delta" => {
                let delta = &event["delta"];
                match delta["type"].as_str().unwrap_or_default() {
                    "text_delta" => deltas.push(ChatDelta::Content(text(&delta["text"]))),
                    "thinking_delta" => {
                        deltas.push(ChatDelta::Reasoning(text(&delta["thinking"])));
                    }
                    "input_json_delta" => {
                        let index = event["index"].as_u64().unwrap_or_default();
                        if let Some(&call) = self.tool_calls.get(&index) {
                            deltas.push(ChatDelta::ToolCall {
                                index: call,
                                id: None,
                                name: None,
                                arguments: text(&delta["partial_json"]),
                            });
                        }
                    }
                    // `signature_delta` belongs to thinking, which is never replayed.
                    _ => {}
                }
                deltas.retain(|delta| match delta {
                    ChatDelta::Content(text) | ChatDelta::Reasoning(text) => !text.is_empty(),
                    _ => true,
                });
            }
            "message_delta" => {
                let delta = &event["delta"];
                if let Some(reason) = delta["stop_reason"].as_str() {
                    self.stop_reason = Some(reason.to_owned());
                }
                if let Some(category) = delta.pointer("/stop_details/category") {
                    self.refusal_category = category.as_str().map(str::to_owned);
                }
                let usage = &event["usage"];
                if let Some(output) = usage["output_tokens"].as_u64() {
                    self.output_tokens = output;
                }
                if !usage["input_tokens"].is_null() {
                    self.count_input(usage);
                }
                if self.stop_reason.as_deref() == Some("pause_turn") {
                    bail!("pause_turn is not supported");
                }
            }
            "message_stop" => {
                self.stopped = true;
                deltas.push(ChatDelta::Done {
                    finish_reason: self.stop_reason.as_deref().map(finish_reason),
                });
                deltas.push(ChatDelta::Usage {
                    prompt_tokens: self.prompt_tokens,
                    completion_tokens: self.output_tokens,
                });
            }
            "error" => {
                let error = &event["error"];
                let message = error["message"].as_str().map_or_else(
                    || error.to_string(),
                    |message| match error["type"].as_str() {
                        Some(kind) => format!("{kind}: {message}"),
                        None => message.to_owned(),
                    },
                );
                bail!("Anthropic stream error: {message}");
            }
            // `ping`, `content_block_stop` and anything new.
            _ => {}
        }
        Ok(deltas)
    }

    /// Records the prompt size from a `usage` object.
    fn count_input(&mut self, usage: &Value) {
        let count = |field: &str| usage[field].as_u64().unwrap_or_default();
        self.prompt_tokens = count("input_tokens")
            + count("cache_read_input_tokens")
            + count("cache_creation_input_tokens");
    }

    /// How the reply ended, once `message_stop` has arrived: a refusal is an
    /// error, anything else is fine.
    fn outcome(&self) -> Result<()> {
        if self.stop_reason.as_deref() == Some("refusal") {
            return Err(match &self.refusal_category {
                Some(category) => anyhow!("Claude declined this request ({category})"),
                None => anyhow!("Claude declined this request"),
            });
        }
        Ok(())
    }
}

/// The stop reason in the words the agent knows (OpenAI's); others unchanged.
fn finish_reason(stop_reason: &str) -> String {
    match stop_reason {
        "end_turn" | "stop_sequence" => "stop",
        "tool_use" => "tool_calls",
        "max_tokens" => "length",
        other => other,
    }
    .to_owned()
}

#[cfg(test)]
mod tests {
    use std::{
        io::{Read, Write},
        net::TcpListener,
        thread,
    };

    use super::*;
    use crate::{ToolCall, test_support::TempDir};

    const KEY: &str = "sk-ant-api03-secret-7f3a";

    fn user(text: &str) -> Message {
        Message::new(Role::User, text)
    }

    fn call(id: &str, arguments: &str) -> ToolCall {
        ToolCall {
            id: id.into(),
            name: "read_file".into(),
            arguments: arguments.into(),
        }
    }

    fn body_for(messages: &[Message], options: &RequestOptions) -> Value {
        anthropic_body("claude-opus-5-5", messages, &[], options, None)
    }

    #[test]
    fn system_messages_become_one_cached_block() {
        let messages = [
            Message::new(Role::System, "be brief"),
            Message::new(Role::System, "  "),
            Message::new(Role::System, "use tools"),
            user("hi"),
        ];
        let body = body_for(&messages, &RequestOptions::default());
        assert_eq!(
            body["system"],
            json!([{
                "type": "text",
                "text": "be brief\n\nuse tools",
                "cache_control": { "type": "ephemeral" },
            }])
        );
        assert_eq!(
            body["messages"],
            json!([{ "role": "user", "content": [{ "type": "text", "text": "hi" }] }])
        );
        let plain = body_for(&[user("hi")], &RequestOptions::default());
        assert_eq!(plain.get("system"), None, "no system prompt, no block");
    }

    #[test]
    fn only_the_allowed_fields_are_sent() {
        let spec = ToolSpec {
            name: "read_file".into(),
            description: "Read a file".into(),
            parameters: json!({ "type": "object" }),
        };
        let messages = [Message::new(Role::System, "s"), user("hi")];
        let options = RequestOptions {
            max_tokens: Some(1000),
            user_max_tokens: Some(500),
            thinking: Thinking::High,
        };
        let body = anthropic_body("claude-opus-5-5", &messages, &[spec], &options, None);
        let mut fields: Vec<&str> = body
            .as_object()
            .unwrap()
            .keys()
            .map(String::as_str)
            .collect();
        fields.sort_unstable();
        assert_eq!(
            fields,
            [
                "max_tokens",
                "messages",
                "model",
                "output_config",
                "stream",
                "system",
                "thinking",
                "tools"
            ]
        );
        assert_eq!(body["model"], "claude-opus-5-5");
        assert_eq!(body["stream"], true);
        assert_eq!(body["thinking"], json!({ "type": "adaptive" }));
        assert_eq!(
            body["tools"],
            json!([{
                "name": "read_file",
                "description": "Read a file",
                "input_schema": { "type": "object" },
            }])
        );

        let plain = body_for(&[user("hi")], &RequestOptions::default());
        let mut fields: Vec<&str> = plain
            .as_object()
            .unwrap()
            .keys()
            .map(String::as_str)
            .collect();
        fields.sort_unstable();
        assert_eq!(
            fields,
            ["max_tokens", "messages", "model", "stream", "thinking"]
        );
    }

    #[test]
    fn tool_results_and_a_user_text_after_them_are_one_user_message() {
        let messages = [
            user("fix it"),
            Message::new(Role::Harness, "loaded claude-opus-5-5"),
            Message::assistant_with_tool_calls(
                "Reading both.",
                vec![call("c1", r#"{"path":"a"}"#), call("c2", "not json")],
            ),
            Message::tool_result("c1", "1: a"),
            Message::tool_result("c2", ""),
            // A turn stopped after its tool round: the next message is a user's.
            user("go on"),
        ];
        let body = body_for(&messages, &RequestOptions::default());
        assert_eq!(
            body["messages"],
            json!([
                { "role": "user", "content": [{ "type": "text", "text": "fix it" }] },
                { "role": "assistant", "content": [
                    { "type": "text", "text": "Reading both." },
                    { "type": "tool_use", "id": "c1", "name": "read_file", "input": { "path": "a" } },
                    { "type": "tool_use", "id": "c2", "name": "read_file", "input": {} },
                ] },
                { "role": "user", "content": [
                    { "type": "tool_result", "tool_use_id": "c1", "content": "1: a" },
                    { "type": "tool_result", "tool_use_id": "c2" },
                    { "type": "text", "text": "go on" },
                ] },
            ])
        );
    }

    #[test]
    fn two_user_texts_in_a_row_are_one_message_and_blank_text_is_dropped() {
        let messages = [
            // A turn that failed before any reply left its message behind.
            user("first try"),
            user("second try"),
            Message::assistant_with_tool_calls(" \n", vec![call("c1", "{}")]),
            Message::tool_result("c1", "ok"),
            Message::new(Role::Assistant, "   "),
            user(""),
            Message::new(Role::Assistant, "done"),
        ];
        let body = body_for(&messages, &RequestOptions::default());
        assert_eq!(
            body["messages"],
            json!([
                { "role": "user", "content": [
                    { "type": "text", "text": "first try" },
                    { "type": "text", "text": "second try" },
                ] },
                { "role": "assistant", "content": [
                    { "type": "tool_use", "id": "c1", "name": "read_file", "input": {} },
                ] },
                { "role": "user", "content": [
                    { "type": "tool_result", "tool_use_id": "c1", "content": "ok" },
                ] },
                { "role": "assistant", "content": [{ "type": "text", "text": "done" }] },
            ])
        );
    }

    #[test]
    fn thinking_levels_map_to_efforts() {
        for (thinking, effort) in [
            (Thinking::Default, None),
            (Thinking::Off, Some("low")),
            (Thinking::Low, Some("low")),
            (Thinking::Medium, Some("medium")),
            (Thinking::High, Some("high")),
        ] {
            let options = RequestOptions {
                thinking,
                ..RequestOptions::default()
            };
            let body = body_for(&[user("hi")], &options);
            let expected = effort.map(|effort| json!({ "effort": effort }));
            assert_eq!(body.get("output_config"), expected.as_ref(), "{thinking}");
            assert_eq!(
                body["thinking"],
                json!({ "type": "adaptive" }),
                "{thinking}"
            );
        }
    }

    #[test]
    fn the_reply_cap_is_the_users_else_the_default_within_the_model_and_the_window() {
        let cases = [
            // (user cap, room left in the window, model cap) -> max_tokens
            ((None, None, None), DEFAULT_MAX_TOKENS),
            ((None, Some(900_000), None), DEFAULT_MAX_TOKENS),
            ((None, Some(900_000), Some(32_000)), 32_000),
            ((Some(200_000), Some(900_000), None), MAX_OUTPUT_TOKENS),
            ((Some(200_000), Some(900_000), Some(100_000)), 100_000),
            ((Some(500), Some(500), Some(128_000)), 500),
            // The window is nearly full: its room wins.
            ((None, Some(3_000), Some(128_000)), 3_000),
        ];
        for ((user_max_tokens, max_tokens, model_cap), expected) in cases {
            let options = RequestOptions {
                max_tokens,
                user_max_tokens,
                thinking: Thinking::Default,
            };
            let body = anthropic_body("m", &[user("hi")], &[], &options, model_cap);
            assert_eq!(
                body["max_tokens"], expected,
                "{user_max_tokens:?} {max_tokens:?} {model_cap:?}"
            );
        }
    }

    /// Written from the documented event format: a thinking block, a text
    /// block, a tool call whose input arrives in two pieces, a ping, and the
    /// stop and usage.
    const STREAM: &str = concat!(
        "event: message_start\n",
        r#"data: {"type":"message_start","message":{"id":"msg_1","type":"message","role":"assistant","model":"claude-opus-5-5","content":[],"stop_reason":null,"usage":{"input_tokens":12,"cache_creation_input_tokens":2000,"cache_read_input_tokens":300,"output_tokens":1}}}"#,
        "\n\n",
        "event: content_block_start\n",
        r#"data: {"type":"content_block_start","index":0,"content_block":{"type":"thinking","thinking":"","signature":""}}"#,
        "\n\n",
        "event: content_block_delta\n",
        r#"data: {"type":"content_block_delta","index":0,"delta":{"type":"thinking_delta","thinking":"Read the file first."}}"#,
        "\n\n",
        "event: content_block_delta\n",
        r#"data: {"type":"content_block_delta","index":0,"delta":{"type":"signature_delta","signature":"EqQBCgIYAhIM"}}"#,
        "\n\n",
        "event: content_block_stop\n",
        r#"data: {"type":"content_block_stop","index":0}"#,
        "\n\n",
        "event: content_block_start\n",
        r#"data: {"type":"content_block_start","index":1,"content_block":{"type":"text","text":""}}"#,
        "\n\n",
        "event: content_block_delta\n",
        r#"data: {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":"Reading it. 👋"}}"#,
        "\n\n",
        "event: content_block_stop\n",
        r#"data: {"type":"content_block_stop","index":1}"#,
        "\n\n",
        "event: ping\n",
        r#"data: {"type":"ping"}"#,
        "\n\n",
        "event: content_block_start\n",
        r#"data: {"type":"content_block_start","index":2,"content_block":{"type":"tool_use","id":"toolu_01","name":"read_file","input":{}}}"#,
        "\n\n",
        "event: content_block_delta\n",
        r#"data: {"type":"content_block_delta","index":2,"delta":{"type":"input_json_delta","partial_json":"{\"path\": \"REA"}}"#,
        "\n\n",
        "event: content_block_delta\n",
        r#"data: {"type":"content_block_delta","index":2,"delta":{"type":"input_json_delta","partial_json":"DME.md\"}"}}"#,
        "\n\n",
        "event: content_block_stop\n",
        r#"data: {"type":"content_block_stop","index":2}"#,
        "\n\n",
        "event: message_delta\n",
        r#"data: {"type":"message_delta","delta":{"stop_reason":"tool_use","stop_sequence":null},"usage":{"output_tokens":87}}"#,
        "\n\n",
        "event: message_stop\n",
        r#"data: {"type":"message_stop"}"#,
        "\n\n",
    );

    /// Every delta of `stream`, or the first error.
    fn deltas(stream: &str) -> Result<Vec<ChatDelta>> {
        let mut events = EventStream::default();
        let mut out = Vec::new();
        for payload in SseParser::new().push(stream.as_bytes()) {
            out.extend(events.parse(&payload)?);
        }
        Ok(out)
    }

    #[test]
    fn a_streamed_reply_maps_to_deltas() {
        assert_eq!(
            deltas(STREAM).unwrap(),
            [
                ChatDelta::Reasoning("Read the file first.".into()),
                ChatDelta::Content("Reading it. 👋".into()),
                ChatDelta::ToolCall {
                    index: 0,
                    id: Some("toolu_01".into()),
                    name: Some("read_file".into()),
                    arguments: String::new(),
                },
                ChatDelta::ToolCall {
                    index: 0,
                    id: None,
                    name: None,
                    arguments: r#"{"path": "REA"#.into(),
                },
                ChatDelta::ToolCall {
                    index: 0,
                    id: None,
                    name: None,
                    arguments: r#"DME.md"}"#.into(),
                },
                ChatDelta::Done {
                    finish_reason: Some("tool_calls".into())
                },
                ChatDelta::Usage {
                    prompt_tokens: 12 + 2000 + 300,
                    completion_tokens: 87,
                },
            ]
        );
    }

    #[test]
    fn stop_reasons_take_the_agents_names() {
        for (reason, expected) in [
            ("end_turn", "stop"),
            ("tool_use", "tool_calls"),
            ("max_tokens", "length"),
            ("refusal", "refusal"),
            (
                "model_context_window_exceeded",
                "model_context_window_exceeded",
            ),
        ] {
            assert_eq!(finish_reason(reason), expected);
        }
    }

    fn stop_with(delta: &str) -> String {
        format!(
            "data: {{\"type\":\"message_delta\",\"delta\":{delta},\"usage\":{{\"output_tokens\":3}}}}\n\n\
             data: {{\"type\":\"message_stop\"}}\n\n"
        )
    }

    #[test]
    fn an_error_event_fails_the_stream() {
        let stream = concat!(
            r#"data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Hi"}}"#,
            "\n\n",
            r#"data: {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}"#,
            "\n\n",
        );
        let err = deltas(stream).unwrap_err();
        assert_eq!(
            err.to_string(),
            "Anthropic stream error: overloaded_error: Overloaded"
        );
    }

    #[test]
    fn a_refusal_is_done_and_then_an_error() {
        let mut events = EventStream::default();
        let mut out = Vec::new();
        let stream = stop_with(
            r#"{"stop_reason":"refusal","stop_details":{"type":"refusal","category":"cyber"}}"#,
        );
        for payload in SseParser::new().push(stream.as_bytes()) {
            out.extend(events.parse(&payload).unwrap());
        }
        assert_eq!(
            out[0],
            ChatDelta::Done {
                finish_reason: Some("refusal".into())
            }
        );
        assert!(events.stopped);
        assert_eq!(
            events.outcome().unwrap_err().to_string(),
            "Claude declined this request (cyber)"
        );
    }

    #[test]
    fn pause_turn_is_an_error() {
        let err = deltas(&stop_with(r#"{"stop_reason":"pause_turn"}"#)).unwrap_err();
        assert_eq!(err.to_string(), "pause_turn is not supported");
    }

    /// Shaped like `GET /v1/models`: a current model, a 4.5 one without
    /// adaptive thinking, one without effort, and two with no capabilities.
    const MODELS: &str = r#"{
      "data": [
        { "type": "model", "id": "claude-opus-5-5", "display_name": "Claude Opus 5.5",
          "created_at": "2026-09-01T00:00:00Z", "max_input_tokens": 1000000, "max_tokens": 128000,
          "capabilities": { "effort": { "supported": true, "low": { "supported": true } },
                            "thinking": { "supported": true, "types": {
                              "adaptive": { "supported": true }, "enabled": { "supported": false } } } } },
        { "type": "model", "id": "claude-sonnet-4-5-20250929", "max_input_tokens": 200000, "max_tokens": 64000,
          "capabilities": { "effort": { "supported": false },
                            "thinking": { "supported": true, "types": {
                              "adaptive": { "supported": false }, "enabled": { "supported": true } } } } },
        { "type": "model", "id": "claude-no-effort", "max_input_tokens": 200000,
          "capabilities": { "thinking": { "types": { "adaptive": { "supported": true } } } } },
        { "type": "model", "id": "claude-sonnet-5", "max_input_tokens": 1000000, "max_tokens": 32000 },
        { "type": "model", "id": "claude-haiku-4-5", "max_input_tokens": 200000, "max_tokens": 64000,
          "capabilities": null }
      ],
      "has_more": false
    }"#;

    #[test]
    fn only_models_with_adaptive_thinking_and_effort_are_listed() {
        let models = models_from(serde_json::from_str(MODELS).unwrap());
        let ids: Vec<&str> = models.iter().map(|m| m.id.as_str()).collect();
        assert_eq!(ids, ["claude-opus-5-5", "claude-sonnet-5"]);
        assert_eq!(
            models[0],
            ModelInfo {
                id: "claude-opus-5-5".into(),
                kind: "llm".into(),
                arch: Some("anthropic".into()),
                quantization: None,
                state: ModelState::Loaded,
                max_context_length: Some(1_000_000),
                loaded_context_length: Some(1_000_000),
                capabilities: vec!["tool_use".into()],
                provider: Provider::Anthropic,
                max_output_tokens: Some(128_000),
            }
        );
        assert_eq!(models[1].context_length(), Some(1_000_000));
    }

    #[test]
    fn the_environments_key_wins_over_the_saved_one() {
        let dir = TempDir::new("anthropic-resolve");
        let (mut file, _) = Credentials::load_from(dir.0.join("auth.json"));
        assert!(!Anthropic::resolve_from(None, &file).signed_in());

        file.set(ANTHROPIC, "sk-ant-saved-1111");
        let saved = Anthropic::resolve_from(None, &file);
        assert_eq!(saved.key_tail().as_deref(), Some("1111"));
        let blank_env = Anthropic::resolve_from(Some("  "), &file);
        assert_eq!(blank_env.key_tail().as_deref(), Some("1111"));
        let env = Anthropic::resolve_from(Some("sk-ant-env-2222\n"), &file);
        assert_eq!(env.key_tail().as_deref(), Some("2222"));
    }

    #[test]
    fn keys_can_be_set_and_cleared_and_are_never_shown() {
        let anthropic = Anthropic::new();
        assert!(!anthropic.signed_in());
        assert_eq!(anthropic.key_tail(), None);
        assert!(format!("{anthropic:?}").contains("key: unset"));

        anthropic.set_key(Some(format!("  {KEY}\r\n")));
        assert!(anthropic.signed_in());
        assert_eq!(anthropic.key_tail().as_deref(), Some("7f3a"));
        let shown = format!("{anthropic:?}");
        assert!(shown.contains("key: set"), "{shown}");
        assert!(!shown.contains("secret"), "{shown}");

        anthropic.set_key(Some(" ".into()));
        assert!(!anthropic.signed_in(), "a blank key is none");
        anthropic.set_key(Some("ab".into()));
        assert_eq!(anthropic.key_tail().as_deref(), Some("ab"));
        anthropic.set_key(None);
        assert!(!anthropic.signed_in());
    }

    #[tokio::test]
    async fn without_a_key_nothing_is_listed_and_nothing_can_be_used() {
        let anthropic = Anthropic::with_base_url("http://127.0.0.1:9");
        assert!(anthropic.list_models().await.unwrap().is_empty());
        let err = anthropic.load_model("claude-opus-5-5").await.unwrap_err();
        assert_eq!(err.to_string(), "not signed in to Anthropic: /login");
        let (tx, _rx) = mpsc::channel(1);
        let options = RequestOptions::default();
        let err = anthropic
            .chat("claude-opus-5-5", &[user("hi")], &[], &options, tx)
            .await
            .unwrap_err();
        assert_eq!(err.to_string(), "not signed in to Anthropic: /login");
    }

    /// Answers one HTTP request with `status`, `headers` and `body`, then
    /// closes; returns the base URL and the request as it arrived.
    fn serve_once(
        status: &'static str,
        headers: &'static str,
        body: String,
    ) -> (String, thread::JoinHandle<String>) {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        let server = thread::spawn(move || {
            let (mut socket, _) = listener.accept().unwrap();
            let mut request = Vec::new();
            let mut buf = [0; 4096];
            // Read the head, then as much body as it announces.
            loop {
                let n = socket.read(&mut buf).unwrap();
                request.extend_from_slice(&buf[..n]);
                let text = String::from_utf8_lossy(&request).to_lowercase();
                if let Some(end) = text.find("\r\n\r\n") {
                    let length = text
                        .lines()
                        .find_map(|line| line.strip_prefix("content-length:"))
                        .map_or(0, |n| n.trim().parse::<usize>().unwrap());
                    if request.len() >= end + 4 + length {
                        break;
                    }
                }
                if n == 0 {
                    break;
                }
            }
            let response = format!(
                "HTTP/1.1 {status}\r\ncontent-length: {}\r\nconnection: close\r\n{headers}\r\n{body}",
                body.len()
            );
            socket.write_all(response.as_bytes()).unwrap();
            String::from_utf8(request).unwrap()
        });
        (url, server)
    }

    fn signed_in_at(url: &str) -> Anthropic {
        let anthropic = Anthropic::with_base_url(url);
        anthropic.set_key(Some(KEY.into()));
        anthropic
    }

    /// Runs `chat` against `anthropic`; returns the result and every delta.
    async fn chat(anthropic: &Anthropic) -> (Result<()>, Vec<ChatDelta>) {
        let (tx, mut rx) = mpsc::channel(64);
        let options = RequestOptions::default();
        let result = anthropic
            .chat("claude-opus-5-5", &[user("hi")], &[], &options, tx)
            .await;
        let mut deltas = Vec::new();
        while let Ok(delta) = rx.try_recv() {
            deltas.push(delta);
        }
        (result, deltas)
    }

    #[tokio::test]
    async fn a_chat_sends_the_headers_and_streams_the_reply() {
        let (url, server) = serve_once(
            "200 OK",
            "content-type: text/event-stream\r\n",
            STREAM.into(),
        );
        let expected = deltas(STREAM).unwrap();
        let (result, sent) = chat(&signed_in_at(&url)).await;
        result.unwrap();
        assert_eq!(sent, expected);

        let request = server.join().unwrap();
        assert!(request.starts_with("POST /v1/messages "), "{request}");
        let head = request.to_lowercase();
        assert!(head.contains(&format!("x-api-key: {}", KEY.to_lowercase())));
        assert!(head.contains("anthropic-version: 2026-10-21"));
        let body: Value = serde_json::from_str(request.split("\r\n\r\n").nth(1).unwrap()).unwrap();
        assert_eq!(body["max_tokens"], DEFAULT_MAX_TOKENS);
    }

    #[tokio::test]
    async fn a_refused_chat_fails_after_its_done() {
        let stream = stop_with(r#"{"stop_reason":"refusal","stop_details":{"category":"cyber"}}"#);
        let (url, _server) = serve_once("200 OK", "", stream);
        let (result, deltas) = chat(&signed_in_at(&url)).await;
        assert_eq!(
            result.unwrap_err().to_string(),
            "Claude declined this request (cyber)"
        );
        assert_eq!(
            deltas,
            [
                ChatDelta::Done {
                    finish_reason: Some("refusal".into())
                },
                ChatDelta::Usage {
                    prompt_tokens: 0,
                    completion_tokens: 3
                },
            ]
        );
    }

    #[tokio::test]
    async fn api_errors_carry_the_apis_message_and_never_the_key() {
        let body = json!({
            "type": "error",
            "error": { "type": "rate_limit_error", "message": "Number of request tokens has exceeded your rate limit." },
            "request_id": "req_1",
        });
        let (url, _server) = serve_once(
            "429 Too Many Requests",
            "retry-after: 30\r\n",
            body.to_string(),
        );
        let (result, deltas) = chat(&signed_in_at(&url)).await;
        let err = format!("{:#}", result.unwrap_err());
        assert_eq!(
            err,
            "POST /v1/messages returned 429 Too Many Requests: Number of request tokens has \
             exceeded your rate limit. (retry after 30s)"
        );
        assert!(deltas.is_empty());

        let body = json!({ "type": "error", "error": { "type": "authentication_error", "message": "invalid x-api-key" } });
        let (url, _server) = serve_once("401 Unauthorized", "", body.to_string());
        let err = format!("{:#}", signed_in_at(&url).list_models().await.unwrap_err());
        assert_eq!(
            err,
            "GET /v1/models returned 401 Unauthorized: invalid x-api-key"
        );
        assert!(!err.contains("secret"));
    }

    #[tokio::test]
    async fn a_listing_is_remembered_for_each_models_output_cap() {
        let (url, server) = serve_once(
            "200 OK",
            "content-type: application/json\r\n",
            MODELS.into(),
        );
        let anthropic = signed_in_at(&url);
        let models = anthropic.list_models().await.unwrap();
        assert_eq!(models.len(), 2);
        let request = server.join().unwrap();
        assert!(
            request.starts_with("GET /v1/models?limit=1000 "),
            "{request}"
        );
        // Loading is a lookup now; no second request is made.
        let loaded = anthropic.load_model("claude-sonnet-5").await.unwrap();
        assert_eq!(loaded.max_output_tokens, Some(32_000));

        // The cap reaches the next request's body.
        let (url, server) = serve_once("200 OK", "", stop_with(r#"{"stop_reason":"end_turn"}"#));
        let anthropic = Anthropic {
            base_url: url,
            ..anthropic
        };
        let (tx, _rx) = mpsc::channel(64);
        anthropic
            .chat(
                "claude-sonnet-5",
                &[user("hi")],
                &[],
                &RequestOptions::default(),
                tx,
            )
            .await
            .unwrap();
        let request = server.join().unwrap();
        let body: Value = serde_json::from_str(request.split("\r\n\r\n").nth(1).unwrap()).unwrap();
        assert_eq!(body["max_tokens"], 32_000);
    }
}
