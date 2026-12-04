//! Application state and the update logic that drives it.
//!
//! The TUI follows a simple Elm-like split:
//! - [`AppEvent`] is everything that can happen (a key, a resize, a timer tick,
//!   a background task finishing).
//! - [`App::update`] is the only place state changes in response to an event.
//! - `ui::draw` reads [`App`] and renders it; it never changes state.
//!
//! Slow work (talking to LM Studio) never runs inside `update`. It is spawned
//! as a task that sends its result back as an [`AppEvent::Model`], or, for a
//! turn of the agent loop, a run of [`AppEvent::Turn`]s, so `update` stays
//! synchronous and returns immediately.
//!
//! # Turns
//!
//! The agent task works on its own copy of the conversation. While it runs, the
//! app mirrors its events into the transcript (text, `thinking…`, tool lines),
//! and when it finishes the task sends its copy back, which replaces the
//! mirror: only the agent's copy holds the tool results the model saw.
//!
//! # Permission
//!
//! When the agent wants to run a tool that changes things, it sends
//! `PermissionRequested` and waits. The app keeps the preview (so the
//! transcript can show the change under its `tool:` line for good) and opens
//! [`Mode::Permission`]; the user picks one of the [`PermissionOption`]s
//! (Up/Down and Enter, or its digit), which sends the [`Decision`] back on the
//! turn's decision channel. "Don't ask again" remembers the request's scope,
//! not its tool: for a file tool that is the tool's name, for `bash` the exact
//! command, so a yes to `cargo test` does not let `rm -rf .` through. Requests
//! whose scope the user always allowed are answered at once.
//!
//! # Compaction
//!
//! `/compact` runs in the background like a turn, on its own copy of the
//! conversation, and blocks sending the same way; Esc cancels it. When it
//! finishes, the compacted copy replaces the transcript, as `/clear` would.
//!
//! # Sessions
//!
//! The conversation is saved as a session (see [`loops_core::session`]) after
//! every turn, finished or cancelled, after `/compact`, when switching to
//! another session, and on quit; a conversation nobody has typed in is never
//! saved. The display state the transcript needs besides the messages (tool
//! outcomes, previews, command output, reply endings) is saved with it, so a
//! resumed session looks as it did. `/clear` (or `/new`) saves the current
//! session and starts another; `/sessions` lists them to resume one.
//!
//! # Signing in
//!
//! `/login` lists the providers, then reuses the input box, masked, for the
//! key. Enter checks it in the background by listing the provider's models
//! with it; a key that works is saved (see [`loops_core::auth`]) and only its
//! last four characters are ever said. Outside the box the key never enters
//! [`App`], [`Mode`] or an [`AppEvent`], and the box forgets it (undo
//! included) as soon as it is submitted. `/logout` removes the saved key. A key in the
//! environment takes precedence, so both refuse while one is set.
//!
//! `update` takes plain values and touches no terminal, so it can be driven
//! by synthetic key events.

use std::{
    collections::{HashMap, HashSet},
    f32::consts::TAU,
    future::Future,
    path::{Path, PathBuf},
    sync::Arc,
    time::{Duration, Instant},
};

use crossterm::event::{KeyCode, KeyEvent, KeyEventKind, KeyModifiers};
use loops_core::{
    Conversation, Message, Role, ToolCall,
    agent::{
        Agent, AgentEvent, CompactReport, Decision, INSTRUCTIONS_FILE, Instructions, TurnOptions,
    },
    anthropic::HTTP_TIMEOUT,
    auth::{self, ANTHROPIC, Credentials, LAST_MODEL, REMOTE, REMOTE_NAME, REMOTE_SERVERS},
    backend::{Provider, Router},
    browser::{self, Browser},
    chat::Thinking,
    desktop::Desktop,
    lmstudio::{ModelInfo, ModelState},
    remote::{self, Address, Remote},
    session::{Session, SessionStore, SessionSummary, title_from, unix_now},
};
use ratatui::style::{Modifier, Style};
use ratatui_textarea::{TextArea, WrapMode};
use serde::{Deserialize, Serialize};
use tokio::{sync::mpsc, task::AbortHandle};

/// Something the main loop must react to.
///
/// Events come from background tasks through a channel, so new sources
/// (e.g. streamed model output) become new variants here.
#[derive(Debug, Clone)]
pub enum AppEvent {
    /// A key press from the terminal.
    Key(KeyEvent),
    /// Text pasted into the terminal, all at once. Its line breaks are part
    /// of the text, not Enter presses.
    Paste(String),
    /// The terminal was resized; the next draw picks up the new size.
    Resize,
    /// Periodic timer; advances the spinners and turns the splash torus.
    Tick,
    /// A model backend task finished.
    Model(ModelEvent),
    /// Progress of a turn. `turn` numbers the turns, so events still queued
    /// from a cancelled one can be told apart and dropped.
    Turn {
        /// Which turn this belongs to.
        turn: u64,
        /// What happened.
        event: TurnEvent,
    },
    /// `/compact` finished. `turn` numbers it like a turn, so the result of
    /// a cancelled one can be told apart and dropped.
    Compacted {
        /// Which compaction this is.
        turn: u64,
        /// The compacted conversation and what it saved, or the error
        /// formatted for display.
        result: Result<(Conversation, CompactReport), String>,
    },
    /// A line for the transcript from outside the app, e.g. a startup notice.
    Say(String),
    /// A `/login` key check finished. `id` matches [`LoginStep::Key`]'s, so
    /// the result of a check abandoned with Esc can be told apart and
    /// dropped. Never carries the key: only its last four characters.
    LoginResult {
        /// Which check this is.
        id: u64,
        /// The key's last four characters once it worked and was saved, or
        /// the error formatted for display.
        result: Result<String, String>,
    },
    /// A `/connect` address check finished. `id` matches
    /// [`LoginStep::Address`]'s, so the result of a check abandoned with Esc
    /// can be told apart and dropped.
    ConnectResult {
        /// Which check this is.
        id: u64,
        /// The address and what was found there (see
        /// [`remote::Discovery::summary`]), once a server answered and the
        /// address was saved, or the error formatted for display.
        result: Result<(String, String), String>,
    },
}

/// What a turn task reports.
#[derive(Debug, Clone)]
pub enum TurnEvent {
    /// Progress from the agent loop, forwarded as it happens.
    Agent(AgentEvent),
    /// The task is done (after `TurnDone` or `TurnFailed`); carries the
    /// conversation as the agent left it.
    Finished(Conversation),
}

/// How a finished tool call went, for its `tool:` line.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ToolOutcome {
    /// One line, e.g. `31 lines`, or the error text.
    pub summary: String,
    /// Drawn red as `error: …` when set.
    pub is_error: bool,
}

/// How a reply ended, when that needs showing after its text.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ReplyEnd {
    /// Finished without answer text; drawn as a dim `(empty reply)`.
    Empty,
    /// Stopped with Esc; drawn as a dim `[cancelled]` after the text.
    Cancelled,
}

/// Token counts of the last request, as the backend reported them.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Usage {
    /// Everything the model read: system prompt, tools, the conversation.
    pub prompt_tokens: u64,
    /// What it wrote, thinking included.
    pub completion_tokens: u64,
}

/// Results of background model work. Errors are already formatted for display.
#[derive(Debug, Clone)]
pub enum ModelEvent {
    /// The server answers; carries the model already loaded, if any.
    ServerReady(Option<ModelInfo>),
    /// The server could not be started or reached.
    ServerFailed(String),
    /// `/model` listing finished.
    ModelsListed(Vec<ModelInfo>),
    /// `/model` listing failed.
    ListFailed(String),
    /// A load finished and the model is ready.
    Loaded(ModelInfo),
    /// A load failed.
    LoadFailed(String),
    /// `/unload` finished; this model is no longer loaded.
    Unloaded(String),
    /// `/unload` failed; the model is presumably still loaded.
    UnloadFailed(String),
    /// The model last in use was looked for (see [`App::spawn_restore`]):
    /// its entry if it can be used again without loading anything here.
    Restored(Option<ModelInfo>),
}

/// What the status bar reports about the model.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ModelStatus {
    /// Waiting for LM Studio's server at startup.
    Starting,
    /// The server is up but nothing is loaded.
    NoModel,
    /// This model is being loaded.
    Loading(String),
    /// This model is being unloaded.
    Unloading(String),
    /// This model is loaded and ready.
    Ready(String),
    /// This model is loaded and running a turn.
    Busy(String),
    /// The last model operation failed; a short message (full text is in the transcript).
    Error(String),
}

/// Whether keys go to the input box, a popup, or the permission prompt.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Mode {
    /// Keys edit the input box.
    Normal,
    /// The model list is open; `selected` indexes `models`.
    Picker {
        /// Chat models, in backend order.
        models: Vec<ModelInfo>,
        /// Highlighted row.
        selected: usize,
    },
    /// The saved sessions of this directory are listed (`/sessions`).
    Sessions {
        /// Newest first, as the store lists them.
        entries: Vec<SessionSummary>,
        /// Highlighted row.
        selected: usize,
    },
    /// Asking `Load <id>? (y/n)` for `models[selected]`. Kept so `n` can return to the list.
    Confirm {
        /// Same list the picker showed.
        models: Vec<ModelInfo>,
        /// The model being confirmed.
        selected: usize,
    },
    /// The running turn waits for an answer on a tool call that changes
    /// things. Its preview is in [`App::tool_previews`] under `id`.
    Permission {
        /// The call's id.
        id: String,
        /// The tool's name, for the prompt's title.
        name: String,
        /// What "don't ask again" covers: `edit_file`, `bash: cargo test`.
        scope: String,
        /// Highlighted row, an index into [`PermissionOption::ALL`].
        selected: usize,
    },
    /// `/login`: choosing a provider, then typing its key. Also `/connect`:
    /// typing the server's address.
    Login(LoginStep),
}

/// Where `/login` or `/connect` is. The key being typed lives only in the
/// input box (masked); an address is typed in the open.
#[derive(Debug, Clone)]
pub enum LoginStep {
    /// The provider list is open; `selected` indexes [`LOGIN_PROVIDERS`].
    Provider {
        /// Highlighted row.
        selected: usize,
    },
    /// The input box takes the key. `id` numbers the next or running check.
    Key {
        /// Matches [`AppEvent::LoginResult`]'s `id`; other results are stale.
        id: u64,
        /// Stops the check in flight, if one is.
        abort: Option<AbortHandle>,
    },
    /// `/connect`: the input box takes the server's address. `id` numbers
    /// the next or running check.
    Address {
        /// Matches [`AppEvent::ConnectResult`]'s `id`; other results are stale.
        id: u64,
        /// Stops the check in flight, if one is.
        abort: Option<AbortHandle>,
    },
}

/// Steps are equal when they show the same thing: the same row, or the same
/// check (an [`AbortHandle`] cannot be compared).
impl PartialEq for LoginStep {
    fn eq(&self, other: &Self) -> bool {
        match (self, other) {
            (Self::Provider { selected: a }, Self::Provider { selected: b }) => a == b,
            (Self::Key { id: a, abort: x }, Self::Key { id: b, abort: y })
            | (Self::Address { id: a, abort: x }, Self::Address { id: b, abort: y }) => {
                a == b && x.is_some() == y.is_some()
            }
            _ => false,
        }
    }
}

impl Eq for LoginStep {}

/// The providers `/login` offers, top to bottom.
pub const LOGIN_PROVIDERS: [Provider; 1] = [Provider::Anthropic];

/// One answer to the permission prompt, in the order the prompt lists them.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PermissionOption {
    /// Run this call.
    Allow,
    /// Run this call, and every later call with the same scope this run
    /// (the same file tool, or the same `bash` command).
    AlwaysAllow,
    /// Do not run this call; the turn goes on.
    Deny,
}

impl PermissionOption {
    /// Every option, top to bottom; digit `n` picks `ALL[n - 1]`.
    pub const ALL: [Self; 3] = [Self::Allow, Self::AlwaysAllow, Self::Deny];

