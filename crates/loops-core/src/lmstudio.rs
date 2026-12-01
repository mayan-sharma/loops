//! Control of a local LM Studio install: start its server, list models, load
//! one, and chat with it.
//!
//! Two channels are used. The `lms` CLI performs actions (start, load, unload)
//! because it blocks until they finish and reports failure by exit code. The
//! server's REST API (`GET /api/v0/models`) reports state, because it is
//! structured and cheap to poll. Chat goes through the OpenAI-compatible
//! `POST /v1/chat/completions` (see [`crate::chat`]).
//!
//! A server at `$LOOPS_BASE_URL` need not be LM Studio. One that speaks only
//! the OpenAI-compatible API (vLLM, for instance) has no `/api/v0/models`, so
//! its models are listed from `GET /v1/models` instead and all count as loaded.

use std::{
    process::Stdio,
    time::{Duration, Instant},
};

use anyhow::{Context, Result, anyhow, bail};
use serde::Deserialize;
use tokio::{process::Command, sync::mpsc};

use crate::{
    Message,
    backend::{BoxFuture, ModelBackend, Provider},
    chat::{ChatDelta, RequestOptions, SseParser, parse_chunk, request_body},
    tools::ToolSpec,
};

/// Where `lms server start` listens unless configured otherwise.
pub const DEFAULT_BASE_URL: &str = "http://localhost:1234";
/// Environment variable that overrides [`DEFAULT_BASE_URL`], for a server on
/// another machine (e.g. `http://host.docker.internal:1234` in a container).
pub const BASE_URL_ENV: &str = "LOOPS_BASE_URL";

/// The server address to use: `flag` if given, else `env` (the value of
/// [`BASE_URL_ENV`]), else [`DEFAULT_BASE_URL`]. Blank values count as unset.
pub fn resolve_base_url(flag: Option<&str>, env: Option<&str>) -> String {
    [flag, env]
        .into_iter()
        .flatten()
        .map(str::trim)
        .find(|url| !url.is_empty())
        .unwrap_or(DEFAULT_BASE_URL)
        .to_owned()
}

/// Delay between readiness checks while the server starts.
const POLL_INTERVAL: Duration = Duration::from_millis(250);
/// How long to wait for the server to start and then answer.
const START_TIMEOUT: Duration = Duration::from_secs(15);
/// Cap on a single REST call, so a wedged server cannot hang the caller.
pub const HTTP_TIMEOUT: Duration = Duration::from_secs(10);
/// How much `lms` output to keep in an error message.
const ERROR_TAIL_LINES: usize = 20;

/// What kind of server a listing came from, as far as it can be told.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ServerKind {
    /// Answers LM Studio's own `GET /api/v0/models`.
    LmStudio,
    /// An OpenAI-compatible server that also answers Ollama's `GET /api/ps`
    /// (found out by [`crate::remote`], not here).
    Ollama,
    /// An OpenAI-compatible server whose models are `owned_by` vLLM.
    Vllm,
    /// Any other OpenAI-compatible server.
    OpenAi,
}

impl std::fmt::Display for ServerKind {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(match self {
            ServerKind::LmStudio => "LM Studio",
            ServerKind::Ollama => "Ollama",
            ServerKind::Vllm => "vLLM",
            ServerKind::OpenAi => "OpenAI-compatible",
        })
    }
}

/// Whether a model is in memory and ready to answer.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Deserialize)]
pub enum ModelState {
    /// In memory and ready.
    #[serde(rename = "loaded")]
    Loaded,
    /// On disk only. Any state string other than `loaded` maps here, since only
    /// `loaded` means the model can be used.
    #[default]
    #[serde(rename = "not-loaded", other)]
    NotLoaded,
}

