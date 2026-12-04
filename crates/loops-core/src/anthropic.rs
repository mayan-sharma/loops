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
/// out; tool results become `tool_result` blocks of a user message, with any
/// images the tool returned as `image` blocks inside them. Blank text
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
                if !message.images.is_empty() {
                    // What the tool saw (a screenshot) rides with what it said.
                    let mut parts: Vec<Value> = text_block(&message.content).into_iter().collect();
                    parts.extend(message.images.iter().map(|image| {
                        json!({
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": image.media_type,
                                "data": image.data,
                            },
                        })
                    }));
                    block["content"] = json!(parts);
                } else if !message.content.trim().is_empty() {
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