    /// The row's text in a prompt about a call with this `scope`.
    pub fn label(self, scope: &str) -> String {
        match self {
            Self::Allow => "Yes".to_owned(),
            Self::AlwaysAllow => format!("Yes, and don't ask again for {scope} this run"),
            Self::Deny => "No".to_owned(),
        }
    }
}

/// A slash command, as the list shown while one is typed describes it.
#[derive(Debug, PartialEq, Eq)]
pub struct Command {
    /// What follows the `/`.
    pub name: &'static str,
    /// The arguments it takes, as `/help` writes them; empty for none.
    pub args: &'static str,
    /// What it does, in a few words.
    pub about: &'static str,
}

/// Every slash command, in the order the list shows them.
pub const COMMANDS: [Command; 18] = [
    command("model", "", "pick a model"),
    command("connect", "[ip] [name]", "use models on another machine"),
    command("disconnect", "", "forget that machine"),
    command("sessions", "", "resume a saved session"),
    command("new", "", "start a new session"),
    command("clear", "", "start a new session"),
    command("context", "", "tokens used and left"),
    command("compact", "", "summarise the chat to free the window"),
    command("think", "[level]", "how much the model thinks"),
    command("max-tokens", "[n]", "cap each reply"),
    command("browser", "[on|off]", "let the model use a Chrome window"),
    command("computer", "[on|off]", "let the model use your screen"),
    command("unload", "", "unload the current local model"),
    command("login", "", "add an Anthropic API key"),
    command("logout", "", "remove the saved key"),
    command("help", "", "list commands and keys"),
    command("quit", "", "exit"),
    command("exit", "", "exit"),
];

/// One entry of [`COMMANDS`].
const fn command(name: &'static str, args: &'static str, about: &'static str) -> Command {
    Command { name, args, about }
}

/// Text pushed into the transcript by `/help`.
const HELP_TEXT: &str = "commands:\n  /help             show this list\n  /model            pick a model: local, on a connected machine, or Claude\n  /unload           unload the current model\n  /login            sign in to a provider (Anthropic)\n  /logout           remove the saved Anthropic key\n  /connect [ip]     use models on another machine (vLLM, Ollama, LM Studio)\n                    add a name to label it: /connect 10.0.0.5 spark\n  /disconnect       forget that machine\n  /clear            start a new session; the old one stays saved\n  /new              start a new session (same as /clear)\n  /sessions         list this directory's sessions and resume one\n  /context          tokens used and left in the model's window\n  /compact          summarise the chat so far to free the window\n  /think [level]    how much the model thinks: off, low, medium, high, default\n  /max-tokens [n]   cap each reply at n tokens (off for no cap)\n  /browser [on|off] let the model use a Chrome window of its own\n  /computer [on|off] let the model use your screen, mouse and keyboard\n  /quit (or /exit)  exit (also Ctrl+C or Ctrl+D)\nkeys:\n  Esc               cancel the running turn\n  Ctrl+O            show full command output (toggle)\n  /                 lists commands as you type: Tab completes, Enter runs\n  Cmd+Delete        delete back to the start of the line (Ctrl+U); Ctrl+Z undoes\n  Shift+Enter       new line in your message (or Alt+Enter, Ctrl+J, \\ then Enter)\n  wheel or ↑/↓      scroll the transcript (PageUp/PageDown: more, End: bottom)\n  ↑/↓ + Enter       answer a permission prompt (1/2/3 also work)\ntools the model can use (inside this directory):\n  read_file, list_files, grep   read only; never ask\n  edit_file, write_file, bash   change things; ask first\n  \"don't ask again\" for bash is per exact command\n  with /browser on: screenshot, scroll, wait never ask; click, type, key, navigate ask first\n  with /computer on: nothing it does on the screen asks; Esc or your mouse stops it\n  \"don't ask again\" for navigate is per site\n  AGENTS.md in the working directory is read at start and sent to the model";

/// Said when something must wait for the current turn (or `/compact`).
const BUSY_TEXT: &str = "a turn is running; wait for it or press Esc to cancel";

/// Said by `/sessions` and `--resume` when there is no home directory.
const SESSIONS_OFF_TEXT: &str = "sessions are off: no home directory";

/// Said by `/sessions` and `--resume` when nothing was saved here yet.
const NO_SESSIONS_TEXT: &str = "no saved sessions for this directory";

/// Said by `/login` and `/logout` while the environment's key is in charge.
const ENV_KEY_TEXT: &str =
    "ANTHROPIC_API_KEY is set in your environment and takes precedence; unset it to sign in here";

/// Said by `/login` and `/logout` when the app has no providers (tests).
const NO_PROVIDERS_TEXT: &str = "no providers configured";

/// Said instead of sending a message that is an API key.
const KEY_IN_CHAT_TEXT: &str = "that looks like an API key; use /login";

/// The input box's placeholder while it takes an address and no server is
/// connected.
const ADDRESS_PLACEHOLDER: &str =
    "IP or hostname, then an optional name (10.0.0.5 spark) · Esc to cancel";

/// Said by `/disconnect` when there is nothing to forget.
const NOT_CONNECTED_TEXT: &str = "no server connected; use /connect";

/// The input box's placeholder while it takes a key and none is set.
const KEY_PLACEHOLDER: &str = "paste your key · Enter to check · Esc to cancel";

/// Masks the key in the input box.
const KEY_MASK: char = '●';

/// Said by `/browser on`, and by `/browser` while the tools are on.
const BROWSER_ON_TEXT: &str = "browser tools on: the model can use a Chrome window of its own (navigate, click, type, key, scroll, wait, screenshot); click, type, key and navigate ask first";

/// Said by `/computer on`, and by `/computer` while the tools are on.
const COMPUTER_ON_TEXT: &str = "computer use on: the model can see your main screen and use your mouse and keyboard, without asking before a click or a key. The edges of the screen glow while it does; press Esc or move the mouse to stop it";

/// Said by `/computer off`, and by `/computer` while the tools are off.
const COMPUTER_OFF_TEXT: &str =
    "computer use off (/computer on lets the model use your screen, mouse and keyboard)";

/// Said by `/browser off`, and by `/browser` while the tools are off.
const BROWSER_OFF_TEXT: &str =
    "browser tools off (/browser on lets the model use a Chrome window of its own)";

/// Said when something must wait for `/unload` to finish.
const UNLOADING_TEXT: &str = "a model is unloading; wait for it";

/// Longest error text shown in the status bar.
const STATUS_ERROR_CHARS: usize = 40;

/// Lines moved by one PageUp or PageDown.
const SCROLL_STEP: usize = 10;

/// How many rows one Up or Down scrolls the transcript. The mouse wheel
/// arrives as these keys (see `main`), several to a notch.
const LINE_STEP: usize = 2;

/// Shown in the empty input box.
const PLACEHOLDER: &str = "Message loops…  (Shift+Enter for a new line)";

/// All state the TUI needs to draw a frame.
pub struct App {
    /// The in-run message history.
    pub conversation: Conversation,
    /// The multi-line input box.
    pub input: TextArea<'static>,
    /// Model state shown on the right of the status bar.
    pub model_status: ModelStatus,
    /// Normal typing, a model popup, or the permission prompt.
    pub mode: Mode,
    /// Advanced on every tick; picks the spinner frame while loading.
    pub spinner: usize,
    /// How far the splash torus has turned about its two axes, in radians;
    /// advanced on every tick (see [`crate::torus`]).
    pub torus_angle: (f32, f32),
    /// Set when the user asks to exit; the main loop stops on the next turn.
    pub should_quit: bool,
    /// Endings to draw after a reply, keyed by its index in `conversation`.
    /// Only replies get entries. Messages are only removed or replaced after
    /// the start of the running turn, which has none yet, so no stored index shifts.
    pub reply_ends: HashMap<usize, ReplyEnd>,
    /// How each finished tool call went, by call id.
    pub tool_outcomes: HashMap<String, ToolOutcome>,
    /// What each call that asked for permission would change, by call id;
    /// kept after the answer so the transcript still shows it.
    pub tool_previews: HashMap<String, String>,
    /// What each `bash` call that ran printed, by call id: the result the
    /// model read, drawn dim under the call. Failed and declined calls have
    /// none (their outcome line says why).
    pub tool_outputs: HashMap<String, String>,
    /// Whether command output is drawn whole rather than folded to its first
    /// and last lines; Ctrl+O toggles it.
    pub full_output: bool,
    /// The highlighted row of the command list, which is open while a
    /// `/command` is being typed (see [`App::suggestions`]); `None` while it
    /// is closed.
    pub suggestion: Option<usize>,
    /// Set by Esc on the command list: it stays closed until the box no
    /// longer holds the start of a command.
    suggestions_dismissed: bool,
    /// Permission scopes the user allowed for the rest of the run
    /// ([`PermissionOption::AlwaysAllow`] in the prompt): tool names, and
    /// `bash: <command>` for single commands.
    pub always_allowed: HashSet<String>,
    /// Context window of the loaded model, in tokens, if known.
    pub context_length: Option<u64>,
    /// How much the model may think (`/think`), from the next request on.
    pub thinking: Thinking,
    /// Most tokens one reply may use (`/max-tokens`), from the next request
    /// on; `None` for no cap beyond the room left in the window.
    pub max_output_tokens: Option<u64>,
    /// What the last request used. It carried the whole conversation, so
    /// this is how full the window is; `None` until something is sent.
    pub usage: Option<Usage>,
    /// The directory loops works in, for the banner.
    pub cwd: PathBuf,
    /// What project instructions the model was given, for `/context`, e.g.
    /// `AGENTS.md, about 420 tokens`; `None` when there were none. Set by
    /// `main` after [`App::new`].
    pub instructions: Option<String>,
    /// How many lines the transcript is scrolled up from the bottom; 0
    /// follows new output. Not clamped here: only the draw knows how tall the
    /// wrapped transcript is, so it clamps, and scrolling past the top is harmless.
    pub scroll_up: usize,
    /// Where sessions are saved; `None` when they are off (no home
    /// directory). Set by `main` with [`App::with_sessions`].
    pub sessions: Option<SessionStore>,
    /// The current session's id; its file is written on the first save.
    pub session_id: String,
    /// When the current session started, in unix seconds.
    pub session_created: u64,
    /// The model the current session last ran a turn with.
    pub session_model: Option<String>,
    /// The current session's title, fixed by its first save so that
    /// `/compact` (whose summary becomes the first user message) keeps it.
    session_title: String,
    /// Whether saving the current session failed and that was said, so a
    /// broken disk is reported once per session, not after every turn.
    save_failed: bool,
    /// The turn running, if any.
    turn: Option<Turn>,
    /// The `/compact` running, if any. Never at the same time as a turn.
    compaction: Option<Compaction>,
    /// Number given to the next turn, compaction or `/login` key check.
    next_turn: u64,
    /// The providers behind the agent's backend, for `/login`, `/logout` and
    /// their notices. Set by `main` with [`App::with_router`]; tests may
    /// leave it `None`.
    router: Option<Arc<Router>>,
    /// Where `/login` saves keys and `/logout` removes them; `None` for
    /// `~/.loops/auth.json`. Tests point it at a temporary file (and, in a
    /// test build, `None` saves nowhere).
    pub creds_path: Option<PathBuf>,
    /// Whether to treat `ANTHROPIC_API_KEY` as set, instead of reading the
    /// environment; tests only.
    pub env_key_override: Option<bool>,
    /// The agent loop, and through it the backend for model lists and loads.
    /// With `/browser on` it is `plain_agent` plus the browser tools.
    agent: Arc<Agent>,
    /// The agent as the app was given it, without the browser tools.
    plain_agent: Arc<Agent>,
    /// Whether the model has the browser tools (`/browser`). Off at start.
    pub browser_on: bool,
    /// Whether the model has the screen tools (`/computer`). Off at start,
    /// and never on together with the browser tools: they share their names.
    pub computer_on: bool,
    /// Where spawned tasks report back.
    events: mpsc::Sender<AppEvent>,
}