/// One entry of `GET /api/v0/models`. Fields the harness does not use are ignored.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ModelInfo {
    /// Model key, e.g. `qwen/qwen3.5-9b`. Passed to `lms load`.
    pub id: String,
    /// `llm`, `vlm` or `embeddings` (the API's `type` field).
    #[serde(rename = "type", default)]
    pub kind: String,
    /// Architecture family, e.g. `qwen35`.
    pub arch: Option<String>,
    /// Quantization, e.g. `Q6_K`.
    pub quantization: Option<String>,
    /// Loaded or not.
    #[serde(default)]
    pub state: ModelState,
    /// Largest context window the model supports, in tokens.
    pub max_context_length: Option<u64>,
    /// Context window the model was loaded with, in tokens; usually smaller
    /// than `max_context_length`. Only loaded models report it.
    #[serde(default)]
    pub loaded_context_length: Option<u64>,
    /// Extra abilities such as `tool_use`.
    #[serde(default)]
    pub capabilities: Vec<String>,
    /// Who serves the model. Set by the code that lists it, never read from
    /// the wire, so LM Studio's entries are always [`Provider::LmStudio`].
    #[serde(default, skip_deserializing)]
    pub provider: Provider,
    /// Most tokens one reply may use, when the provider says (Anthropic does;
    /// LM Studio does not).
    #[serde(default)]
    pub max_output_tokens: Option<u64>,
}

impl ModelInfo {
    /// True for models that can chat (everything except embedding models).
    pub fn is_chat(&self) -> bool {
        self.kind != "embeddings"
    }

    /// The context window the model actually has: the loaded length when it
    /// is loaded, else the largest it supports.
    pub fn context_length(&self) -> Option<u64> {
        self.loaded_context_length.or(self.max_context_length)
    }
}

/// Body of `GET /api/v0/models`.
#[derive(Debug, Deserialize)]
struct ModelList {
    data: Vec<ModelInfo>,
}

impl ModelList {
    /// Chat-capable models, in API order.
    fn into_chat_models(self) -> Vec<ModelInfo> {
        self.data.into_iter().filter(ModelInfo::is_chat).collect()
    }
}

/// Body of `GET /v1/models`, the listing every OpenAI-compatible server has.
#[derive(Debug, Deserialize)]
struct OpenAiModelList {
    data: Vec<OpenAiModel>,
}

/// One entry of `GET /v1/models`. Only the id is standard.
#[derive(Debug, Deserialize)]
struct OpenAiModel {
    id: String,
    /// The context window in tokens. A vLLM extension; other servers omit it.
    max_model_len: Option<u64>,
    /// Who serves it: `vllm` on vLLM.
    owned_by: Option<String>,
}

impl OpenAiModelList {
    /// vLLM if any entry says so, else some OpenAI-compatible server.
    fn kind(&self) -> ServerKind {
        let vllm = |model: &OpenAiModel| model.owned_by.as_deref() == Some("vllm");
        if self.data.iter().any(vllm) {
            ServerKind::Vllm
        } else {
            ServerKind::OpenAi
        }
    }
}

impl From<OpenAiModelList> for ModelList {
    /// A server with only this listing serves what it lists, so every entry
    /// is loaded, and its window is the one it runs with.
    fn from(list: OpenAiModelList) -> Self {
        let data = list
            .data
            .into_iter()
            .map(|model| ModelInfo {
                id: model.id,
                kind: "llm".to_owned(),
                arch: None,
                quantization: None,
                state: ModelState::Loaded,
                max_context_length: model.max_model_len,
                loaded_context_length: model.max_model_len,
                capabilities: Vec::new(),
                provider: Provider::default(),
                max_output_tokens: None,
            })
            .collect();
        Self { data }
    }
}

/// Client for one LM Studio server plus the `lms` CLI on PATH.
#[derive(Debug, Clone)]
pub struct LmStudio {
    base_url: String,
    http: reqwest::Client,
}

impl Default for LmStudio {
    fn default() -> Self {
        Self::new(DEFAULT_BASE_URL)
    }
}

impl LmStudio {
    /// Creates a client for the server at `base_url` (e.g. `http://localhost:1234`).
    pub fn new(base_url: impl Into<String>) -> Self {
        let base_url = base_url.into().trim_end_matches('/').to_owned();
        Self {
            base_url,
            http: reqwest::Client::new(),
        }
    }

    /// The server's root URL, without a trailing slash.
    pub fn base_url(&self) -> &str {
        &self.base_url
    }

    /// Creates a client for `flag`, else `$LOOPS_BASE_URL`, else the default
    /// address (see [`resolve_base_url`]).
    pub fn from_env(flag: Option<&str>) -> Self {
        let env = std::env::var(BASE_URL_ENV).ok();
        Self::new(resolve_base_url(flag, env.as_deref()))
    }

