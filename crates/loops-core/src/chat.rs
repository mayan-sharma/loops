//! Streaming chat over the OpenAI-compatible `/v1/chat/completions` endpoint.
//!
//! The response is server-sent events: `data: {json}` lines separated by blank
//! lines, ending with `data: [DONE]`. [`SseParser`] turns raw bytes into those
//! `data` payloads, and [`parse_chunk`] turns one payload into [`ChatDelta`]s.
//! Tool calls stream in fragments; [`ToolCallAssembler`] puts them back together.

use std::sync::atomic::{AtomicU64, Ordering};

use anyhow::{Context, Result, bail};
use serde::Deserialize;
use serde_json::{Value, json};

use crate::{Image, Message, Role, ToolCall, tools::ToolSpec};

/// One piece of a streamed reply.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ChatDelta {
    /// More answer text.
    Content(String),
    /// More of the model's thinking (LM Studio's `delta.reasoning_content`).
    Reasoning(String),
    /// A fragment of a tool call (one entry of `delta.tool_calls`). The first
    /// fragment of a call carries its `id` and `name`; `arguments` is a piece of
    /// the JSON string, possibly all of it. Feed these to a [`ToolCallAssembler`].
    ToolCall {
        /// Which call of this reply the fragment belongs to.
        index: usize,
        /// The call's id, on its first fragment.
        id: Option<String>,
        /// The tool's name, on its first fragment.
        name: Option<String>,
        /// More of the arguments JSON (may be empty).
        arguments: String,
    },
    /// The reply is complete. `finish_reason` is e.g. `stop`, `length` or
    /// `tool_calls`, or
    /// `None` when only the closing `[DONE]` said so.
    Done {
        /// Why generation stopped, as the server reported it.
        finish_reason: Option<String>,
    },
    /// Tokens the request used, as the server counted them. Sent once, after
    /// `Done`, since the request asks for usage (see [`request_body`]).
    Usage {
        /// Everything the model read: system prompt, tools, the conversation.
        prompt_tokens: u64,
        /// What it wrote, thinking included.
        completion_tokens: u64,
    },
}

/// Splits a byte stream of server-sent events into `data:` payloads.
///
/// Each `data:` line is returned as one payload. That is all the chat endpoint
/// sends (one JSON object per line); multi-line events, `event:` and `id:`
/// fields, and `:` comments are not needed and are skipped.
#[derive(Debug, Default)]
pub struct SseParser {
    /// Bytes after the last complete line, kept until the rest arrives.
    pending: Vec<u8>,
}

impl SseParser {
    /// Creates a parser with nothing buffered.
    pub fn new() -> Self {
        Self::default()
    }

    /// Feeds the next bytes and returns every payload whose line is now complete.
    ///
    /// Lines may end in `\n` or `\r\n`. Lines are decoded only once complete, so
    /// a multi-byte character split across two calls is not mangled.
    pub fn push(&mut self, bytes: &[u8]) -> Vec<String> {
        self.pending.extend_from_slice(bytes);
        let Some(last_newline) = self.pending.iter().rposition(|&b| b == b'\n') else {
            return Vec::new();
        };
        let rest = self.pending.split_off(last_newline + 1);
        let complete = std::mem::replace(&mut self.pending, rest);

        complete
            .split(|&b| b == b'\n')
            .filter_map(|line| {
                let line = line.strip_suffix(b"\r").unwrap_or(line);
                let data = line.strip_prefix(b"data:")?;
                let data = data.strip_prefix(b" ").unwrap_or(data);
                Some(String::from_utf8_lossy(data).into_owned())
            })
            .collect()
    }
}

/// One `data:` JSON object. Fields the harness does not use are ignored.
#[derive(Debug, Deserialize)]
struct Chunk {
    /// Empty on the trailing usage-only chunk.
    #[serde(default)]
    choices: Vec<Choice>,
    /// Set instead of `choices` when the server fails mid-stream.
    error: Option<Value>,
    /// Token counts; only on the usage chunk.
    usage: Option<UsageCounts>,
}

/// The `usage` object of a chunk.
#[derive(Debug, Deserialize)]
struct UsageCounts {
    prompt_tokens: u64,
    completion_tokens: u64,
}

/// One entry of `choices`; the endpoint sends exactly one per chunk.
#[derive(Debug, Deserialize)]
struct Choice {
    #[serde(default)]
    delta: Delta,
    finish_reason: Option<String>,
}

/// New text in a chunk. Any field may be absent.
#[derive(Debug, Default, Deserialize)]
struct Delta {
    content: Option<String>,
    reasoning_content: Option<String>,
    /// The same thinking under the name newer vLLM servers use.
    reasoning: Option<String>,
    #[serde(default)]
    tool_calls: Vec<ToolCallFragment>,
}