/// The turn currently running.
struct Turn {
    /// Matches [`AppEvent::Turn`]'s `turn`; events for other numbers are stale.
    id: u64,
    /// Index of the user message that started it.
    start: usize,
    /// Index of the reply being mirrored. Not necessarily last: harness lines
    /// (e.g. `/help`) can be pushed while it runs.
    reply: usize,
    /// When the current request to the model went out: at the start, and
    /// again after each tool result (the next round is sent right after the
    /// last one). Drives the `thinking… 3s` counter.
    round_started: Instant,
    /// Stops the turn task.
    abort: AbortHandle,
    /// Answers the agent's permission requests.
    decisions: mpsc::Sender<Decision>,
}

/// The `/compact` currently running.
struct Compaction {
    /// Matches [`AppEvent::Compacted`]'s `turn`; results for other numbers are stale.
    id: u64,
    /// Length of the transcript when it started; harness lines said after
    /// that (e.g. `/help`) are kept when the compacted conversation replaces it.
    start: usize,
    /// Stops the compaction task.
    abort: AbortHandle,
}

impl App {
    /// Creates an app with an empty conversation, waiting for the backend to start.
    ///
    /// `events` is the main loop's channel; tasks spawned by `update` send their
    /// results there. `cwd` is where loops works, shown in the banner.
    pub fn new(agent: Arc<Agent>, events: mpsc::Sender<AppEvent>, cwd: PathBuf) -> Self {
        let mut input = TextArea::default();
        // The default underlines the cursor line, which looks noisy in a one-line box.
        input.set_cursor_line_style(Style::default());
        input.set_placeholder_text(PLACEHOLDER);
        // A long line wraps inside the box, which grows with it (see `ui`).
        input.set_wrap_mode(WrapMode::WordOrGlyph);
        // The default is dark gray; dim matches every other secondary text.
        input.set_placeholder_style(Style::new().add_modifier(Modifier::DIM));
        Self {
            conversation: Conversation::new(),
            input,
            model_status: ModelStatus::Starting,
            mode: Mode::Normal,
            spinner: 0,
            torus_angle: (0.0, 0.0),
            should_quit: false,
            reply_ends: HashMap::new(),
            tool_outcomes: HashMap::new(),
            tool_previews: HashMap::new(),
            tool_outputs: HashMap::new(),
            full_output: false,
            suggestion: None,
            suggestions_dismissed: false,
            always_allowed: HashSet::new(),
            context_length: None,
            thinking: Thinking::Default,
            max_output_tokens: None,
            usage: None,
            cwd,
            instructions: None,
            scroll_up: 0,
            sessions: None,
            session_id: SessionStore::new_id(),
            session_created: unix_now(),
            session_model: None,
            session_title: String::new(),
            save_failed: false,
            turn: None,
            compaction: None,
            next_turn: 0,
            router: None,
            creds_path: None,
            env_key_override: None,
            plain_agent: Arc::clone(&agent),
            browser_on: false,
            computer_on: false,
            agent,
            events,
        }
    }

    /// Saves sessions to `store` from now on; `None` turns them off.
    pub fn with_sessions(mut self, store: Option<SessionStore>) -> Self {
        self.sessions = store;
        self
    }

    /// Signs in and out through `router`, the agent's backend, and shows its
    /// notices.
    pub fn with_router(mut self, router: Arc<Router>) -> Self {
        self.router = Some(router);
        self
    }

    /// Whether a turn or `/compact` is running (so Esc would cancel it, and
    /// nothing can be sent).
    pub fn busy(&self) -> bool {
        self.turn.is_some() || self.compaction.is_some()
    }

    /// Whether `/compact` is running.
    pub fn compacting(&self) -> bool {
        self.compaction.is_some()
    }

    /// The reply to draw as `thinking…`, and how long its round has run: the
    /// running turn's reply while it has neither text nor tool calls. That
    /// covers the model reading the prompt as well as reasoning, since both
    /// are the same silent wait from the user's side.
    pub fn waiting_reply(&self) -> Option<(usize, Duration)> {
        let turn = self.turn.as_ref()?;
        let reply = self.conversation.messages().get(turn.reply)?;
        (reply.content.is_empty() && reply.tool_calls.is_empty())
            .then(|| (turn.reply, turn.round_started.elapsed()))
    }

    /// Applies one event to the state.
    pub fn update(&mut self, event: AppEvent) {
        match event {
            AppEvent::Key(key) => self.on_key(key),
            AppEvent::Paste(text) => self.on_paste(&text),
            AppEvent::Tick => {
                self.spinner = self.spinner.wrapping_add(1);
                // Kept within one turn so the angles never lose precision.
                let (a, b) = self.torus_angle;
                self.torus_angle = ((a + 0.07) % TAU, (b + 0.03) % TAU);
            }
            AppEvent::Model(event) => self.on_model(event),
            AppEvent::Turn { turn, event } => self.on_turn(turn, event),
            AppEvent::Compacted { turn, result } => self.on_compacted(turn, result),
            AppEvent::Say(text) => self.say(text),
            AppEvent::LoginResult { id, result } => self.on_login_result(id, result),
            AppEvent::ConnectResult { id, result } => self.on_connect_result(id, result),
            // Nothing to change: the main loop redraws after every event.
            AppEvent::Resize => {}
        }
    }

    fn on_key(&mut self, key: KeyEvent) {
        // Windows reports both press and release; act on presses (and repeats) only.
        if key.kind == KeyEventKind::Release {
            return;
        }

        let ctrl = key.modifiers.contains(KeyModifiers::CONTROL);
        if ctrl && matches!(key.code, KeyCode::Char('c' | 'd')) {
            self.quit();
            return;
        }

        match self.mode {
            Mode::Normal => self.on_input_key(key),
            Mode::Picker { .. } => self.on_picker_key(key.code),
            Mode::Sessions { .. } => self.on_sessions_key(key.code),
            Mode::Confirm { .. } => self.on_confirm_key(key.code),
            Mode::Permission { .. } => self.on_permission_key(key.code),
            Mode::Login(LoginStep::Provider { .. }) => self.on_login_provider_key(key.code),
            Mode::Login(LoginStep::Key { .. } | LoginStep::Address { .. }) => {
                self.on_login_key(key);
            }
        }
    }

