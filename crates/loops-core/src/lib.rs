//! Core types for the loops harness. No UI code lives here (see D5).
//!
//! The in-memory conversation model lives here; LM Studio control is in
//! [`lmstudio`] and the Anthropic Messages API in [`anthropic`], both behind
//! the [`backend::ModelBackend`] seam (joined by [`backend::Router`]), and
//! streamed chat parsing is in [`chat`]. The agent loop is in [`agent`], and
//! the tools it can run are in [`tools`]; the ones that drive a Chrome window
//! are in [`browser`], over the connection in [`ws`]. Saved conversations are
//! in [`session`], saved API keys in [`auth`].

use serde::{Deserialize, Serialize};

pub mod agent;
pub mod anthropic;
pub mod auth;
pub mod backend;
pub mod browser;
pub mod chat;
pub mod desktop;
pub mod keys;
pub mod lmstudio;
pub mod remote;
pub mod session;
pub mod tools;
pub mod ws;

/// How many of a conversation's newest images are kept (see
/// [`Conversation::forget_images`]). A screenshot is over a thousand tokens,
/// and only the latest few say anything about the page as it is now.
pub const IMAGES_KEPT: usize = 3;

/// A rough token count for one image. Anthropic's documentation puts a
/// screenshot at about 1,000 to 1,800 tokens, depending on its size.
pub(crate) const IMAGE_TOKENS: u64 = 1_500;

/// Appended to a message whose images [`Conversation::forget_images`] dropped,
/// so the model knows it can no longer see them.
const IMAGE_FORGOTTEN: &str = "[image no longer shown: only the newest few are kept]";

/// Who authored a message.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Role {
    /// The person typing at the keyboard.
    User,
    /// The model.
    Assistant,
    /// Instructions to the model that are not shown as a turn.
    System,
    /// The result of a tool the model asked to run.
    Tool,
    /// The harness itself speaking to the user; shown in the transcript, never sent to a model.
    Harness,
}

/// A tool the model asked to run.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct ToolCall {
    /// Pairs the call with its result ([`Message::tool_call_id`]).
    pub id: String,
    /// Which tool, e.g. `read_file`.
    pub name: String,
    /// The arguments as the raw JSON string the model produced.
    pub arguments: String,
}

/// A picture a tool returned, e.g. a screenshot of a web page.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Image {
    /// What kind of file it is, e.g. `image/png`.
    pub media_type: String,
    /// The file's bytes, base64-encoded: the form every model API takes.
    pub data: String,
}

/// One turn in a conversation.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Message {
    /// Author of the message.
    pub role: Role,
    /// Plain-text body (for [`Role::Tool`], the tool's output).
    pub content: String,
    /// Tools the model asked for. Non-empty only on [`Role::Assistant`] messages.
    pub tool_calls: Vec<ToolCall>,
    /// Which call this answers. Set only on [`Role::Tool`] messages.
    pub tool_call_id: Option<String>,
    /// Pictures that go with `content`. Only [`Role::Tool`] messages have
    /// any so far: what a tool that looks at something saw.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub images: Vec<Image>,
}

impl Message {
    /// Builds a message with the given role and content.
    pub fn new(role: Role, content: impl Into<String>) -> Self {
        Self {
            role,
            content: content.into(),
            tool_calls: Vec::new(),
            tool_call_id: None,
            images: Vec::new(),
        }
    }

    /// The output of the tool call `call_id`.
    pub fn tool_result(call_id: impl Into<String>, content: impl Into<String>) -> Self {
        Self {
            tool_call_id: Some(call_id.into()),
            ..Self::new(Role::Tool, content)
        }
    }

    /// A model reply that asks for `calls` (with any text it said first).
    pub fn assistant_with_tool_calls(text: impl Into<String>, calls: Vec<ToolCall>) -> Self {
        Self {
            tool_calls: calls,
            ..Self::new(Role::Assistant, text)
        }
    }
}

/// An ordered list of messages for the current run. It changes only at the end.
#[derive(Debug, Clone, Default)]
pub struct Conversation {
    messages: Vec<Message>,
    /// The last token count the server gave for a prefix of `messages`.
    mark: Option<TokenMark>,
}

/// "The first `messages` messages measured `tokens` tokens on the server,
/// reply included": the prompt (system prompt and tools too) plus the reply
/// that came back, as one request's usage reported them.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct TokenMark {
    messages: usize,
    tokens: u64,
}