/// One entry of `delta.tool_calls`.
#[derive(Debug, Deserialize)]
struct ToolCallFragment {
    #[serde(default)]
    index: usize,
    id: Option<String>,
    #[serde(default)]
    function: FunctionFragment,
}

/// The `function` part of a tool call fragment.
#[derive(Debug, Default, Deserialize)]
struct FunctionFragment {
    name: Option<String>,
    arguments: Option<String>,
}

/// Turns one `data:` payload into deltas, in the order reasoning, content,
/// tool calls, done, usage.
///
/// `[DONE]` becomes `Done { finish_reason: None }`; a chunk with a
/// `finish_reason` becomes `Done` with it. Both usually arrive, so callers keep
/// only the first `Done`. A `usage` object becomes `Usage`. Empty strings
/// yield nothing.
pub fn parse_chunk(payload: &str) -> Result<Vec<ChatDelta>> {
    if payload.trim() == "[DONE]" {
        return Ok(vec![ChatDelta::Done {
            finish_reason: None,
        }]);
    }
    let chunk: Chunk =
        serde_json::from_str(payload).with_context(|| format!("bad stream chunk: {payload}"))?;
    if let Some(error) = chunk.error {
        bail!("server error mid-stream: {error}");
    }

    let mut deltas = Vec::new();
    for choice in chunk.choices {
        let non_empty = |s: &String| !s.is_empty();
        let reasoning = choice.delta.reasoning_content.filter(non_empty);
        if let Some(text) = reasoning.or(choice.delta.reasoning.filter(non_empty)) {
            deltas.push(ChatDelta::Reasoning(text));
        }
        if let Some(text) = choice.delta.content.filter(non_empty) {
            deltas.push(ChatDelta::Content(text));
        }
        for call in choice.delta.tool_calls {
            deltas.push(ChatDelta::ToolCall {
                index: call.index,
                id: call.id.filter(non_empty),
                name: call.function.name.filter(non_empty),
                arguments: call.function.arguments.unwrap_or_default(),
            });
        }
        if let Some(finish_reason) = choice.finish_reason {
            deltas.push(ChatDelta::Done {
                finish_reason: Some(finish_reason),
            });
        }
    }
    if let Some(usage) = chunk.usage {
        deltas.push(ChatDelta::Usage {
            prompt_tokens: usage.prompt_tokens,
            completion_tokens: usage.completion_tokens,
        });
    }
    Ok(deltas)
}

/// Puts streamed [`ChatDelta::ToolCall`] fragments back together, by index.
#[derive(Debug, Default)]
pub struct ToolCallAssembler {
    calls: Vec<ToolCall>,
}

impl ToolCallAssembler {
    /// Adds one fragment: `id` and `name` are set when present, `arguments` is appended.
    pub fn push(
        &mut self,
        index: usize,
        id: Option<String>,
        name: Option<String>,
        arguments: &str,
    ) {
        if self.calls.len() <= index {
            self.calls.resize_with(index + 1, ToolCall::default);
        }
        let call = &mut self.calls[index];
        if let Some(id) = id {
            call.id = id;
        }
        if let Some(name) = name {
            call.name = name;
        }
        call.arguments.push_str(arguments);
    }

    /// The complete calls, in index order. Indexes that never got a name are
    /// dropped, and a call without an id gets a made-up unique one.
    pub fn finish(self) -> Vec<ToolCall> {
        static NEXT_ID: AtomicU64 = AtomicU64::new(0);
        self.calls
            .into_iter()
            .filter(|call| !call.name.is_empty())
            .map(|mut call| {
                if call.id.is_empty() {
                    call.id = format!("loops_call_{}", NEXT_ID.fetch_add(1, Ordering::Relaxed));
                }
                call
            })
            .collect()
    }
}

/// The `messages` array of a chat request. [`Role::Harness`] lines are left out;
/// an assistant message with tool calls and a tool result take the shapes the
/// OpenAI API expects.
///
/// A tool message carries text only there, so the images of a tool result
/// (a screenshot) follow as a user message. It comes after the last result
/// of the round, since tool results must directly follow the call they answer.
pub fn to_openai_messages(messages: &[Message]) -> Value {
    let mut sent = Vec::new();
    // Images of the tool results written since the last other message.
    let mut seen: Vec<&Image> = Vec::new();
    for m in messages {
        if m.role == Role::Harness {
            continue;
        }
        if m.role != Role::Tool && !seen.is_empty() {
            sent.push(images_message(&std::mem::take(&mut seen)));
        }
        let role = match m.role {
            Role::User => "user",
            Role::Assistant if !m.tool_calls.is_empty() => {
                sent.push(tool_request(m));
                continue;
            }
            Role::Assistant => "assistant",
            Role::System => "system",
            Role::Tool => {
                sent.push(json!({
                    "role": "tool",
                    "tool_call_id": m.tool_call_id,
                    "content": m.content,
                }));
                seen.extend(&m.images);
                continue;
            }
            Role::Harness => continue,
        };
        sent.push(json!({ "role": role, "content": m.content }));
    }
    if !seen.is_empty() {
        sent.push(images_message(&seen));
    }
    Value::Array(sent)
}