    /// Keys while typing in the input box.
    fn on_input_key(&mut self, key: KeyEvent) {
        let newline_modifier = key
            .modifiers
            .intersects(KeyModifiers::SHIFT | KeyModifiers::ALT);

        // While the command list is open it takes the keys that pick from it.
        if let Some(selected) = self.suggestion {
            let commands = self.suggestions();
            let count = commands.len().max(1);
            match key.code {
                KeyCode::Up => {
                    self.suggestion = Some((selected + count - 1) % count);
                    return;
                }
                KeyCode::Down => {
                    self.suggestion = Some((selected + 1) % count);
                    return;
                }
                // Tab writes the command out, ready for its arguments.
                KeyCode::Tab => {
                    if let Some(command) = commands.get(selected) {
                        let gap = if command.args.is_empty() { "" } else { " " };
                        self.input.clear();
                        self.input.insert_str(format!("/{}{gap}", command.name));
                    }
                    self.refresh_suggestions();
                    return;
                }
                // Enter runs it as it is; every argument is optional.
                KeyCode::Enter if !newline_modifier => {
                    if let Some(command) = commands.get(selected) {
                        self.input.clear();
                        self.input.insert_str(format!("/{}", command.name));
                    }
                    self.submit();
                    self.refresh_suggestions();
                    return;
                }
                KeyCode::Esc => {
                    self.suggestions_dismissed = true;
                    self.refresh_suggestions();
                    return;
                }
                _ => {}
            }
        }

        match key.code {
            KeyCode::Char('o') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                self.full_output = !self.full_output;
            }
            // A new line in the message: Shift+Enter where the terminal can
            // tell it from Enter (see `main`), Alt+Enter and Ctrl+J anywhere.
            KeyCode::Enter if newline_modifier => self.input.insert_newline(),
            KeyCode::Char('j') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                self.input.insert_newline();
            }
            // And a `\` just before Enter, which every terminal can send.
            KeyCode::Enter if self.ends_with_backslash() => {
                self.input.delete_char();
                self.input.insert_newline();
            }
            KeyCode::Enter => self.submit(),
            KeyCode::Esc => {
                self.cancel_turn();
                self.cancel_compaction();
            }
            // Keys, not mouse events: capturing the mouse to scroll would take
            // away the terminal's own text selection and copy. The wheel still
            // works, because in the alternate screen terminals send it as Up
            // and Down (see `main`). Those scroll the transcript whenever
            // the cursor has nowhere to go in the box: Up on its first line,
            // Down on its last.
            KeyCode::PageUp => {
                self.scroll_up = (self.scroll_up + SCROLL_STEP).min(self.transcript_lines());
            }
            KeyCode::PageDown => self.scroll_up = self.scroll_up.saturating_sub(SCROLL_STEP),
            KeyCode::Up if key.modifiers.is_empty() && self.input.cursor().0 == 0 => {
                self.scroll_up = (self.scroll_up + LINE_STEP).min(self.transcript_lines());
            }
            KeyCode::Down
                if key.modifiers.is_empty()
                    && self.input.cursor().0 + 1 >= self.input.lines().len() =>
            {
                self.scroll_up = self.scroll_up.saturating_sub(LINE_STEP);
            }
            // End scrolls back to the bottom; once there it is the input box's.
            KeyCode::End if self.scroll_up > 0 => self.scroll_up = 0,
            // Cmd+Delete on a Mac deletes back to the start of the line. A
            // terminal sends it as Ctrl+U, as a shell expects, or as
            // Backspace with the Cmd key where it reports modifiers. The
            // text area would take Ctrl+U for undo, which un-types what was
            // typed before instead; undo is Ctrl+Z here.
            KeyCode::Char('u') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                self.input.delete_line_by_head();
            }
            KeyCode::Backspace
                if key
                    .modifiers
                    .intersects(KeyModifiers::SUPER | KeyModifiers::META) =>
            {
                self.input.delete_line_by_head();
            }
            KeyCode::Char('z') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                self.input.undo();
            }
            _ => {
                self.input.input(key);
            }
        }
        self.refresh_suggestions();
    }

    /// The commands the box's text could become, best first: those whose
    /// name starts with what follows the `/`, then those that only contain
    /// it. Empty unless the box is taking a message and holds a `/` and the
    /// start of one word, so the list closes once arguments are typed.
    pub fn suggestions(&self) -> Vec<&'static Command> {
        let [line] = self.input.lines() else {
            return Vec::new();
        };
        let typed = match line.strip_prefix('/') {
            Some(typed) if self.mode == Mode::Normal && !typed.contains(char::is_whitespace) => {
                typed.to_lowercase()
            }
            _ => return Vec::new(),
        };
        let starts = COMMANDS.iter().filter(|c| c.name.starts_with(&typed));
        let contains = COMMANDS
            .iter()
            .filter(|c| !c.name.starts_with(&typed) && c.name.contains(&typed));
        starts.chain(contains).collect()
    }

    /// Opens, moves or closes the command list to fit the box's text. Called
    /// after anything that changes it.
    fn refresh_suggestions(&mut self) {
        let count = self.suggestions().len();
        // Esc holds only until the box stops being the start of a command.
        if !self.input.lines().concat().starts_with('/') {
            self.suggestions_dismissed = false;
        }
        self.suggestion = if count == 0 || self.suggestions_dismissed {
            None
        } else {
            Some(self.suggestion.unwrap_or(0).min(count - 1))
        };
    }

    /// Whether the cursor is at the end of a line that ends in `\`.
    fn ends_with_backslash(&self) -> bool {
        let cursor = self.input.cursor();
        let (row, column) = (cursor.0, cursor.1);
        let line = &self.input.lines()[row];
        line.ends_with('\\') && column == line.chars().count()
    }

    /// Puts pasted `text` in the input box as it is, line breaks included,
    /// so pasting several lines does not send the first. Only while the box
    /// takes typing.
    fn on_paste(&mut self, text: &str) {
        let typing = matches!(
            self.mode,
            Mode::Normal | Mode::Login(LoginStep::Key { .. } | LoginStep::Address { .. })
        );
        if typing && !self.connecting() {
            self.input
                .insert_str(text.replace("\r\n", "\n").replace('\r', "\n"));
        }
        self.refresh_suggestions();
    }

    /// An upper bound on the transcript's height in rows, so PageUp cannot
    /// scroll far past the top and leave PageDown with nothing to do for a
    /// while. Counts every drawn line twice to allow for wrapping; the draw
    /// clamps to the real overflow.
    fn transcript_lines(&self) -> usize {
        let drawn: usize = self
            .conversation
            .messages()
            .iter()
            .map(|m| {
                let previews: usize = m
                    .tool_calls
                    .iter()
                    .filter_map(|c| self.tool_previews.get(&c.id))
                    .map(|p| p.lines().count())
                    .sum();
                let outputs: usize = m
                    .tool_calls
                    .iter()
                    .filter_map(|c| self.tool_outputs.get(&c.id))
                    .map(|o| crate::ui::output_lines(o, self.full_output).len())
                    .sum();
                m.content.lines().count().max(1) + 1 + m.tool_calls.len() * 2 + previews + outputs
            })
            .sum();
        drawn * 2
    }

    /// Keys while the model list is open. Enter uses the highlighted model
    /// straight away, unless that means loading a local model into memory,
    /// which is asked about first.
    fn on_picker_key(&mut self, code: KeyCode) {
        let Mode::Picker { models, selected } = &mut self.mode else {
            return;
        };
        match code {
            KeyCode::Up | KeyCode::Char('k') => *selected = selected.saturating_sub(1),
            KeyCode::Down | KeyCode::Char('j') => {
                if *selected + 1 < models.len() {
                    *selected += 1;
                }
            }
            KeyCode::Enter => {
                let mut models = std::mem::take(models);
                let selected = *selected;
                let chosen = &models[selected];
                // A remote model runs where it is served; nothing loads here.
                let loads_here =
                    chosen.provider == Provider::LmStudio && chosen.state != ModelState::Loaded;
                if loads_here {
                    self.mode = Mode::Confirm { models, selected };
                } else {
                    self.mode = Mode::Normal;
                    self.use_model(models.swap_remove(selected));
                }
            }
            KeyCode::Esc => self.mode = Mode::Normal,
            _ => {}
        }
    }

    /// Makes `model`, which needs no loading, the one turns are sent to, and
    /// says so (or that it already was).
    fn use_model(&mut self, model: ModelInfo) {
        let in_use = matches!(&self.model_status, ModelStatus::Ready(id) if *id == model.id);
        let place = match model.provider {
            Provider::Remote => self.server_of(&model.id),
            _ => None,
        };
        self.say(match (in_use, place) {
            (true, _) => format!("already using {}", model.id),
            (false, Some(place)) => format!("using {} on {place}", model.id),
            (false, None) => format!("using {}", model.id),
        });
        let chat_only = self
            .router
            .as_ref()
            .is_some_and(|router| router.connection().lacks_tools(&model.id));
        if model.provider == Provider::Remote && chat_only {
            self.say(format!(
                "{} cannot call tools: it can chat, but not read files, edit them or run commands",
                model.id
            ));
        }
        self.remember_model(&model.id);
        self.context_length = model.context_length();
        self.model_status = ModelStatus::Ready(model.id);
    }

    /// Keys while the session list is open: Up/Down move, Enter resumes the
    /// highlighted session, Esc closes the list.
    fn on_sessions_key(&mut self, code: KeyCode) {
        let Mode::Sessions { entries, selected } = &mut self.mode else {
            return;
        };
        match code {
            KeyCode::Up | KeyCode::Char('k') => *selected = selected.saturating_sub(1),
            KeyCode::Down | KeyCode::Char('j') => {
                if *selected + 1 < entries.len() {
                    *selected += 1;
                }
            }
            KeyCode::Enter => {
                let id = entries[*selected].id.clone();
                self.mode = Mode::Normal;
                self.switch_session(&id);
            }
            KeyCode::Esc => self.mode = Mode::Normal,
            _ => {}
        }
    }

    /// Keys while asking `Load <id>? (y/n)`. Anything but y/n/Esc is ignored.
    fn on_confirm_key(&mut self, code: KeyCode) {
        let Mode::Confirm { models, selected } = &mut self.mode else {
            return;
        };
        match code {
            KeyCode::Char('y' | 'Y') => {
                // Only a local model that is not in memory gets here (see
                // `on_picker_key`), so this always loads.
                let id = models[*selected].id.clone();
                self.mode = Mode::Normal;
                self.model_status = ModelStatus::Loading(id.clone());
                self.spawn_load(id);
            }
            KeyCode::Char('n' | 'N') | KeyCode::Esc => {
                let models = std::mem::take(models);
                let selected = *selected;
                self.mode = Mode::Picker { models, selected };
            }
            _ => {}
        }
    }

    /// Keys while asking whether a tool may change things: Up/Down move (no
    /// wrap), Enter answers with the highlighted option, 1/2/3 answer with
    /// that option directly, Esc cancels the turn. Anything else is ignored,
    /// so typing ahead cannot answer by accident.
    fn on_permission_key(&mut self, code: KeyCode) {
        let Mode::Permission {
            scope, selected, ..
        } = &mut self.mode
        else {
            return;
        };
        let option = match code {
            KeyCode::Up => {
                *selected = selected.saturating_sub(1);
                return;
            }
            KeyCode::Down => {
                if *selected + 1 < PermissionOption::ALL.len() {
                    *selected += 1;
                }
                return;
            }
            KeyCode::Enter => PermissionOption::ALL[*selected],
            KeyCode::Char(digit @ '1'..='3') => {
                PermissionOption::ALL[usize::from(digit as u8 - b'1')]
            }
            // Ending the turn closes the prompt too.
            KeyCode::Esc => {
                self.cancel_turn();
                return;
            }
            _ => return,
        };
        let decision = match option {
            PermissionOption::Allow => Decision::Allow,
            PermissionOption::AlwaysAllow => {
                self.always_allowed.insert(scope.clone());
                Decision::Allow
            }
            PermissionOption::Deny => Decision::Deny,
        };
        self.mode = Mode::Normal;
        if let Some(turn) = &self.turn {
            // `update` must not wait, hence `try_send`. It fails only if the
            // turn already ended, and then nobody is waiting for the answer.
            let _ = turn.decisions.try_send(decision);
        }
    }

    /// `/login`: opens the provider list, or says why not (a turn runs, the
    /// environment's key is in charge, or there are no providers).
    fn login(&mut self) {
        if self.router.is_none() {
            self.say(NO_PROVIDERS_TEXT);
        } else if self.env_key_set() {
            self.say(ENV_KEY_TEXT);
        } else {
            self.mode = Mode::Login(LoginStep::Provider { selected: 0 });
        }
    }

    /// Keys while `/login` lists the providers: Up/Down move, Enter asks for
    /// the highlighted provider's key, Esc closes the list.
    fn on_login_provider_key(&mut self, code: KeyCode) {
        let Mode::Login(LoginStep::Provider { selected }) = &mut self.mode else {
            return;
        };
        match code {
            KeyCode::Up | KeyCode::Char('k') => *selected = selected.saturating_sub(1),
            KeyCode::Down | KeyCode::Char('j') => {
                if *selected + 1 < LOGIN_PROVIDERS.len() {
                    *selected += 1;
                }
            }
            KeyCode::Enter => {
                let id = self.next_turn;
                self.next_turn += 1;
                self.mode = Mode::Login(LoginStep::Key { id, abort: None });
                self.wipe_input();
                self.input.set_mask_char(KEY_MASK);
                self.input.set_placeholder_text(self.key_placeholder());
            }
            KeyCode::Esc => self.mode = Mode::Normal,
            _ => {}
        }
    }

    /// Keys while the input box takes a key or an address: Enter checks it,
    /// Esc gives up, everything else edits the box as in normal typing.
    fn on_login_key(&mut self, key: KeyEvent) {
        let address = matches!(self.mode, Mode::Login(LoginStep::Address { .. }));
        // While an address is being checked the box takes nothing: only Esc,
        // which gives up, does anything.
        if self.connecting() && key.code != KeyCode::Esc {
            return;
        }
        match key.code {
            KeyCode::Enter if address => self.submit_address(),
            KeyCode::Enter => self.submit_key(),
            KeyCode::Esc => {
                let was_connecting = self.connecting();
                self.end_login();
                // An address check changes nothing until it succeeds.
                if !address {
                    self.restore_saved_key();
                }
                if was_connecting {
                    self.say("connect cancelled");
                }
            }
            _ => self.on_input_key(key),
        }
    }

    /// True while `/connect` waits for the machine to answer.
    pub fn connecting(&self) -> bool {
        matches!(
            self.mode,
            Mode::Login(LoginStep::Address { abort: Some(_), .. })
        )
    }

    /// Shows or hides the input box's cursor; hidden while it takes nothing.
    fn show_cursor(&mut self, shown: bool) {
        let style = if shown {
            Style::new().add_modifier(Modifier::REVERSED)
        } else {
            Style::default()
        };
        self.input.set_cursor_style(style);
    }

    /// `/connect [address [name]]`: asks for the address of a machine that
    /// serves models in the input box, or checks `address` straight away
    /// when it is given. `name`, if given, is what the model list calls it.
    fn connect(&mut self, address: Option<&str>) {
        if self.router.is_none() {
            self.say(NO_PROVIDERS_TEXT);
            return;
        }
        let id = self.next_turn;
        self.next_turn += 1;
        self.mode = Mode::Login(LoginStep::Address { id, abort: None });
        self.wipe_input();
        self.input.set_placeholder_text(self.address_placeholder());
        if let Some(address) = address {
            self.check_address(address);
        }
    }

    /// Enter on the address step: checks the address in the box and empties
    /// the box. A blank box does nothing.
    fn submit_address(&mut self) {
        let text = self.input.lines().concat();
        let address = text.trim().to_owned();
        if address.is_empty() {
            return;
        }
        self.wipe_input();
        self.check_address(&address);
    }

    /// Starts checking the address `typed` begins with (see
    /// [`Self::spawn_address_check`]), or says why it is not one. Whatever
    /// follows the address is the machine's name. The address step stays
    /// open either way.
    fn check_address(&mut self, typed: &str) {
        // A command typed at the address prompt is meant as a command.
        if let Some(command) = typed.trim().strip_prefix('/') {
            self.end_login();
            self.run_command(command);
            return;
        }
        let Some(router) = &self.router else {
            return;
        };
        let connection = Arc::clone(router.connection());
        let (address, name) = match typed.trim().split_once(char::is_whitespace) {
            Some((address, name)) => (address, Some(name.trim().to_owned())),
            None => (typed.trim(), None),
        };
        let name = name.filter(|name| !name.is_empty());
        let address = match Address::parse(address) {
            Ok(address) => address,
            Err(err) => {
                self.say(format!("error: {err}"));
                return;
            }
        };
        self.say(format!("looking for model servers at {address}…"));
        self.scroll_up = 0;
        // The box is closed to typing until the answer comes (see
        // `on_login_key`), and says so.
        self.input
            .set_placeholder_text(format!("connecting to {address}… · Esc to cancel"));
        self.show_cursor(false);
        let id = self.next_turn;
        self.next_turn += 1;
        let abort = self.spawn_address_check(id, connection, address, name);
        if let Mode::Login(LoginStep::Address {
            id: step_id,
            abort: step_abort,
        }) = &mut self.mode
        {
            if let Some(old) = step_abort.replace(abort) {
                old.abort();
            }
            *step_id = id;
        }
    }

    /// Looks for model servers at `address` in the background (see
    /// [`remote::discover`]). If one answers, the address is saved and
    /// connected; until then nothing changes. The result arrives as
    /// [`AppEvent::ConnectResult`].
    fn spawn_address_check(
        &self,
        id: u64,
        connection: Arc<Remote>,
        address: Address,
        name: Option<String>,
    ) -> AbortHandle {
        let creds_path = self.creds_path.clone();
        let events = self.events.clone();
        let task = tokio::spawn(async move {
            let found = remote::discover(&address).await;
            let result = found.map_err(|err| format!("{err:#}")).and_then(|found| {
                let mut credentials = load_credentials(creds_path.as_deref());
                credentials.set(REMOTE, address.to_string());
                credentials.set(REMOTE_SERVERS, found.server_list());
                match &name {
                    Some(name) => credentials.set(REMOTE_NAME, name.clone()),
                    None => drop(credentials.remove(REMOTE_NAME)),
                }
                credentials
                    .save()
                    .map_err(|err| format!("a server answers but could not be saved: {err}"))?;
                let label = match &name {
                    Some(name) => format!("{name} ({address})"),
                    None => address.to_string(),
                };
                let shown = (label, found.summary());
                connection.connect_to(address, &found, name);
                Ok(shown)
            });
            // A send error means the app has quit; nobody is left to tell.
            let _ = events.send(AppEvent::ConnectResult { id, result }).await;
        });
        task.abort_handle()
    }

    /// Applies the result of an address check; results of any check but the
    /// running one are dropped. On success `/connect` ends and the model list
    /// opens, the server's models in it; on failure it says why and goes back
    /// to the normal prompt, so every command works again straight away.
    fn on_connect_result(&mut self, id: u64, result: Result<(String, String), String>) {
        let Mode::Login(LoginStep::Address { id: step_id, abort }) = &mut self.mode else {
            return;
        };
        if *step_id != id {
            return;
        }
        *abort = None;
        match result {
            Ok((address, found)) => {
                self.end_login();
                self.say(format!("connected to {address} · {found}"));
                self.spawn_list();
            }
            Err(err) => {
                // Not left waiting for another address: the box would take
                // the next thing typed, a command included, for one.
                self.end_login();
                self.say(format!("error: {err}"));
                self.say("nothing was changed · /connect to try again");
            }
        }
    }

    /// The address step's placeholder: how to enter one, or which is in use.
    fn address_placeholder(&self) -> String {
        let label = self.router.as_ref().and_then(|r| r.connection().label());
        match label {
            Some(label) => format!("connected to {label} · type a new address to replace"),
            None => ADDRESS_PLACEHOLDER.to_owned(),
        }
    }

    /// What kind of server on the connected machine runs `id`: `vLLM`,
    /// `Ollama`, `LM Studio`.
    pub fn server_kind(&self, id: &str) -> Option<String> {
        let kind = self.router.as_ref()?.connection().kind_of(id)?;
        Some(kind.to_string())
    }

    /// [`Self::server_of`], for a model the connected machine serves; `None`
    /// for a local or Claude model.
    pub fn server_of_listed(&self, id: &str) -> Option<String> {
        let router = self.router.as_ref()?;
        (router.provider_of(id) == Provider::Remote)
            .then(|| router.connection().place_of(id))
            .flatten()
    }

    /// Whether `id` is a model on the connected machine that cannot call
    /// tools, so only chats.
    pub fn chat_only(&self, id: &str) -> bool {
        let router = self.router.as_ref();
        router.is_some_and(|router| router.connection().lacks_tools(id))
    }

    /// Where on the connected machine `id` runs (`10.0.0.5:8001`, or
    /// `spark:8001` if the machine was named), if a machine is connected.
    pub fn server_of(&self, id: &str) -> Option<String> {
        self.router.as_ref()?.connection().place_of(id)
    }

    /// `/disconnect`: forgets the saved server. A model of its in use goes too.
    fn disconnect(&mut self) {
        let Some(router) = self.router.clone() else {
            self.say(NO_PROVIDERS_TEXT);
            return;
        };
        let Some(url) = router.connection().label() else {
            self.say(NOT_CONNECTED_TEXT);
            return;
        };
        let mut credentials = load_credentials(self.creds_path.as_deref());
        credentials.remove(REMOTE_SERVERS);
        credentials.remove(REMOTE_NAME);
        let saved = match credentials.remove(REMOTE) {
            true => credentials.save(),
            false => Ok(()),
        };
        router.connection().disconnect();
        if let Some(id) = self.loaded_model()
            && router.provider_of(id) == Provider::Remote
        {
            self.model_status = ModelStatus::NoModel;
            self.context_length = None;
        }
        match saved {
            Ok(()) => self.say(format!("disconnected from {url}")),
            Err(err) => self.say(format!(
                "disconnected from {url} for this run; the saved address could not be removed: {err}"
            )),
        }
    }

    /// Enter on the key step: starts checking the key in the box (see
    /// [`Self::spawn_key_check`]) and empties the box. A blank box does nothing.
    fn submit_key(&mut self) {
        let text = self.input.lines().concat();
        let key = text.trim();
        if key.is_empty() {
            return;
        }
        // A command typed at the key prompt is meant as a command.
        if let Some(command) = key.strip_prefix('/') {
            let command = command.to_owned();
            self.end_login();
            self.restore_saved_key();
            self.run_command(&command);
            return;
        }
        let Some(router) = &self.router else {
            return;
        };
        let anthropic = Arc::clone(router.anthropic());
        let key = key.to_owned();
        self.wipe_input();
        self.say("checking key…");
        self.scroll_up = 0;
        let id = self.next_turn;
        self.next_turn += 1;
        let abort = self.spawn_key_check(id, anthropic, key);
        if let Mode::Login(LoginStep::Key {
            id: step_id,
            abort: step_abort,
        }) = &mut self.mode
        {
            if let Some(old) = step_abort.replace(abort) {
                old.abort();
            }
            *step_id = id;
        }
    }

    /// Checks `key` in the background: Anthropic is signed in with it and
    /// asked for its models. If that works the key is saved; if not, the
    /// saved key (if any) is put back. The result arrives as
    /// [`AppEvent::LoginResult`], carrying the key's last four characters
    /// and never the key.
    fn spawn_key_check(
        &self,
        id: u64,
        anthropic: Arc<loops_core::anthropic::Anthropic>,
        key: String,
    ) -> AbortHandle {
        let creds_path = self.creds_path.clone();
        let events = self.events.clone();
        let task = tokio::spawn(async move {
            let tail = key_tail(&key);
            anthropic.set_key(Some(key.clone()));
            let checked = match tokio::time::timeout(HTTP_TIMEOUT, anthropic.list_models()).await {
                Ok(Ok(_)) => Ok(()),
                Ok(Err(err)) => Err(format!("{err:#}")),
                Err(_) => Err(format!(
                    "Anthropic did not answer within {}s",
                    HTTP_TIMEOUT.as_secs()
                )),
            };
            let mut credentials = load_credentials(creds_path.as_deref());
            let result = checked.and_then(|()| {
                credentials.set(ANTHROPIC, key);
                credentials
                    .save()
                    .map_err(|err| format!("the key works but could not be saved: {err}"))
            });
            let result = match result {
                Ok(()) => Ok(tail),
                Err(err) => {
                    // Back to what is saved, so memory and file agree.
                    let saved = load_credentials(creds_path.as_deref());
                    anthropic.set_key(saved.get(ANTHROPIC).map(str::to_owned));
                    Err(err)
                }
            };
            // A send error means the app has quit; nobody is left to tell.
            let _ = events.send(AppEvent::LoginResult { id, result }).await;
        });
        task.abort_handle()
    }

    /// Applies the result of a key check; results of any check but the
    /// running one (e.g. abandoned with Esc) are dropped. On success `/login`
    /// ends; on failure it says why and waits for another key.
    fn on_login_result(&mut self, id: u64, result: Result<String, String>) {
        let Mode::Login(LoginStep::Key { id: step_id, abort }) = &mut self.mode else {
            return;
        };
        if *step_id != id {
            return;
        }
        *abort = None;
        match result {
            Ok(tail) => {
                self.end_login();
                let place = self
                    .creds_file()
                    .map_or("nowhere".to_owned(), |path| home_relative(&path));
                self.say(format!("key accepted · ending …{tail} · saved to {place}"));
            }
            Err(err) => {
                self.input.set_placeholder_text(self.key_placeholder());
                self.say(format!("error: {err}"));
            }
        }
    }

    /// Leaves `/login`: stops any check, empties and unmasks the box, and
    /// goes back to normal typing.
    fn end_login(&mut self) {
        if let Mode::Login(
            LoginStep::Key {
                abort: Some(abort), ..
            }
            | LoginStep::Address {
                abort: Some(abort), ..
            },
        ) = &self.mode
        {
            abort.abort();
        }
        self.mode = Mode::Normal;
        self.wipe_input();
        self.input.clear_mask_char();
        self.input.set_placeholder_text(PLACEHOLDER);
        self.show_cursor(true);
    }

    /// After a check was abandoned: signs Anthropic in with the saved key
    /// again (or out, if none), since the check may have swapped in the key
    /// being checked.
    fn restore_saved_key(&self) {
        let Some(router) = &self.router else {
            return;
        };
        let saved = load_credentials(self.creds_path.as_deref());
        router
            .anthropic()
            .set_key(saved.get(ANTHROPIC).map(str::to_owned));
    }

    /// The key step's placeholder: how to enter a key, or which key is in use.
    fn key_placeholder(&self) -> String {
        let tail = self
            .router
            .as_ref()
            .and_then(|router| router.anthropic().key_tail());
        match tail {
            Some(tail) => format!("signed in · key ending …{tail} · paste a new key to replace"),
            None => KEY_PLACEHOLDER.to_owned(),
        }
    }

    /// `/logout`: forgets the saved Anthropic key and signs out. A Claude
    /// model in use goes too. Refused while the environment's key is in charge.
    fn logout(&mut self) {
        let Some(router) = self.router.clone() else {
            self.say(NO_PROVIDERS_TEXT);
            return;
        };
        if self.env_key_set() {
            self.say(ENV_KEY_TEXT);
            return;
        }
        let mut credentials = load_credentials(self.creds_path.as_deref());
        credentials.remove(ANTHROPIC);
        let saved = credentials.save();
        router.anthropic().set_key(None);
        if let Some(id) = self.loaded_model()
            && router.provider_of(id) == Provider::Anthropic
        {
            self.model_status = ModelStatus::NoModel;
            self.context_length = None;
        }
        match saved {
            Ok(()) => self.say("signed out of Anthropic"),
            Err(err) => self.say(format!(
                "signed out of Anthropic for this run; the saved key could not be removed: {err}"
            )),
        }
    }

    /// Whether `ANTHROPIC_API_KEY` holds a key (or tests say it does).
    fn env_key_set(&self) -> bool {
        self.env_key_override.unwrap_or_else(auth::env_key_set)
    }

    /// The file `/login` saves keys in, if there is one.
    fn creds_file(&self) -> Option<PathBuf> {
        if self.creds_path.is_some() {
            return self.creds_path.clone();
        }
        Credentials::path()
    }

    /// Who serves `id`, as the router knows it, else by its name.
    fn provider_of(&self, id: &str) -> Provider {
        match &self.router {
            Some(router) => router.provider_of(id),
            None => Provider::of_model(id),
        }
    }

    /// Empties the input box and forgets what it held: its undo history and
    /// its cut text, which could hold a key.
    fn wipe_input(&mut self) {
        self.input.clear();
        let histories = self.input.max_histories();
        self.input.set_max_histories(histories);
        self.input.set_yank_text("");
    }

    /// Shows the notices the router gathered (a provider that failed while
    /// another worked).
    fn say_notices(&mut self) {
        let notices = self
            .router
            .as_ref()
            .map(|router| router.take_notices())
            .unwrap_or_default();
        for notice in notices {
            self.say(notice);
        }
    }

    /// Takes the input box contents and either runs a command or sends a message.
    /// A message that cannot be sent yet stays in the box; one that is an
    /// API key is never sent.
    fn submit(&mut self) {
        let text = self.input.lines().join("\n");
        let text = text.trim();
        if text.is_empty() {
            return;
        }

        if let Some(command) = text.strip_prefix('/') {
            self.run_command(command);
        } else if looks_like_api_key(text) {
            self.say(KEY_IN_CHAT_TEXT);
            self.wipe_input();
        } else if !self.send(text) {
            return;
        }
        self.input.clear();
        // Whatever was just sent or asked for shows at the bottom.
        self.scroll_up = 0;
    }

    /// Records `text` as a user message and starts a turn.
    /// Returns false, sending nothing, if no model is ready or a turn (or
    /// `/compact`) is running.
    fn send(&mut self, text: &str) -> bool {
        if self.busy() {
            return false;
        }
        let Some(model) = self.ready_model() else {
            return false;
        };

        self.conversation.push(Message::new(Role::User, text));
        let start = self.conversation.messages().len() - 1;
        let history = self.conversation.clone();
        self.conversation.push(Message::new(Role::Assistant, ""));
        self.model_status = ModelStatus::Busy(model.clone());
        self.session_model = Some(model.clone());
        self.spawn_turn(model, history, start);
        true
    }

    /// The id of the model ready to be sent a request, or `None` after saying
    /// why there is none (loading, unloading, or nothing loaded).
    fn ready_model(&mut self) -> Option<String> {
        match &self.model_status {
            ModelStatus::Ready(id) => Some(id.clone()),
            ModelStatus::Loading(id) => {
                self.say(format!("{id} is still loading"));
                None
            }
            ModelStatus::Unloading(_) => {
                self.say(UNLOADING_TEXT);
                None
            }
            _ => {
                self.say("no model loaded; use /model");
                None
            }
        }
    }

    /// Runs a slash command. `command` is the text after the `/`.
    fn run_command(&mut self, command: &str) {
        let mut words = command.split_whitespace();
        let name = words.next().unwrap_or("");
        let arg = words.next();
        // Everything after the command, for one that takes more than a word.
        let rest = command.trim_start().strip_prefix(name).map(str::trim);
        let rest = rest.filter(|rest| !rest.is_empty());
        match name {
            "quit" | "exit" => self.quit(),
            "help" => self.say(HELP_TEXT),
            // Only reads state, so it works while a turn runs.
            "context" => self.say(self.context_report()),
            // Settings for the next request, so they work while a turn runs.
            "think" => self.think(arg),
            "max-tokens" => self.max_tokens(arg),
            "model" | "unload" | "clear" | "new" | "compact" | "sessions" | "login" | "logout"
            | "connect" | "disconnect" | "browser" | "computer"
                if self.busy() =>
            {
                self.say(BUSY_TEXT);
            }
            "login" => self.login(),
            "logout" => self.logout(),
            "connect" => self.connect(rest),
            "disconnect" => self.disconnect(),
            "model" if self.is_unloading() => self.say(UNLOADING_TEXT),
            "model" => self.spawn_list(),
            "unload" => self.unload(),
            "clear" | "new" => self.start_new_session(),
            "sessions" => self.open_sessions(),
            "compact" => self.compact(),
            "browser" => self.browser(arg),
            "computer" => self.computer(arg),
            _ => self.say(format!("unknown command: /{name}")),
        }
    }

    /// `/quit`, Ctrl+C: ends a running turn as Esc would (so what is saved
    /// can be sent again), saves the session, and asks the main loop to stop.
    fn quit(&mut self) {
        self.cancel_turn();
        self.end_compaction();
        self.save_session();
        self.should_quit = true;
    }

    /// `/clear` and `/new`: saves the current session and starts another
    /// with an empty conversation. The model stays loaded and tools the user
    /// always-allowed stay allowed. Refused while a turn runs.
    fn start_new_session(&mut self) {
        self.save_session();
        self.clear();
        self.session_id = SessionStore::new_id();
        self.session_created = unix_now();
        self.session_model = None;
        self.session_title.clear();
        self.save_failed = false;
    }

    /// `/sessions`: opens the list of this directory's saved sessions, or
    /// says why there is nothing to list.
    fn open_sessions(&mut self) {
        let Some(store) = &self.sessions else {
            self.say(SESSIONS_OFF_TEXT);
            return;
        };
        match store.list() {
            Ok(entries) if entries.is_empty() => self.say(NO_SESSIONS_TEXT),
            Ok(entries) => {
                self.mode = Mode::Sessions {
                    entries,
                    selected: 0,
                };
            }
            Err(err) => self.say(format!("error: sessions could not be listed: {err}")),
        }
    }

    /// `loops --resume [id]`: switches to session `id`, or to the latest
    /// one of this directory, saying why when there is none.
    pub fn resume(&mut self, id: Option<&str>) {
        if let Some(id) = id {
            self.switch_session(id);
            return;
        }
        let Some(store) = &self.sessions else {
            self.say(SESSIONS_OFF_TEXT);
            return;
        };
        match store.latest() {
            Ok(Some(latest)) => self.switch_session(&latest.id),
            Ok(None) => self.say(NO_SESSIONS_TEXT),
            Err(err) => self.say(format!("error: sessions could not be listed: {err}")),
        }
    }

    /// Saves the current session and makes session `id` current: its
    /// messages and display state replace the transcript. Switching to the
    /// current session changes nothing; a session that cannot be loaded is
    /// reported and the current one stays.
    pub fn switch_session(&mut self, id: &str) {
        if id == self.session_id {
            return;
        }
        let Some(store) = &self.sessions else {
            self.say(SESSIONS_OFF_TEXT);
            return;
        };
        let session = match store.load(id) {
            Ok(Some(session)) => session,
            Ok(None) => {
                self.say(format!("no session {id}"));
                return;
            }
            Err(err) => {
                self.say(format!("error: session {id} could not be loaded: {err}"));
                return;
            }
        };
        self.save_session();
        self.clear();
        let view: View = serde_json::from_value(session.view).unwrap_or_default();
        self.tool_outcomes = view.tool_outcomes;
        self.tool_previews = view.tool_previews;
        self.tool_outputs = view.tool_outputs;
        self.reply_ends = view.reply_ends.into_iter().collect();
        let count = session.messages.len();
        self.conversation.replace_all(session.messages);
        self.session_id = session.id;
        self.session_created = session.created;
        self.session_model = session.model;
        self.session_title = session.title;
        self.save_failed = false;
        self.scroll_up = 0;
        let title = if self.session_title.is_empty() {
            "(untitled)"
        } else {
            &self.session_title
        };
        self.say(format!("resumed \"{title}\" ({count} messages)"));
        // With no model in use, go back to the one this session ran on.
        if self.model_status == ModelStatus::NoModel
            && let Some(id) = self.session_model.clone()
        {
            self.spawn_restore(id);
        }
    }

    /// Writes the current session to the store. Does nothing when sessions
    /// are off or nobody has typed a message yet; a failure is said once
    /// per session.
    fn save_session(&mut self) {
        let Some(store) = &self.sessions else {
            return;
        };
        let messages = self.conversation.messages();
        if !messages.iter().any(|m| m.role == Role::User) {
            return;
        }
        if self.session_title.is_empty() {
            self.session_title = title_from(messages);
        }
        let mut reply_ends: Vec<(usize, ReplyEnd)> =
            self.reply_ends.iter().map(|(i, end)| (*i, *end)).collect();
        reply_ends.sort_by_key(|(i, _)| *i);
        let view = View {
            tool_outcomes: self.tool_outcomes.clone(),
            tool_previews: self.tool_previews.clone(),
            tool_outputs: self.tool_outputs.clone(),
            reply_ends,
        };
        let session = Session {
            id: self.session_id.clone(),
            title: self.session_title.clone(),
            model: self.session_model.clone(),
            cwd: self.cwd.display().to_string(),
            created: self.session_created,
            updated: unix_now(),
            messages: messages.to_vec(),
            view: serde_json::to_value(view).unwrap_or_default(),
        };
        if let Err(err) = store.save(&session)
            && !self.save_failed
        {
            self.save_failed = true;
            self.say(format!("session not saved: {err}"));
        }
    }

    /// Forgets the conversation and its display state, so the next message
    /// starts fresh. Only what was said goes.
    fn clear(&mut self) {
        self.conversation = Conversation::new();
        self.reply_ends.clear();
        self.tool_outcomes.clear();
        self.tool_previews.clear();
        self.tool_outputs.clear();
        // The next request starts from an empty conversation.
        self.usage = None;
    }

    /// `/compact`: starts summarising the conversation in the background (see
    /// the module docs); the result arrives as [`AppEvent::Compacted`].
    /// Refused while no model is ready. A conversation with nothing to
    /// compact fails in the task, which says so.
    fn compact(&mut self) {
        let Some(model) = self.ready_model() else {
            return;
        };
        let id = self.next_turn;
        self.next_turn += 1;
        let agent = Arc::clone(&self.agent);
        let events = self.events.clone();
        let options = self.turn_options();
        let mut conversation = self.conversation.clone();
        self.model_status = ModelStatus::Busy(model.clone());
        let task = tokio::spawn(async move {
            let result = agent
                .compact(&model, &mut conversation, &options)
                .await
                .map(|report| (conversation, report))
                .map_err(|err| format!("{err:#}"));
            // A send error means the app has quit; nobody is left to tell.
            let _ = events.send(AppEvent::Compacted { turn: id, result }).await;
        });
        self.compaction = Some(Compaction {
            id,
            start: self.conversation.messages().len(),
            abort: task.abort_handle(),
        });
    }

    /// Applies the result of `/compact`; results of any compaction but the
    /// running one (e.g. cancelled with Esc) are dropped. On success the
    /// compacted conversation replaces the transcript, as `/clear` would,
    /// keeping harness lines said while it ran.
    fn on_compacted(&mut self, id: u64, result: Result<(Conversation, CompactReport), String>) {
        if self.compaction.as_ref().is_none_or(|c| c.id != id) {
            return;
        }
        let Some(compaction) = self.end_compaction() else {
            return;
        };
        let (conversation, report) = match result {
            Ok(done) => done,
            // The model stays loaded, so the status bar stays as it is.
            Err(err) => {
                self.say(format!("error: {err}"));
                return;
            }
        };
        let said: Vec<Message> = self
            .conversation
            .messages()
            .iter()
            .skip(compaction.start)
            .filter(|m| m.role == Role::Harness)
            .cloned()
            .collect();
        // The summary becomes the first user message; the title stays what
        // the user first asked.
        if self.session_title.is_empty() {
            self.session_title = title_from(self.conversation.messages());
        }
        self.clear();
        self.conversation = conversation;
        self.scroll_up = 0;
        for message in said {
            self.conversation.push(message);
        }
        self.say(format!(
            "compacted: about {} → {} tokens",
            thousands(report.before),
            thousands(report.after)
        ));
        self.save_session();
    }

    /// Esc while `/compact` runs: stop it; the conversation stays as it was.
    fn cancel_compaction(&mut self) {
        if self.end_compaction().is_some() {
            self.say("compaction cancelled");
        }
    }

    /// Stops the compaction task (harmless if it already finished) and puts
    /// the status back to `Ready`. Returns the compaction, if one was running.
    fn end_compaction(&mut self) -> Option<Compaction> {
        let compaction = self.compaction.take()?;
        compaction.abort.abort();
        if let ModelStatus::Busy(id) = &self.model_status {
            self.model_status = ModelStatus::Ready(id.clone());
        }
        Some(compaction)
    }

    /// `/think`: says the thinking level, or sets it from `level`.
    fn think(&mut self, level: Option<&str>) {
        let Some(level) = level else {
            self.say(format!(
                "thinking: {} (off, low, medium, high, or default)",
                self.thinking
            ));
            return;
        };
        match Thinking::parse(level) {
            Some(thinking) => {
                self.thinking = thinking;
                self.say(format!("thinking: {thinking}"));
            }
            None => self.say(format!("unknown thinking level: {level}")),
        }
    }

    /// `/computer`: says whether the model has the screen tools, or with `on`
    /// or `off` gives or takes them (see [`loops_core::desktop`]). They are
    /// off at the start of every run, and turning them on is the one time
    /// the person is asked: after it, nothing the model does on the screen
    /// asks. Nothing moves until the model first uses a tool. Both change
    /// what the next request offers, so they wait for a running turn.
    fn computer(&mut self, switch: Option<&str>) {
        let on = match switch.map(str::to_ascii_lowercase).as_deref() {
            None if self.computer_on => return self.say(COMPUTER_ON_TEXT),
            None => return self.say(COMPUTER_OFF_TEXT),
            Some("on") => true,
            Some("off") => false,
            Some(other) => return self.say(format!("not on or off: {other}")),
        };
        if !on {
            if self.computer_on {
                self.agent = Arc::clone(&self.plain_agent);
                self.computer_on = false;
            }
            return self.say(COMPUTER_OFF_TEXT);
        }
        if self.computer_on {
            return self.say(COMPUTER_ON_TEXT);
        }
        let desktop = match Desktop::new() {
            Ok(desktop) => Arc::new(desktop),
            Err(err) => return self.say(format!("{err:#}")),
        };
        self.agent = Arc::new(self.plain_agent.with_desktop(desktop));
        self.computer_on = true;
        if std::mem::take(&mut self.browser_on) {
            self.say("browser tools off: computer use takes their place");
        }
        self.say(COMPUTER_ON_TEXT);
    }

    /// `/browser`: says whether the model has the browser tools, or with `on`
    /// or `off` gives or takes them (see [`loops_core::browser`]). They are
    /// off at the start of every run. Turning them on starts nothing: Chrome
    /// opens when the model first uses it. Turning them off closes it. Both
    /// change what the next request offers, so they wait for a running turn.
    fn browser(&mut self, switch: Option<&str>) {
        let on = match switch.map(str::to_ascii_lowercase).as_deref() {
            None if self.browser_on => return self.say(BROWSER_ON_TEXT),
            None => return self.say(BROWSER_OFF_TEXT),
            Some("on") => true,
            Some("off") => false,
            Some(other) => return self.say(format!("not on or off: {other}")),
        };
        if !on {
            if self.browser_on {
                // Dropping the agent drops its browser, which closes Chrome.
                self.agent = Arc::clone(&self.plain_agent);
                self.browser_on = false;
            }
            return self.say(BROWSER_OFF_TEXT);
        }
        if self.browser_on {
            return self.say(BROWSER_ON_TEXT);
        }
        let Some(chrome) = browser::find_chrome() else {
            return self.say(format!(
                "no Chrome found: install it, or set {} to a Chrome or Chromium program",
                browser::CHROME_ENV
            ));
        };
        let Some(profile) = browser::default_profile() else {
            return self.say("the browser needs a home directory for its profile; there is none");
        };
        let browser = Arc::new(Browser::new(chrome, profile, false));
        self.agent = Arc::new(self.plain_agent.with_browser(browser));
        self.browser_on = true;
        if std::mem::take(&mut self.computer_on) {
            self.say("computer use off: the browser tools take its place");
        }
        self.say(BROWSER_ON_TEXT);
    }

    /// `/max-tokens`: says the reply cap, or sets it from `value` (`off`
    /// clears it).
    fn max_tokens(&mut self, value: Option<&str>) {
        match value {
            None => {}
            Some(off) if off.eq_ignore_ascii_case("off") => self.max_output_tokens = None,
            Some(n) => match n.parse::<u64>() {
                Ok(n) if n > 0 => self.max_output_tokens = Some(n),
                _ => {
                    self.say(format!(
                        "not a reply cap: {n} (give a whole number above 0, or off)"
                    ));
                    return;
                }
            },
        }
        self.say(self.reply_cap());
    }

    /// `reply cap: none` or `reply cap: 2,048 tokens`.
    fn reply_cap(&self) -> String {
        match self.max_output_tokens {
            Some(n) => format!("reply cap: {} tokens", thousands(n)),
            None => "reply cap: none".to_owned(),
        }
    }

    /// `/context`: how much of the model's window the conversation fills, from
    /// the last request's usage and the loaded model's context length, then
    /// the limits the next request goes out with, then the project
    /// instructions sent with it.
    fn context_report(&self) -> String {
        let instructions = match &self.instructions {
            Some(described) => format!("instructions: {described}"),
            None => format!("instructions: none (no {INSTRUCTIONS_FILE} in the working directory)"),
        };
        let session = match &self.sessions {
            Some(store) => format!(
                "session: {} ({} messages, {})",
                self.session_id,
                self.conversation.messages().len(),
                store.dir().display()
            ),
            None => format!(
                "session: {} (not saved: no home directory)",
                self.session_id
            ),
        };
        format!("{}\n{instructions}\n{session}", self.window_report())
    }

    /// The window and settings lines of [`Self::context_report`].
    fn window_report(&self) -> String {
        let settings = format!("thinking: {}, {}", self.thinking, self.reply_cap());
        let Some(model) = self.loaded_model() else {
            return format!("context: no model loaded\n{settings}");
        };
        let Some(usage) = self.usage else {
            let first = match self.context_length {
                Some(window) => format!(
                    "context: nothing sent yet; the window is {} tokens ({model})",
                    thousands(window)
                ),
                None => format!("context: nothing sent yet; the window size is unknown ({model})"),
            };
            return format!("{first}\n{settings}");
        };
        let used = usage.prompt_tokens + usage.completion_tokens;
        let first = match self.context_length {
            Some(window) if used > window => format!(
                "context: {} of {} tokens used (over the window by {})",
                thousands(used),
                thousands(window),
                thousands(used - window)
            ),
            Some(window) => format!(
                "context: {} of {} tokens used ({}%), {} left",
                thousands(used),
                thousands(window),
                // Rounded to the nearest percent.
                (used * 100 + window / 2) / window.max(1),
                thousands(window - used)
            ),
            None => format!(
                "context: {} tokens used of an unknown window",
                thousands(used)
            ),
        };
        format!(
            "{first}\nlast request: {} prompt + {} reply ({model})\n{settings}",
            thousands(usage.prompt_tokens),
            thousands(usage.completion_tokens)
        )
    }

    /// Id of the model that is loaded (ready, busy, or still unloading).
    fn loaded_model(&self) -> Option<&str> {
        match &self.model_status {
            ModelStatus::Ready(id) | ModelStatus::Busy(id) | ModelStatus::Unloading(id) => Some(id),
            _ => None,
        }
    }

    /// `/unload`: starts unloading the ready model. Refused while a model is
    /// loading or unloading; says so if nothing is loaded.
    fn unload(&mut self) {
        match &self.model_status {
            ModelStatus::Ready(id) if self.provider_of(id) != Provider::LmStudio => {
                self.say(format!("nothing to unload: {id} runs remotely"));
            }
            ModelStatus::Ready(id) => {
                let id = id.clone();
                self.model_status = ModelStatus::Unloading(id.clone());
                self.spawn_unload(id);
            }
            ModelStatus::Loading(id) => self.say(format!("{id} is still loading")),
            ModelStatus::Unloading(_) => self.say(UNLOADING_TEXT),
            _ => self.say("no model loaded"),
        }
    }

    /// True while `/unload` runs.
    fn is_unloading(&self) -> bool {
        matches!(self.model_status, ModelStatus::Unloading(_))
    }

    /// Applies the result of a background model task.
    fn on_model(&mut self, event: ModelEvent) {
        if matches!(
            event,
            ModelEvent::ServerReady(_)
                | ModelEvent::ModelsListed(_)
                | ModelEvent::ListFailed(_)
                | ModelEvent::Restored(_)
        ) {
            self.say_notices();
        }
        match event {
            ModelEvent::ServerReady(Some(model)) => {
                self.context_length = model.context_length();
                self.model_status = ModelStatus::Ready(model.id);
            }
            ModelEvent::ServerReady(None) => {
                self.context_length = None;
                self.model_status = ModelStatus::NoModel;
                // Nothing is loaded here; the model in use last time may
                // still be there to use (one on another machine, say).
                let last = load_credentials(self.creds_path.as_deref());
                if let Some(id) = last.get(LAST_MODEL) {
                    self.spawn_restore(id.to_owned());
                }
            }
            // Picked up only if nothing was chosen while it was looked for.
            ModelEvent::Restored(Some(model)) if self.model_status == ModelStatus::NoModel => {
                self.use_model(model);
            }
            ModelEvent::Restored(_) => {}
            // Asked for before the turn started; loading now would pull the model away.
            ModelEvent::ModelsListed(_) if self.busy() => self.say(BUSY_TEXT),
            // Asked for before `/unload`; a load now would race it.
            ModelEvent::ModelsListed(_) if self.is_unloading() => self.say(UNLOADING_TEXT),
            // Asked for before `/login`; the list would take the box away
            // from the key being typed. `/model` opens it again.
            ModelEvent::ModelsListed(_) if matches!(self.mode, Mode::Login(_)) => {}
            ModelEvent::ModelsListed(models) if models.is_empty() => {
                self.say("no chat models found in LM Studio");
            }
            ModelEvent::ModelsListed(models) => {
                // Start on the model in use, else on one in memory, so Enter
                // straight away changes nothing.
                let in_use = self.loaded_model();
                let selected = models
                    .iter()
                    .position(|m| Some(m.id.as_str()) == in_use)
                    .or_else(|| models.iter().position(|m| m.state == ModelState::Loaded))
                    .unwrap_or(0);
                self.mode = Mode::Picker { models, selected };
            }
            // `usage` stays: the conversation is the same, only the window changes.
            ModelEvent::Loaded(model) => {
                self.say(format!("loaded {}", model.id));
                self.remember_model(&model.id);
                self.context_length = model.context_length();
                self.model_status = ModelStatus::Ready(model.id);
            }
            ModelEvent::Unloaded(id) => {
                self.say(format!("unloaded {id}"));
                self.context_length = None;
                self.model_status = ModelStatus::NoModel;
            }
            // `lms unload` failed or the server still lists the model, so it
            // is most likely still loaded and usable.
            ModelEvent::UnloadFailed(err) => {
                if let ModelStatus::Unloading(id) = &self.model_status {
                    self.model_status = ModelStatus::Ready(id.clone());
                }
                self.say(format!("error: {err}"));
            }
            // A failed listing changes nothing about what is loaded, so the
            // status bar keeps telling the truth and only the transcript reports it.
            ModelEvent::ListFailed(err) => self.say(format!("error: {err}")),
            ModelEvent::ServerFailed(err) | ModelEvent::LoadFailed(err) => self.fail(err),
        }
    }

    /// Applies progress of a turn. Events for any turn but the current one
    /// (e.g. queued before an Esc) are dropped.
    fn on_turn(&mut self, id: u64, event: TurnEvent) {
        if self.turn.as_ref().is_none_or(|turn| turn.id != id) {
            return;
        }
        match event {
            TurnEvent::Agent(event) => self.mirror(event),
            TurnEvent::Finished(conversation) => self.finish_turn(conversation),
        }
    }

    /// Shows one agent event in the transcript while the turn runs.
    fn mirror(&mut self, event: AgentEvent) {
        if let AgentEvent::ReplyCutOff { attempt, max } = event {
            // The reply keeps its text; the continuation is appended to it.
            self.say(format!(
                "reply cut off at the output limit; asking the model to continue ({attempt}/{max})"
            ));
            return;
        }
        let Some(turn) = self.turn.as_mut() else {
            return;
        };
        // Text after a round that asked for tools belongs to a new reply.
        let asked_for_tools = self
            .conversation
            .messages()
            .get(turn.reply)
            .is_some_and(|reply| !reply.tool_calls.is_empty());
        if asked_for_tools && matches!(event, AgentEvent::Thinking | AgentEvent::Text(_)) {
            self.conversation.push(Message::new(Role::Assistant, ""));
            turn.reply = self.conversation.messages().len() - 1;
        }
        let Some(reply) = self.conversation.get_mut(turn.reply) else {
            return;
        };
        match event {
            // The empty reply already draws as `thinking…` (see `waiting_reply`).
            AgentEvent::Thinking => {}
            AgentEvent::Text(text) => reply.content.push_str(&text),
            AgentEvent::ToolStarted {
                id,
                name,
                arguments,
            } => {
                reply.tool_calls.push(ToolCall {
                    id,
                    name,
                    arguments,
                });
            }
            AgentEvent::PermissionRequested {
                id,
                name,
                preview,
                scope,
                ..
            } => {
                self.tool_previews.insert(id.clone(), preview);
                if self.always_allowed.contains(&scope) {
                    // See `on_permission_key` for why the result is ignored.
                    let _ = turn.decisions.try_send(Decision::Allow);
                } else {
                    self.mode = Mode::Permission {
                        id,
                        name,
                        scope,
                        selected: 0,
                    };
                }
            }
            AgentEvent::ToolFinished {
                id,
                name,
                summary,
                is_error,
                output,
            } => {
                // An error's summary already says what went wrong, and a
                // declined call's output is only the refusal the model reads.
                if name == "bash" && !is_error {
                    self.tool_outputs.insert(id.clone(), output);
                }
                let outcome = ToolOutcome { summary, is_error };
                self.tool_outcomes.insert(id, outcome);
                turn.round_started = Instant::now();
            }
            AgentEvent::Usage {
                prompt_tokens,
                completion_tokens,
            } => {
                self.usage = Some(Usage {
                    prompt_tokens,
                    completion_tokens,
                });
            }
            // Said above, before the reply is borrowed.
            AgentEvent::ReplyCutOff { .. } => {}
            // `Finished` follows, carrying the conversation.
            AgentEvent::TurnDone => {}
            AgentEvent::TurnFailed(err) => self.say(format!("error: {err}")),
        }
    }

    /// The turn task finished: its conversation replaces the mirror. Harness
    /// lines said during the turn (e.g. its error) move to the end.
    fn finish_turn(&mut self, conversation: Conversation) {
        let Some(turn) = self.end_turn() else {
            return;
        };
        let said: Vec<Message> = self.conversation.messages()[turn.start + 1..]
            .iter()
            .filter(|m| m.role == Role::Harness)
            .cloned()
            .collect();
        self.conversation = conversation;

        let last = self.conversation.messages().len() - 1;
        let answer = &self.conversation.messages()[last];
        if last > turn.start
            && answer.role == Role::Assistant
            && answer.content.is_empty()
            && answer.tool_calls.is_empty()
        {
            self.reply_ends.insert(last, ReplyEnd::Empty);
        }
        for message in said {
            self.conversation.push(message);
        }
        self.save_session();
    }

    /// Esc while a turn runs: stop it and keep the text that arrived, marked
    /// cancelled. The turn's tool calls go too: their results were in the
    /// agent's copy, and a call without its result cannot be sent again.
    fn cancel_turn(&mut self) {
        let Some(turn) = self.end_turn() else {
            return;
        };
        let mut reply = turn.reply;
        for i in (turn.start + 1..=turn.reply).rev() {
            let Some(message) = self.conversation.get_mut(i) else {
                continue;
            };
            if message.role != Role::Assistant {
                continue;
            }
            message.tool_calls.clear();
            // Earlier rounds that only asked for tools have nothing left to show.
            if message.content.is_empty() && i != turn.reply {
                self.conversation.remove(i);
                reply -= 1;
            }
        }
        self.reply_ends.insert(reply, ReplyEnd::Cancelled);
        // The task's `Finished` is dropped as stale, so `finish_turn` does
        // not run: save here.
        self.save_session();
    }

    /// Stops the turn's task (harmless if it already finished), closes its
    /// permission prompt if one is open, and puts the status back to `Ready`.
    /// Returns the turn, if one was running.
    fn end_turn(&mut self) -> Option<Turn> {
        let turn = self.turn.take()?;
        turn.abort.abort();
        if matches!(self.mode, Mode::Permission { .. }) {
            self.mode = Mode::Normal;
        }
        // A failed or cancelled turn leaves the model loaded.
        if let ModelStatus::Busy(id) = &self.model_status {
            self.model_status = ModelStatus::Ready(id.clone());
        }
        Some(turn)
    }

    /// Shows a failure: short form in the status bar, full text in the transcript.
    fn fail(&mut self, err: String) {
        let first_line = err.lines().next().unwrap_or_default();
        let short = if first_line.chars().count() > STATUS_ERROR_CHARS {
            let cut: String = first_line.chars().take(STATUS_ERROR_CHARS - 1).collect();
            format!("{cut}…")
        } else {
            first_line.to_owned()
        };
        self.model_status = ModelStatus::Error(short);
        self.say(format!("error: {err}"));
    }

    /// Looks for `id`, a model in use before, among the backend's models; the
    /// answer arrives as `Restored`. It is offered back only if using it
    /// loads nothing here: a model on another machine or Claude, or a local
    /// one still in memory.
    fn spawn_restore(&self, id: String) {
        let backend = Arc::clone(&self.agent.backend);
        self.spawn(async move {
            let models = backend.list_models().await.unwrap_or_default();
            let ready = |m: &ModelInfo| {
                m.id == id && (m.provider != Provider::LmStudio || m.state == ModelState::Loaded)
            };
            ModelEvent::Restored(models.into_iter().find(ready))
        });
    }

    /// Saves `id` as the model in use, for the next start to pick up. Not
    /// being able to save it only costs that convenience, so errors pass.
    fn remember_model(&self, id: &str) {
        let mut saved = load_credentials(self.creds_path.as_deref());
        if saved.get(LAST_MODEL) != Some(id) {
            saved.set(LAST_MODEL, id);
            let _ = saved.save();
        }
    }

    /// Asks the backend for its models; the answer arrives as `ModelsListed`.
    fn spawn_list(&self) {
        let backend = Arc::clone(&self.agent.backend);
        self.spawn(async move {
            match backend.list_models().await {
                Ok(models) => ModelEvent::ModelsListed(models),
                Err(err) => ModelEvent::ListFailed(format!("{err:#}")),
            }
        });
    }

    /// Asks the backend to load `id`; the answer arrives as `Loaded` or `LoadFailed`.
    fn spawn_load(&self, id: String) {
        let backend = Arc::clone(&self.agent.backend);
        self.spawn(async move {
            match backend.load_model(&id).await {
                Ok(model) => ModelEvent::Loaded(model),
                Err(err) => ModelEvent::LoadFailed(format!("{err:#}")),
            }
        });
    }

    /// Asks the backend to unload `id`; the answer arrives as `Unloaded` or `UnloadFailed`.
    fn spawn_unload(&self, id: String) {
        let backend = Arc::clone(&self.agent.backend);
        self.spawn(async move {
            match backend.unload_model(&id).await {
                Ok(()) => ModelEvent::Unloaded(id),
                Err(err) => ModelEvent::UnloadFailed(format!("{err:#}")),
            }
        });
    }

    /// Runs the agent on `history`, whose message at `start` is the user's, in
    /// the background. Its events arrive as [`AppEvent::Turn`]s, `Finished` last.
    fn spawn_turn(&mut self, model: String, history: Conversation, start: usize) {
        let id = self.next_turn;
        self.next_turn += 1;
        let agent = Arc::clone(&self.agent);
        let events = self.events.clone();
        let (decisions, answers) = mpsc::channel(4);
        let options = self.turn_options();
        let task = tokio::spawn(async move {
            let send = |event| events.send(AppEvent::Turn { turn: id, event });
            let (sink, mut progress) = mpsc::channel(64);
            let forward = async {
                while let Some(event) = progress.recv().await {
                    if send(TurnEvent::Agent(event)).await.is_err() {
                        // The app has quit; nobody is left to tell.
                        break;
                    }
                }
            };
            let mut conversation = history;
            // `run_turn` owns `sink` and drops it when it returns, which ends
            // `forward`. Its error was already sent as `TurnFailed`.
            let turn = agent.run_turn(&model, &mut conversation, sink, answers, &options);
            let (_, ()) = tokio::join!(turn, forward);
            let _ = send(TurnEvent::Finished(conversation)).await;
        });
        self.turn = Some(Turn {
            id,
            start,
            reply: start + 1,
            round_started: Instant::now(),
            abort: task.abort_handle(),
            decisions,
        });
    }

    /// The limits the next request goes out with: the loaded model's window
    /// and the `/think` and `/max-tokens` settings.
    fn turn_options(&self) -> TurnOptions {
        TurnOptions {
            context_length: self.context_length,
            max_output_tokens: self.max_output_tokens,
            thinking: self.thinking,
        }
    }

    /// Runs `task` in the background and sends its result into the main loop.
    fn spawn(&self, task: impl Future<Output = ModelEvent> + Send + 'static) {
        let events = self.events.clone();
        tokio::spawn(async move {
            // A send error means the app has quit; nobody is left to tell.
            let _ = events.send(AppEvent::Model(task.await)).await;
        });
    }

    /// Pushes a harness-authored line into the transcript.
    fn say(&mut self, text: impl Into<String>) {
        self.conversation.push(Message::new(Role::Harness, text));
    }
}