    /// Makes sure the server answers, running `lms server start` if it does not.
    /// A server at another address than the default is not started: `lms`
    /// would start a local one, not that one, so its error is returned as is.
    pub async fn ensure_server(&self) -> Result<()> {
        let reachable = self.fetch_models().await;
        if reachable.is_ok() {
            return Ok(());
        }
        if self.base_url != DEFAULT_BASE_URL {
            return reachable.map(drop);
        }

        // Output is discarded rather than piped: `lms server start` may leave a
        // background process holding inherited pipe handles, and reading them
        // to EOF would then never finish.
        let start = Command::new("lms")
            .args(["server", "start"])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .kill_on_drop(true)
            .status();
        let status = tokio::time::timeout(START_TIMEOUT, start)
            .await
            .map_err(|_| anyhow!("`lms server start` did not finish within {START_TIMEOUT:?}"))?
            .map_err(|err| spawn_error(err, "server start"))?;
        if !status.success() {
            bail!("`lms server start` failed ({status})");
        }

        let deadline = Instant::now() + START_TIMEOUT;
        loop {
            match self.fetch_models().await {
                Ok(_) => return Ok(()),
                Err(err) if Instant::now() >= deadline => {
                    return Err(err.context(format!(
                        "LM Studio server at {} did not answer within {START_TIMEOUT:?}",
                        self.base_url
                    )));
                }
                Err(_) => tokio::time::sleep(POLL_INTERVAL).await,
            }
        }
    }

    /// Chat-capable models (embedding models removed), in the order the API returns.
    pub async fn list_models(&self) -> Result<Vec<ModelInfo>> {
        Ok(self.list_models_with_kind().await?.1)
    }

    /// [`Self::list_models`], plus what kind of server answered.
    pub async fn list_models_with_kind(&self) -> Result<(ServerKind, Vec<ModelInfo>)> {
        let (kind, list) = self.fetch_models().await?;
        Ok((kind, list.into_chat_models()))
    }

    /// The first chat model reported as loaded, if any.
    pub async fn loaded_model(&self) -> Result<Option<ModelInfo>> {
        Ok(self
            .list_models()
            .await?
            .into_iter()
            .find(|m| m.state == ModelState::Loaded))
    }

    /// Loads `id` with `lms load` and returns its entry once the server reports it loaded.
    pub async fn load_model(&self, id: &str) -> Result<ModelInfo> {
        run_lms(&["load", id, "-y"]).await?;
        let model = self
            .list_models()
            .await?
            .into_iter()
            .find(|m| m.id == id)
            .ok_or_else(|| {
                anyhow!("`lms load {id}` succeeded but the server does not list {id}")
            })?;
        if model.state != ModelState::Loaded {
            bail!("`lms load {id}` succeeded but the server reports {id} as not loaded");
        }
        Ok(model)
    }

    /// Unloads `id` with `lms unload` and checks the server no longer reports it loaded.
    pub async fn unload_model(&self, id: &str) -> Result<()> {
        run_lms(&["unload", id]).await?;
        let still_loaded = self
            .list_models()
            .await?
            .iter()
            .any(|m| m.id == id && m.state == ModelState::Loaded);
        if still_loaded {
            bail!("`lms unload {id}` succeeded but the server still reports {id} as loaded");
        }
        Ok(())
    }

    /// Unloads every model with `lms unload --all`.
    pub async fn unload_all(&self) -> Result<()> {
        run_lms(&["unload", "--all"]).await.map(drop)
    }

    /// Streams a reply from `model` into `sink`. One `Done` is sent; a `Usage`
    /// may follow it, since the server reports usage after the reply ends.
    /// `tools` are offered to the model; pass `&[]` for plain chat. `options`
    /// caps the reply and sets how much the model thinks.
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
        let url = format!("{}/v1/chat/completions", self.base_url);
        let body = request_body(model, messages, tools, options);
        let mut response = self
            .http
            .post(&url)
            .json(&body)
            .send()
            .await
            .with_context(|| format!("POST {url}"))?;
        let status = response.status();
        if !status.is_success() {
            let text = response.text().await.unwrap_or_default();
            bail!("POST {url} returned {status}: {}", text.trim());
        }