/// The user message that shows the model `images` its tool calls returned.
fn images_message(images: &[&Image]) -> Value {
    let label = match images.len() {
        1 => "The image the tool call above returned:",
        _ => "The images the tool calls above returned, in order:",
    };
    let mut parts = vec![json!({ "type": "text", "text": label })];
    parts.extend(images.iter().map(|image| {
        let url = format!("data:{};base64,{}", image.media_type, image.data);
        json!({ "type": "image_url", "image_url": { "url": url } })
    }));
    json!({ "role": "user", "content": parts })
}

/// An assistant message that asks for tools. Empty text is sent as `null`.
fn tool_request(message: &Message) -> Value {
    let calls: Vec<Value> = message
        .tool_calls
        .iter()
        .map(|call| {
            json!({
                "id": call.id,
                "type": "function",
                "function": { "name": call.name, "arguments": call.arguments },
            })
        })
        .collect();
    let content = (!message.content.is_empty()).then_some(&message.content);
    json!({ "role": "assistant", "content": content, "tool_calls": calls })
}

/// The `tools` array of a chat request.
pub fn to_openai_tools(tools: &[ToolSpec]) -> Value {
    tools
        .iter()
        .map(|tool| {
            json!({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            })
        })
        .collect()
}

/// How much the model may think, sent as the request's `reasoning_effort`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Thinking {
    /// Whatever the model does unasked; no `reasoning_effort` is sent.
    #[default]
    Default,
    /// No thinking at all (`reasoning_effort: "none"`).
    Off,
    /// A little thinking.
    Low,
    /// A moderate amount of thinking.
    Medium,
    /// As much thinking as the model likes.
    High,
}

impl Thinking {
    /// Reads a level as typed by a user: `default` (or `on`), `off` (or
    /// `none`), `low`, `medium`, `high`, in any case. `None` for anything else.
    pub fn parse(text: &str) -> Option<Self> {
        match text.to_ascii_lowercase().as_str() {
            "default" | "on" => Some(Self::Default),
            "off" | "none" => Some(Self::Off),
            "low" => Some(Self::Low),
            "medium" => Some(Self::Medium),
            "high" => Some(Self::High),
            _ => None,
        }
    }

    /// The request's `reasoning_effort` value, or `None` to leave it out.
    pub fn reasoning_effort(self) -> Option<&'static str> {
        match self {
            Self::Default => None,
            Self::Off => Some("none"),
            Self::Low => Some("low"),
            Self::Medium => Some("medium"),
            Self::High => Some("high"),
        }
    }
}

impl std::fmt::Display for Thinking {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(match self {
            Self::Default => "default",
            Self::Off => "off",
            Self::Low => "low",
            Self::Medium => "medium",
            Self::High => "high",
        })
    }
}

/// Per-request limits on what the model may produce.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct RequestOptions {
    /// Most tokens the reply may use, thinking included (`max_tokens`); `None`
    /// leaves it to the server.
    pub max_tokens: Option<u64>,
    /// The reply cap the user (or the harness, for a summary) chose, before
    /// the room left in the window was taken into account; `None` when nobody
    /// chose one. `max_tokens` already includes it, so the LM Studio request
    /// ignores it; a provider that needs a cap of its own when nobody chose
    /// one (Anthropic) tells the two cases apart with it.
    pub user_max_tokens: Option<u64>,
    /// How much the model may think (`reasoning_effort`).
    pub thinking: Thinking,
}

/// A streaming chat request body. `tools` and `tool_choice` are only included
/// when there are tools to offer, `max_tokens` and `reasoning_effort` only when
/// `options` sets them. Usage is always asked for, so the stream ends with the
/// token counts ([`ChatDelta::Usage`]).
pub fn request_body(
    model: &str,
    messages: &[Message],
    tools: &[ToolSpec],
    options: &RequestOptions,
) -> Value {
    let mut body = json!({
        "model": model,
        "messages": to_openai_messages(messages),
        "stream": true,
        "stream_options": { "include_usage": true },
    });
    if !tools.is_empty() {
        body["tools"] = to_openai_tools(tools);
        body["tool_choice"] = json!("auto");
    }
    if let Some(max_tokens) = options.max_tokens {
        body["max_tokens"] = json!(max_tokens);
    }
    if let Some(effort) = options.thinking.reasoning_effort() {
        body["reasoning_effort"] = json!(effort);
    }
    body
}