/// The display state saved with a session ([`Session::view`]): the maps the
/// transcript draws from besides the messages.
#[derive(Debug, Default, Serialize, Deserialize)]
#[serde(default)]
struct View {
    /// [`App::tool_outcomes`].
    tool_outcomes: HashMap<String, ToolOutcome>,
    /// [`App::tool_previews`].
    tool_previews: HashMap<String, String>,
    /// [`App::tool_outputs`].
    tool_outputs: HashMap<String, String>,
    /// [`App::reply_ends`] as `(index, end)` pairs, since JSON object keys
    /// cannot be numbers.
    reply_ends: Vec<(usize, ReplyEnd)>,
}

/// How much of the project instructions file the model gets, after its name:
/// `about 420 tokens`, or `cut to the first 8,000 of 12,345 characters (about
/// 2,000 tokens)` when it was too long.
pub(crate) fn describe_instructions(instructions: &Instructions) -> String {
    let tokens = thousands(instructions.estimated_tokens());
    if instructions.truncated {
        format!(
            "cut to the first {} of {} characters (about {tokens} tokens)",
            thousands(instructions.shown_chars as u64),
            thousands(instructions.total_chars as u64)
        )
    } else {
        format!("about {tokens} tokens")
    }
}

/// Whether `text` is an Anthropic API key on its own: one word starting `sk-ant-`.
fn looks_like_api_key(text: &str) -> bool {
    text.starts_with("sk-ant-") && !text.contains(char::is_whitespace)
}