/// A rough token count for `chars` characters: a quarter, rounded up. Only
/// ever applied to the little the server has not counted yet (see
/// [`Conversation::estimated_tokens`]), never to a whole conversation that the
/// server has measured, since the guess can be far off for code or non-English text.
pub(crate) fn estimate_tokens(chars: usize) -> u64 {
    (chars as u64).div_ceil(4)
}

/// [`estimate_tokens`] of what of `message` is sent: its content and its tool
/// calls' arguments, plus [`IMAGE_TOKENS`] for each image. Harness lines are
/// never sent, so they count as nothing.
fn estimate_message(message: &Message) -> u64 {
    if message.role == Role::Harness {
        return 0;
    }
    let arguments: usize = message
        .tool_calls
        .iter()
        .map(|call| call.arguments.chars().count())
        .sum();
    estimate_tokens(message.content.chars().count() + arguments)
        + IMAGE_TOKENS * message.images.len() as u64
}

impl Conversation {
    /// Creates an empty conversation.
    pub fn new() -> Self {
        Self::default()
    }

    /// Appends a message to the end of the conversation.
    pub fn push(&mut self, message: Message) {
        self.messages.push(message);
    }

    /// The newest message, for appending a streamed reply in place.
    pub fn last_mut(&mut self) -> Option<&mut Message> {
        self.messages.last_mut()
    }

    /// The message at `index`, for a streamed reply that is no longer the newest.
    pub fn get_mut(&mut self, index: usize) -> Option<&mut Message> {
        self.messages.get_mut(index)
    }

    /// Removes and returns the message at `index` (e.g. a reply that never
    /// arrived), shifting later ones down. Panics if `index` is out of range.
    /// Removing a message the token mark covers drops the mark, since the
    /// server's count no longer describes what is left.
    pub fn remove(&mut self, index: usize) -> Message {
        if self.mark.is_some_and(|mark| index < mark.messages) {
            self.mark = None;
        }
        self.messages.remove(index)
    }

    /// Replaces every message with `messages` (e.g. a summary of them) and
    /// drops the token mark, since the server's count described the old ones.
    pub fn replace_all(&mut self, messages: Vec<Message>) {
        self.messages = messages;
        self.mark = None;
    }

    /// All messages, oldest first.
    pub fn messages(&self) -> &[Message] {
        &self.messages
    }

    /// Drops the images of every message older than the ones holding the
    /// newest `keep` images, and says so at the end of each such message.
    /// What is stored is then what is sent: an old screenshot costs its
    /// tokens on every request and shows a page that has since changed.
    ///
    /// The token mark, if it covered a dropped image, is lowered by
    /// [`IMAGE_TOKENS`] for each: a guess, until the next request is counted.
    pub fn forget_images(&mut self, keep: usize) {
        let mut newer = 0;
        let mut dropped = 0;
        for (index, message) in self.messages.iter_mut().enumerate().rev() {
            if message.images.is_empty() {
                continue;
            }
            if newer < keep {
                newer += message.images.len();
                continue;
            }
            if self.mark.is_some_and(|mark| index < mark.messages) {
                dropped += message.images.len() as u64;
            }
            message.images.clear();
            if !message.content.is_empty() {
                message.content.push('\n');
            }
            message.content.push_str(IMAGE_FORGOTTEN);
        }
        if let Some(mark) = &mut self.mark {
            mark.tokens = mark.tokens.saturating_sub(dropped * IMAGE_TOKENS);
        }
    }

    /// Records that the first `messages` messages measured `tokens` tokens on
    /// the server, reply included (a request's prompt plus completion tokens,
    /// where the reply is message `messages - 1`). Replaces any earlier mark.
    pub fn set_token_mark(&mut self, messages: usize, tokens: u64) {
        self.mark = Some(TokenMark { messages, tokens });
    }

    /// The token mark as `(messages, tokens)`, if the server has counted any.
    pub fn token_mark(&self) -> Option<(usize, u64)> {
        self.mark.map(|mark| (mark.messages, mark.tokens))
    }

    /// About how many tokens the next request carries before any new reply.
    /// With a token mark it is the server's count plus a characters/4 guess
    /// for the few messages added since (tool results, the next user message);
    /// without one, `overhead` (the system prompt and tool specs, which the
    /// caller estimates) plus that guess for every message.
    pub fn estimated_tokens(&self, overhead: u64) -> u64 {
        let (base, counted) = match self.mark {
            Some(mark) => (mark.tokens, mark.messages.min(self.messages.len())),
            None => (overhead, 0),
        };
        base + self.messages[counted..]
            .iter()
            .map(estimate_message)
            .sum::<u64>()
    }
}