        let mut parser = SseParser::new();
        let mut done = false;
        while let Some(bytes) = response
            .chunk()
            .await
            .with_context(|| format!("reading the reply from {url}"))?
        {
            for payload in parser.push(&bytes) {
                let last = payload.trim() == "[DONE]";
                for delta in parse_chunk(&payload)? {
                    // The `finish_reason` chunk and `[DONE]` both say done;
                    // only the first is passed on. Reading goes on after it,
                    // because the usage chunk comes between the two.
                    if matches!(delta, ChatDelta::Done { .. }) {
                        if done {
                            continue;
                        }
                        done = true;
                    }
                    if sink.send(delta).await.is_err() {
                        // Nobody is listening any more.
                        return Ok(());
                    }
                }
                if last {
                    return Ok(());
                }
            }
        }
        if !done {
            bail!("the reply from {url} ended before it said it was done");
        }
        Ok(())
    }

    /// One call to the models endpoint, all entries included. A server
    /// without LM Studio's endpoint (404) is asked for `GET /v1/models`.
    async fn fetch_models(&self) -> Result<(ServerKind, ModelList)> {
        let url = format!("{}/api/v0/models", self.base_url);
        let response = self
            .http
            .get(&url)
            .timeout(HTTP_TIMEOUT)
            .send()
            .await
            .with_context(|| format!("GET {url}"))?;
        if response.status() == reqwest::StatusCode::NOT_FOUND {
            return self.fetch_openai_models().await;
        }
        let list = response
            .error_for_status()
            .with_context(|| format!("GET {url}"))?
            .json::<ModelList>()
            .await
            .with_context(|| format!("unexpected response from {url}"))?;
        Ok((ServerKind::LmStudio, list))
    }

    /// The models of a server that has only the OpenAI-compatible listing.
    async fn fetch_openai_models(&self) -> Result<(ServerKind, ModelList)> {
        let url = format!("{}/v1/models", self.base_url);
        let list = self
            .http
            .get(&url)
            .timeout(HTTP_TIMEOUT)
            .send()
            .await
            .and_then(reqwest::Response::error_for_status)
            .with_context(|| format!("GET {url}"))?
            .json::<OpenAiModelList>()
            .await
            .with_context(|| format!("unexpected response from {url}"))?;
        Ok((list.kind(), list.into()))
    }
}

impl ModelBackend for LmStudio {
    fn start(&self) -> BoxFuture<'_, Result<Option<ModelInfo>>> {
        Box::pin(async move {
            self.ensure_server().await?;
            self.loaded_model().await
        })
    }

    fn list_models(&self) -> BoxFuture<'_, Result<Vec<ModelInfo>>> {
        Box::pin(LmStudio::list_models(self))
    }

    fn load_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<ModelInfo>> {
        Box::pin(LmStudio::load_model(self, id))
    }

    fn unload_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<()>> {
        Box::pin(LmStudio::unload_model(self, id))
    }

    fn chat<'a>(
        &'a self,
        model: &'a str,
        messages: &'a [Message],
        tools: &'a [ToolSpec],
        options: &'a RequestOptions,
        sink: mpsc::Sender<ChatDelta>,
    ) -> BoxFuture<'a, Result<()>> {
        Box::pin(LmStudio::chat(self, model, messages, tools, options, sink))
    }
}

/// Runs `lms <args>` to completion. On failure the error carries the tail of its output.
async fn run_lms(args: &[&str]) -> Result<String> {
    let command = args.join(" ");
    let output = Command::new("lms")
        .args(args)
        .stdin(Stdio::null())
        .kill_on_drop(true)
        .output()
        .await
        .map_err(|err| spawn_error(err, &command))?;

    let combined = format!(
        "{}\n{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
    if !output.status.success() {
        bail!(
            "`lms {command}` failed ({}):\n{}",
            output.status,
            tail(&combined, ERROR_TAIL_LINES)
        );
    }
    Ok(combined)
}

/// Turns a failure to launch `lms` into a message that says what to do.
fn spawn_error(err: std::io::Error, command: &str) -> anyhow::Error {
    if err.kind() == std::io::ErrorKind::NotFound {
        anyhow!("`lms` not found on PATH; install LM Studio and run its `lms bootstrap`")
    } else {
        anyhow!(err).context(format!("could not run `lms {command}`"))
    }
}

/// The last `n` non-empty lines of `text`. Progress bars redraw with `\r`, so
/// that counts as a line break too.
fn tail(text: &str, n: usize) -> String {
    let lines: Vec<&str> = text
        .split(['\r', '\n'])
        .map(str::trim_end)
        .filter(|line| !line.trim().is_empty())
        .collect();
    lines[lines.len().saturating_sub(n)..].join("\n")
}