/// The last four characters of `key`, to say which key is meant.
fn key_tail(key: &str) -> String {
    let chars: Vec<char> = key.chars().collect();
    chars[chars.len().saturating_sub(4)..].iter().collect()
}

/// The keys saved at `path`, else at `~/.loops/auth.json`.
fn load_credentials(path: Option<&Path>) -> Credentials {
    match path {
        Some(path) => Credentials::load_from(path.to_owned()).0,
        None => Credentials::load(),
    }
}

/// `path` with the home directory shown as `~`, e.g. `~/.loops/auth.json`.
fn home_relative(path: &Path) -> String {
    let rest =
        std::env::home_dir().and_then(|home| path.strip_prefix(home).ok().map(Path::to_owned));
    match rest {
        Some(rest) => {
            let parts: Vec<String> = rest
                .components()
                .map(|part| part.as_os_str().to_string_lossy().into_owned())
                .collect();
            format!("~/{}", parts.join("/"))
        }
        None => path.display().to_string(),
    }
}

/// `n` with a comma between each group of three digits, e.g. `8,192`.
fn thousands(n: u64) -> String {
    let digits = n.to_string();
    let mut out = String::new();
    for (i, digit) in digits.chars().enumerate() {
        if i > 0 && (digits.len() - i).is_multiple_of(3) {
            out.push(',');
        }
        out.push(digit);
    }
    out
}
