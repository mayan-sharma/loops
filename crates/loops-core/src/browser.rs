//! The tools that let the model use a web browser: `screenshot`, `navigate`,
//! `click`, `type`, `key`, `scroll` and `wait`.
//!
//! ```text
//!  model ──click {x, y}──> tool ──DevTools protocol──> a Chrome tab
//!    ^                                                      │
//!    └── text (address, title, scroll) + a screenshot <─────┘
//! ```
//!
//! # What the model sees and does
//!
//! The model sees a page the way a person does, as a picture, and acts on it
//! by position. Every tool returns a screenshot of the tab, always
//! [`WIDTH`]x[`HEIGHT`] pixels whatever the window's size or the display's
//! scaling, and the coordinates the model gives are pixels of that picture.
//! What a picture of the page does not show (its address, its title, how far
//! it is scrolled) comes with it as text. An action returns the screenshot
//! taken after it, so "act, then look" is one round instead of two.
//!
//! # The browser
//!
//! It is a Chrome of loops's own: started on first use with its own profile
//! directory ([`default_profile`]), so the user's tabs, logins and history are
//! out of reach, and whatever the model signs in to stays there for the next
//! run. It is driven through the DevTools protocol, JSON over a WebSocket
//! ([`crate::ws`]) on a port only this machine can reach. A Chrome already
//! running on that profile (another loops started it) is joined, and given a
//! window of its own. The Chrome a [`Browser`] started is closed when the
//! `Browser` is dropped; one it joined is left running.
//!
//! # Permission
//!
//! `click`, `type`, `key` and `navigate` change things (a click can send a form or buy
//! something), so they ask first. "Don't ask again" covers every click, but
//! only one site for `navigate` (`navigate: example.com`): an address is
//! where a page that has talked the model round would have it send what it
//! knows. `navigate` opens `http` and `https` addresses only, since a
//! `file:` address would read the disk outside the working directory.
//!
//! # Cancelling
//!
//! A turn is cancelled by dropping its future, possibly halfway through a
//! message to the browser. So the connection is taken out of the shared state
//! while a tool uses it and put back only when the tool finished cleanly;
//! after anything else the next tool connects again, to the same Chrome and
//! the same tab.

use std::{
    collections::HashSet,
    path::{Path, PathBuf},
    process::Stdio,
    sync::Arc,
    time::{Duration, Instant},
};

use anyhow::{Context, Result, anyhow, bail};
use serde::Deserialize;
use serde_json::{Value, json};
use tokio::{process::Child, sync::Mutex, time::sleep};

use crate::{
    Image,
    backend::BoxFuture,
    keys::Chord,
    tools::{Tool, ToolOutput, ToolSpec, on_path, parse_args},
    ws::WebSocket,
};

/// Width of every screenshot, and of the page as it is laid out, in pixels.
pub const WIDTH: u32 = 1280;
/// Height of every screenshot, in pixels.
pub const HEIGHT: u32 = 800;

/// The environment variable that names the browser to run, for one that is
/// not where [`find_chrome`] looks (Chromium, Brave, a portable Chrome).
pub const CHROME_ENV: &str = "LOOPS_CHROME";

/// The file Chrome writes in its profile directory once its DevTools port is
/// open: the port on the first line, the path of the browser's own WebSocket
/// on the second.
const PORT_FILE: &str = "DevToolsActivePort";

/// What Chrome is started with, besides its profile, window size and page.
const FLAGS: [&str; 8] = [
    // A free port of its choosing, which it writes to `PORT_FILE`.
    "--remote-debugging-port=0",
    "--no-first-run",
    "--no-default-browser-check",
    // Keep drawing while the window is covered or in the background: a
    // screenshot needs a frame to be drawn.
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
    "--disable-features=CalculateNativeWinOcclusion",
    // Closing Chrome by ending its process is not a crash worth a bubble.
    "--hide-crash-restore-bubble",
];

/// How long Chrome may take to start and open its DevTools port.
const START_TIMEOUT: Duration = Duration::from_secs(30);
/// How long one DevTools call may take to be answered.
const CALL_TIMEOUT: Duration = Duration::from_secs(30);
/// How long a page opened with `navigate` may take to load before its
/// screenshot is taken anyway.
const NAVIGATE_PATIENCE: Duration = Duration::from_secs(15);
/// The same after a click, which may or may not have opened a page.
const CLICK_PATIENCE: Duration = Duration::from_secs(8);
/// The pause between an action and looking at what it did: a click's page
/// starts to load, a scroll's animation ends.
const SETTLE: Duration = Duration::from_millis(500);
/// The pause between two looks at whether a page has loaded.
const POLL: Duration = Duration::from_millis(150);

/// Pixels `scroll` moves when the model does not say: most of a screenshot,
/// so a few lines of the old view stay in the new one.
const SCROLL_DEFAULT: f64 = 600.0;
/// Most pixels one `scroll` moves.
const SCROLL_MAX: f64 = 10_000.0;
/// Seconds `wait` waits when the model does not say.
const WAIT_DEFAULT: f64 = 2.0;
/// Most seconds one `wait` waits.
const WAIT_MAX: f64 = 30.0;
/// Most characters of a page's address, title or dialog text handed on.
const FACT_CHARS: usize = 300;
/// Most characters `type` types in one call.
pub(crate) const TYPE_MAX: usize = 10_000;
/// Most characters of typed text a permission prompt shows.
const PREVIEW_CHARS: usize = 60;

/// What the page is asked about itself for the text beside a screenshot.
const FACTS: &str = "({ url: location.href, title: document.title, \
     y: Math.round(scrollY), \
     most: Math.max(0, Math.round(document.documentElement.scrollHeight - innerHeight)) })";

/// The browser to run: the one [`CHROME_ENV`] names, else Chrome, else
/// another browser built on it (Edge on Windows and macOS, Chromium), where
/// each is usually installed. `None` when there is none, or when the one
/// named is not a file.
pub fn find_chrome() -> Option<PathBuf> {
    if let Some(named) = std::env::var_os(CHROME_ENV).filter(|named| !named.is_empty()) {
        let named = PathBuf::from(named);
        return named.is_file().then_some(named);
    }
    let candidates: Vec<PathBuf> = if cfg!(windows) {
        let installed = |program: &'static str| {
            ["ProgramFiles", "ProgramFiles(x86)", "LocalAppData"]
                .into_iter()
                .filter_map(std::env::var_os)
                .map(move |dir| PathBuf::from(dir).join(program))
        };
        installed(r"Google\Chrome\Application\chrome.exe")
            .chain(installed(r"Microsoft\Edge\Application\msedge.exe"))
            .collect()
    } else if cfg!(target_os = "macos") {
        [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
        .map(PathBuf::from)
        .to_vec()
    } else {
        [
            "google-chrome",
            "google-chrome-stable",
            "chromium",
            "chromium-browser",
        ]
        .into_iter()
        .flat_map(on_path)
        .collect()
    };
    candidates.into_iter().find(|path| path.is_file())
}

/// Where the browser's profile is kept: `~/.loops/browser`. `None` when
/// there is no home directory.
pub fn default_profile() -> Option<PathBuf> {
    Some(std::env::home_dir()?.join(".loops").join("browser"))
}

/// The seven tools, all driving `browser`, in the order they are offered.
pub fn tools(browser: Arc<Browser>) -> Vec<Arc<dyn Tool>> {
    vec![
        Arc::new(Screenshot(Arc::clone(&browser))),
        Arc::new(Navigate(Arc::clone(&browser))),
        Arc::new(Click(Arc::clone(&browser))),
        Arc::new(Type(Arc::clone(&browser))),
        Arc::new(Key(Arc::clone(&browser))),
        Arc::new(Scroll(Arc::clone(&browser))),
        Arc::new(Wait(browser)),
    ]
}

/// A Chrome and the one tab in it that the tools act on. Nothing runs until
/// a tool is first used.
pub struct Browser {
    /// The program to start.
    chrome: PathBuf,
    /// Its profile directory.
    profile: PathBuf,
    /// Whether it runs without a window.
    headless: bool,
    /// Held for the whole of a tool call: the tab does one thing at a time.
    state: Mutex<State>,
}

/// What a [`Browser`] knows between tool calls.
#[derive(Default)]
struct State {
    /// The Chrome this `Browser` started; killed when dropped. `None` before
    /// the first use, and for a Chrome that was already running.
    chrome: Option<Child>,
    /// The WebSocket address of the Chrome in use.
    endpoint: Option<String>,
    /// The tab last in use, to come back to after connecting again.
    tab: Option<String>,
    /// The connection, while no tool is using it (see the module docs on
    /// cancelling).
    link: Option<Link>,
}

impl Browser {
    /// A browser that will run the program `chrome` on the profile directory
    /// `profile` (created if missing), without a window if `headless`.
    pub fn new(chrome: PathBuf, profile: PathBuf, headless: bool) -> Self {
        Self {
            chrome,
            profile,
            headless,
            state: Mutex::default(),
        }
    }

    /// Does `action` in the tab and returns what the tab looks like after it.
    async fn act(&self, action: Action) -> Result<ToolOutput> {
        let mut state = self.state.lock().await;
        let mut link = match state.link.take() {
            // The Chrome it led to may be gone (its window closed by hand):
            // checking the tabs finds out, and then a new one is started.
            Some(mut link) => match link.follow_tabs().await {
                Ok(()) => link,
                Err(_) => self.connect(&mut state).await?,
            },
            None => self.connect(&mut state).await?,
        };
        let output = link.perform(&action).await?;
        state.tab = Some(link.tab.clone());
        state.link = Some(link);
        Ok(output)
    }

    /// A connection to the browser, attached to a tab: the tab last in use
    /// when the Chrome last in use still answers, else a tab of a Chrome
    /// found or started by [`Browser::start`].
    async fn connect(&self, state: &mut State) -> Result<Link> {
        if let Some(endpoint) = state.endpoint.clone() {
            if let Ok(ws) = WebSocket::connect(&endpoint).await {
                return Link::open(ws, state.tab.as_deref(), false).await;
            }
            state.endpoint = None;
        }
        let (endpoint, joined) = self.start(state).await?;
        let ws = WebSocket::connect(&endpoint)
            .await
            .context("connecting to the browser")?;
        state.endpoint = Some(endpoint);
        let link = Link::open(ws, None, joined).await?;
        state.tab = Some(link.tab.clone());
        Ok(link)
    }

    /// The WebSocket address of the Chrome to use, and whether it was already
    /// running: the one on this profile if it answers, else one started here.
    async fn start(&self, state: &mut State) -> Result<(String, bool)> {
        let port_file = self.profile.join(PORT_FILE);
        if let Some(endpoint) = read_endpoint(&port_file).await
            && WebSocket::connect(&endpoint).await.is_ok()
        {
            return Ok((endpoint, true));
        }
        // Left behind by a Chrome that is gone; a new one writes its own.
        let _ = tokio::fs::remove_file(&port_file).await;
        tokio::fs::create_dir_all(&self.profile)
            .await
            .with_context(|| format!("creating {}", self.profile.display()))?;

        let mut command = tokio::process::Command::new(&self.chrome);
        command
            .arg(format!("--user-data-dir={}", self.profile.display()))
            .args(FLAGS)
            // Room around the page for the tab strip and the toolbar.
            .arg(format!("--window-size={},{}", WIDTH + 40, HEIGHT + 160));
        if self.headless {
            command.arg("--headless=new");
        }
        let mut chrome = command
            .arg("about:blank")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            // Also when this future is dropped before Chrome is up.
            .kill_on_drop(true)
            .spawn()
            .with_context(|| format!("starting {}", self.chrome.display()))?;
        let deadline = Instant::now() + START_TIMEOUT;
        loop {
            if let Some(endpoint) = read_endpoint(&port_file).await
                && WebSocket::connect(&endpoint).await.is_ok()
            {
                state.chrome = Some(chrome);
                return Ok((endpoint, false));
            }
            if let Ok(Some(status)) = chrome.try_wait() {
                bail!(
                    "the browser stopped as soon as it started ({status}); is another one \
                     using {}?",
                    self.profile.display()
                );
            }
            if Instant::now() >= deadline {
                bail!(
                    "the browser did not open its DevTools port within {} s",
                    START_TIMEOUT.as_secs()
                );
            }
            sleep(POLL).await;
        }
    }
}

/// The WebSocket address in `port_file` (see [`PORT_FILE`]), or `None` while
/// the file is missing or not written out yet.
async fn read_endpoint(port_file: &Path) -> Option<String> {
    let text = tokio::fs::read_to_string(port_file).await.ok()?;
    let mut lines = text.lines();
    let port: u16 = lines.next()?.trim().parse().ok()?;
    let path = lines.next()?.trim();
    path.starts_with('/')
        .then(|| format!("ws://127.0.0.1:{port}{path}"))
}

/// One thing a tool asks of the tab.
enum Action {
    /// Only look.
    Screenshot,
    /// Open this address.
    Navigate { url: String },
    /// Press and release the left mouse button `count` times at a point.
    Click { x: i64, y: i64, count: u8 },
    /// Turn the mouse wheel over a point: `right` and `down` in pixels,
    /// negative for left and up. `said` is the move in words.
    Scroll {
        x: i64,
        y: i64,
        right: f64,
        down: f64,
        said: String,
    },
    /// Type this into whatever has the keyboard; a line break presses Enter.
    Type { text: String },
    /// Press these keys together.
    Key { chord: Chord },
    /// Do nothing for this many seconds.
    Wait { seconds: f64 },
}

/// A tab the browser has open.
struct Tab {
    /// Its DevTools target id.
    id: String,
    /// The tab that opened it (through a link or a script), if one did.
    opener: Option<String>,
}

/// An open connection to the browser, attached to the tab in use.
struct Link {
    ws: WebSocket,
    /// The id of the last call sent; answers are matched by it.
    calls: u64,
    /// The tab in use.
    tab: String,
    /// The DevTools session attached to `tab`; calls to the page carry it.
    session: String,
    /// Every tab seen so far, so that a new one is noticed.
    seen: HashSet<String>,
    /// The tabs that were in use before this one, oldest first: each opened
    /// the next. Where to go back to when the one in use is closed.
    before: Vec<String>,
    /// Things that happened which the next result should say: a dialog that
    /// was answered, a move to another tab, a page that would not finish
    /// loading.
    notes: Vec<String>,
}

impl Link {
    /// Attaches to a tab of the browser at the other end of `ws`: `tab` if
    /// the browser still has it, else its first tab, or a new one when it
    /// has none. When `joined` says the tabs there belong to someone else,
    /// the new one is in a window of its own: only the front tab of a window
    /// is drawn, so two users of one window would keep each other waiting.
    async fn open(ws: WebSocket, tab: Option<&str>, joined: bool) -> Result<Self> {
        let mut link = Self {
            ws,
            calls: 0,
            tab: String::new(),
            session: String::new(),
            seen: HashSet::new(),
            before: Vec::new(),
            notes: Vec::new(),
        };
        let tabs = link.tabs().await?;
        let known = tab.filter(|tab| tabs.iter().any(|open| open.id == *tab));
        let tab = match (known, tabs.first()) {
            (Some(tab), _) => tab.to_owned(),
            (None, Some(first)) if !joined => first.id.clone(),
            _ => link.new_tab(joined).await?,
        };
        link.seen = tabs.into_iter().map(|tab| tab.id).collect();
        link.seen.insert(tab.clone());
        link.attach(tab).await?;
        Ok(link)
    }

    /// Sends one DevTools call, to the page if `to_page` and else to the
    /// browser, and waits for its answer. `Ok(Err(why))` is the browser
    /// refusing the call (a page that is being replaced refuses a script,
    /// say); `Err` is the browser not answering, within [`CALL_TIMEOUT`] or
    /// at all.
    async fn ask(
        &mut self,
        method: &str,
        params: Value,
        to_page: bool,
    ) -> Result<Result<Value, String>> {
        self.calls += 1;
        let id = self.calls;
        let mut call = json!({ "id": id, "method": method, "params": params });
        if to_page {
            call["sessionId"] = json!(self.session);
        }
        match tokio::time::timeout(CALL_TIMEOUT, self.exchange(id, call)).await {
            Ok(answer) => answer.context("the browser is not answering"),
            Err(_) => bail!(
                "the browser did not answer {method} within {} s",
                CALL_TIMEOUT.as_secs()
            ),
        }
    }

    /// Sends `call` and reads messages until the answer to it, the one with
    /// its `id`, arrives; what comes before goes to [`Link::on_event`].
    async fn exchange(&mut self, id: u64, call: Value) -> Result<Result<Value, String>> {
        self.ws.send(&call.to_string()).await?;
        loop {
            let text = self.ws.receive().await?;
            let mut message: Value = serde_json::from_str(&text)
                .context("the browser sent something that is not JSON")?;
            if message["id"].as_u64() != Some(id) {
                self.on_event(&message).await?;
                continue;
            }
            if let Some(error) = message.get("error") {
                let why = error["message"].as_str();
                return Ok(Err(why.map_or_else(|| error.to_string(), str::to_owned)));
            }
            return Ok(Ok(message["result"].take()));
        }
    }

    /// [`Link::ask`] the browser, with a refusal as an error too.
    async fn browser(&mut self, method: &str, params: Value) -> Result<Value> {
        let answer = self.ask(method, params, false).await?;
        answer.map_err(|why| anyhow!("{method}: {why}"))
    }

    /// [`Link::ask`] the page in the tab in use, with a refusal as an error too.
    async fn page(&mut self, method: &str, params: Value) -> Result<Value> {
        let answer = self.ask(method, params, true).await?;
        answer.map_err(|why| anyhow!("{method}: {why}"))
    }

    /// Runs the JavaScript `expression` in the page and returns its value.
    /// The page refuses while it is being replaced by the next one.
    async fn evaluate(&mut self, expression: &str) -> Result<Result<Value, String>> {
        let params = json!({ "expression": expression, "returnByValue": true });
        let answer = self.ask("Runtime.evaluate", params, true).await?;
        Ok(answer.map(|mut answer| answer["result"]["value"].take()))
    }

    /// Deals with a message that is not the answer being waited for. Only a
    /// dialog matters: a page stands still until its `alert` or `confirm` is
    /// answered, and nobody is there to click it, so it is accepted and noted.
    async fn on_event(&mut self, event: &Value) -> Result<()> {
        if event["method"] != "Page.javascriptDialogOpening" {
            return Ok(());
        }
        let kind = event["params"]["type"].as_str().unwrap_or("dialog");
        let said = cut(event["params"]["message"].as_str().unwrap_or_default());
        self.notes.push(format!(
            "the page showed a dialog ({kind}), which was accepted: {said:?}"
        ));
        self.calls += 1;
        let mut answer = json!({
            "id": self.calls,
            "method": "Page.handleJavaScriptDialog",
            "params": { "accept": true },
        });
        if let Some(session) = event.get("sessionId") {
            answer["sessionId"] = session.clone();
        }
        // Its own answer is passed over like any other message not waited for.
        self.ws.send(&answer.to_string()).await
    }

    /// The tabs the browser has open.
    async fn tabs(&mut self) -> Result<Vec<Tab>> {
        let found = self.browser("Target.getTargets", json!({})).await?;
        let text = |value: &Value| value.as_str().map(str::to_owned);
        Ok(found["targetInfos"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|target| target["type"] == "page")
            .filter_map(|target| {
                Some(Tab {
                    id: text(&target["targetId"])?,
                    opener: text(&target["openerId"]),
                })
            })
            .collect())
    }

    /// Opens a blank tab, in a new window if `own_window`, and returns its id.
    async fn new_tab(&mut self, own_window: bool) -> Result<String> {
        let params = json!({ "url": "about:blank", "newWindow": own_window });
        let made = self.browser("Target.createTarget", params).await?;
        let id = made["targetId"].as_str();
        id.map(str::to_owned)
            .context("the browser opened a tab without saying which")
    }

    /// Makes `tab` the tab in use: attaches to it, fixes its page to
    /// [`WIDTH`]x[`HEIGHT`] at one image pixel per page pixel, and brings it
    /// to the front, since a tab behind another is not drawn.
    async fn attach(&mut self, tab: String) -> Result<()> {
        let params = json!({ "targetId": tab, "flatten": true });
        let attached = self.browser("Target.attachToTarget", params).await?;
        let session = attached["sessionId"].as_str();
        self.session = session
            .context("the browser attached to a tab without a session")?
            .to_owned();
        self.tab = tab;
        self.page("Page.enable", json!({})).await?;
        let size = json!({
            "width": WIDTH,
            "height": HEIGHT,
            "deviceScaleFactor": 1,
            "mobile": false,
        });
        self.page("Emulation.setDeviceMetricsOverride", size)
            .await?;
        self.page("Page.bringToFront", json!({})).await?;
        Ok(())
    }

    /// Moves to the tab the model should be looking at when that is no
    /// longer the one in use: a tab the one in use has just opened (a link
    /// made to open in a new tab, a pop-up), or, when the one in use was
    /// closed (a pop-up that is done), the one it was opened from (a blank
    /// one if that is gone too).
    async fn follow_tabs(&mut self) -> Result<()> {
        let tabs = self.tabs().await?;
        let open = |id: &String| tabs.iter().any(|tab| tab.id == *id);
        let opened = tabs
            .iter()
            .rev()
            .find(|tab| !self.seen.contains(&tab.id) && tab.opener.as_ref() == Some(&self.tab))
            .map(|tab| tab.id.clone());
        let next = if let Some(opened) = opened {
            self.notes
                .push("a new tab opened; it is the one shown now".to_owned());
            self.before.push(self.tab.clone());
            Some(opened)
        } else if !open(&self.tab) {
            self.notes
                .push("the tab was closed; the one before it is shown now".to_owned());
            self.before.retain(open);
            Some(match self.before.pop() {
                Some(back) => back,
                None => self.new_tab(false).await?,
            })
        } else {
            None
        };
        self.seen = tabs.into_iter().map(|tab| tab.id).collect();
        if let Some(next) = next {
            self.seen.insert(next.clone());
            self.attach(next).await?;
        }
        Ok(())
    }

    /// Does `action`, gives the page time to react, and looks at it.
    async fn perform(&mut self, action: &Action) -> Result<ToolOutput> {
        // What was done, in words, and how long the page may take to load.
        let (did, patience) = match action {
            Action::Screenshot => return self.observe("took a screenshot".to_owned()).await,
            Action::Wait { seconds } => {
                sleep(Duration::from_secs_f64(*seconds)).await;
                self.follow_tabs().await?;
                return self.observe(format!("waited {seconds} s")).await;
            }
            Action::Navigate { url } => {
                let went = self.page("Page.navigate", json!({ "url": url })).await?;
                if let Some(why) = went["errorText"].as_str().filter(|why| !why.is_empty()) {
                    bail!("{url} could not be opened: {why}");
                }
                (format!("opened {url}"), NAVIGATE_PATIENCE)
            }
            Action::Click { x, y, count } => {
                let mouse = |kind: &str, clicks: u8| {
                    json!({
                        "type": kind,
                        "x": x,
                        "y": y,
                        "button": "left",
                        "clickCount": clicks,
                    })
                };
                let moved = json!({ "type": "mouseMoved", "x": x, "y": y });
                self.page("Input.dispatchMouseEvent", moved).await?;
                for click in 1..=*count {
                    self.page("Input.dispatchMouseEvent", mouse("mousePressed", click))
                        .await?;
                    self.page("Input.dispatchMouseEvent", mouse("mouseReleased", click))
                        .await?;
                }
                let times = match count {
                    1 => "clicked",
                    2 => "double-clicked",
                    _ => "triple-clicked",
                };
                (format!("{times} at ({x}, {y})"), CLICK_PATIENCE)
            }
            Action::Scroll {
                x,
                y,
                right,
                down,
                said,
            } => {
                let wheel = json!({
                    "type": "mouseWheel",
                    "x": x,
                    "y": y,
                    "deltaX": right,
                    "deltaY": down,
                });
                self.page("Input.dispatchMouseEvent", wheel).await?;
                (said.clone(), Duration::ZERO)
            }
            Action::Type { text } => {
                let enter = Chord::parse("enter")?;
                for (n, line) in text.split('\n').enumerate() {
                    if n > 0 {
                        self.press(&enter).await?;
                    }
                    let line = line.trim_end_matches('\r');
                    if !line.is_empty() {
                        self.page("Input.insertText", json!({ "text": line }))
                            .await?;
                    }
                }
                (typed(text), CLICK_PATIENCE)
            }
            Action::Key { chord } => {
                self.press(chord).await?;
                (format!("pressed {}", chord.name()), CLICK_PATIENCE)
            }
        };
        sleep(SETTLE).await;
        self.follow_tabs().await?;
        self.loaded(patience).await?;
        self.observe(did).await
    }

    /// Presses `chord` in the page. The keys that are the browser's own, not
    /// the page's (back, forward, reload), never reach a page from here, so
    /// what they would do is done instead.
    async fn press(&mut self, chord: &Chord) -> Result<()> {
        if chord.is("alt+left") || chord.is("alt+right") {
            let way = if chord.is("alt+left") {
                "back"
            } else {
                "forward"
            };
            // A page being replaced may not answer; the move was made.
            let _ = self.evaluate(&format!("history.{way}()")).await?;
            return Ok(());
        }
        if chord.is("f5") || chord.is("ctrl+r") {
            self.page("Page.reload", json!({})).await?;
            return Ok(());
        }
        // The protocol's bits for the keys held.
        let held = u8::from(chord.alt)
            | u8::from(chord.ctrl) << 1
            | u8::from(chord.meta) << 2
            | u8::from(chord.shift) << 3;
        let text = chord.text();
        let key = match &text {
            // A letter with Shift is its capital.
            Some(text) if chord.key.text.is_some() && text != "\r" => text.clone(),
            _ => chord.key.key.clone(),
        };
        let event = |kind: &str| {
            json!({
                "type": kind,
                "modifiers": held,
                "key": key,
                "code": chord.key.code,
                "windowsVirtualKeyCode": chord.key.vk,
                "nativeVirtualKeyCode": chord.key.vk,
            })
        };
        // Only a key that types something is a `keyDown` with its text.
        let mut down = event(if text.is_some() {
            "keyDown"
        } else {
            "rawKeyDown"
        });
        if let Some(text) = &text {
            down["text"] = json!(text);
            down["unmodifiedText"] = json!(chord.key.text);
        }
        self.page("Input.dispatchKeyEvent", down).await?;
        self.page("Input.dispatchKeyEvent", event("keyUp")).await?;
        Ok(())
    }

    /// Waits until the page says it has loaded, for at most `patience`. A
    /// page still loading then is noted, not an error: some never finish.
    async fn loaded(&mut self, patience: Duration) -> Result<()> {
        let deadline = Instant::now() + patience;
        loop {
            if self.evaluate("document.readyState").await? == Ok(json!("complete")) {
                return Ok(());
            }
            if Instant::now() >= deadline {
                self.notes
                    .push("the page was still loading when the screenshot was taken".to_owned());
                return Ok(());
            }
            sleep(POLL).await;
        }
    }

    /// What the tab looks like now: `did`, then the page's address, title and
    /// scroll position and any notes, one per line, with a screenshot.
    async fn observe(&mut self, did: String) -> Result<ToolOutput> {
        // A page that cannot say (it is being replaced) is shown without.
        let facts = self.evaluate(FACTS).await?.unwrap_or_default();
        let shot = self
            .page("Page.captureScreenshot", json!({ "format": "png" }))
            .await?;
        let data = shot["data"].as_str();
        let data = data
            .context("the browser returned no screenshot")?
            .to_owned();

        let mut text = did;
        for (name, fact) in [("url", &facts["url"]), ("title", &facts["title"])] {
            if let Some(fact) = fact.as_str().filter(|fact| !fact.is_empty()) {
                text.push_str(&format!("\n{name}: {}", cut(fact)));
            }
        }
        if let (Some(y), Some(most)) = (facts["y"].as_i64(), facts["most"].as_i64()) {
            text.push_str(&format!("\nscroll position: {y} of {most} px"));
        }
        for note in self.notes.drain(..) {
            text.push_str(&format!("\nnote: {note}"));
        }
        Ok(ToolOutput {
            text,
            images: vec![Image {
                media_type: "image/png".to_owned(),
                data,
            }],
        })
    }
}

/// What `type` did, in words. The text itself is left out: the model has
/// it, and it may be a password.
pub(crate) fn typed(text: &str) -> String {
    let enters = text.matches('\n').count();
    let characters = text.chars().filter(|c| !matches!(c, '\n' | '\r')).count();
    match enters {
        0 => format!("typed {characters} characters"),
        1 => format!("typed {characters} characters and pressed enter"),
        n => format!("typed {characters} characters and pressed enter {n} times"),
    }
}

/// The text `type` may type, from the model's arguments: something, and no
/// more than [`TYPE_MAX`] characters.
pub(crate) fn typeable(text: &str) -> Result<()> {
    if text.is_empty() {
        bail!("empty text: give the text to type");
    }
    if text.chars().count() > TYPE_MAX {
        bail!("the text is longer than {TYPE_MAX} characters: type it in parts");
    }
    Ok(())
}

/// `text` as a permission prompt shows it: on one line, in quotes, cut
/// after [`PREVIEW_CHARS`] characters.
fn quoted(text: &str) -> String {
    let line = text.replace('\n', "⏎");
    if line.chars().count() <= PREVIEW_CHARS {
        return format!("{line:?}");
    }
    let start: String = line.chars().take(PREVIEW_CHARS).collect();
    format!("{start:?}…")
}

/// `text` on one line, cut after [`FACT_CHARS`] characters with `…`.
fn cut(text: &str) -> String {
    let line = text.split_whitespace().collect::<Vec<_>>().join(" ");
    if line.chars().count() <= FACT_CHARS {
        return line;
    }
    let mut cut: String = line.chars().take(FACT_CHARS).collect();
    cut.push('…');
    cut
}

/// One line about a result for the transcript: what was done, then the title
/// of the page it led to, or its address when it has no title.
fn summary(output: &str) -> String {
    let mut lines = output.lines();
    let did = lines.next().unwrap_or_default();
    let fact = |name: &str| output.lines().find_map(|line| line.strip_prefix(name));
    match fact("title: ").or_else(|| fact("url: ")) {
        Some(page) => format!("{did} · {page}"),
        None => did.to_owned(),
    }
}

/// The point (`x`, `y`) of the screenshot as whole pixels, refused when it
/// is outside it. Fractions between 0 and 1 are refused as well: they are a
/// share of the picture's size, which some models give instead of pixels.
fn point(x: f64, y: f64) -> Result<(i64, i64)> {
    let inside = (0.0..f64::from(WIDTH)).contains(&x) && (0.0..f64::from(HEIGHT)).contains(&y);
    let shares = x < 1.0 && y < 1.0 && (x.fract() != 0.0 || y.fract() != 0.0);
    if !inside || shares {
        bail!(
            "({x}, {y}) is not a point of the screenshot: give whole pixels, x from 0 to {} \
             and y from 0 to {}, counted from its top-left corner",
            WIDTH - 1,
            HEIGHT - 1
        );
    }
    Ok((x.round() as i64, y.round() as i64))
}

/// `url` as an address `navigate` may open: `https://` is put in front of
/// one without a scheme, and only `http` and `https` are let through.
fn address(url: &str) -> Result<reqwest::Url> {
    let url = url.trim();
    if url.is_empty() {
        bail!("empty url");
    }
    let whole = if url.contains("://") {
        url.to_owned()
    } else {
        format!("https://{url}")
    };
    let parsed =
        reqwest::Url::parse(&whole).map_err(|err| anyhow!("{url} is not a web address: {err}"))?;
    match parsed.scheme() {
        "http" | "https" if parsed.host_str().is_some() => Ok(parsed),
        _ => bail!("{url} cannot be opened: only http and https addresses can"),
    }
}

/// `screenshot {}`: look at the tab without doing anything.
pub struct Screenshot(Arc<Browser>);

impl Tool for Screenshot {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "screenshot".into(),
            description: format!(
                "Look at the browser tab: returns a screenshot of the page, {WIDTH}x{HEIGHT} \
                 pixels, with its address, title and scroll position as text. Use it to see \
                 where you are before you act. navigate, click, scroll and wait already \
                 return a screenshot, so do not call this right after them."
            ),
            parameters: json!({ "type": "object", "properties": {} }),
        }
    }

    fn run(&self, _arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        Box::pin(self.0.act(Action::Screenshot))
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `navigate { url }`: open a web address in the tab.
pub struct Navigate(Arc<Browser>);

/// Arguments of `navigate`.
#[derive(Deserialize)]
struct NavigateArgs {
    url: String,
}

impl NavigateArgs {
    /// The address to open, from the model's arguments (see [`address`]).
    fn parse(arguments: &str) -> Result<reqwest::Url> {
        address(&parse_args::<NavigateArgs>(arguments)?.url)
    }
}

impl Tool for Navigate {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "navigate".into(),
            description: "Open a web address in the browser tab and return a screenshot of \
                          the page once it has loaded. Use it to start, and to go straight to \
                          a page whose address you know instead of clicking your way there."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "url": { "type": "string", "description": "An http or https address, e.g. \"https://example.com/docs\". Without a scheme, https:// is assumed" }
                },
                "required": ["url"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let url = NavigateArgs::parse(arguments);
        Box::pin(async move {
            let url = url?.to_string();
            self.0.act(Action::Navigate { url }).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }

    fn mutates(&self) -> bool {
        true
    }

    /// `open <address>`.
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let url = NavigateArgs::parse(arguments);
        Box::pin(async move { Ok(format!("open {}", url?)) })
    }

    /// `navigate: <host>`, so a yes to one site is not a yes to every site.
    fn permission_scope(&self, arguments: &str) -> Result<String> {
        let url = NavigateArgs::parse(arguments)?;
        Ok(format!("navigate: {}", url.host_str().unwrap_or_default()))
    }
}

/// `click { x, y, count? }`: click the left mouse button at a point of the
/// screenshot.
pub struct Click(Arc<Browser>);

/// Arguments of `click`. Numbers are read as floats, since some models write
/// `640.0`.
#[derive(Deserialize)]
struct ClickArgs {
    x: f64,
    y: f64,
    count: Option<f64>,
}

impl ClickArgs {
    /// The click to make, from the model's arguments: a point inside the
    /// screenshot, one to three times (once unless told).
    fn parse(arguments: &str) -> Result<Action> {
        let args = parse_args::<ClickArgs>(arguments)?;
        let (x, y) = point(args.x, args.y)?;
        let count = args.count.map_or(1.0, f64::round);
        if !(1.0..=3.0).contains(&count) {
            bail!("count must be 1, 2 or 3");
        }
        Ok(Action::Click {
            x,
            y,
            count: count as u8,
        })
    }
}

impl Tool for Click {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "click".into(),
            description: format!(
                "Click the left mouse button in the browser tab, at a point of the latest \
                 screenshot, and return a new screenshot taken after the click. `x` and `y` \
                 are pixels counted from the screenshot's top-left corner; it is {WIDTH} \
                 wide and {HEIGHT} high. Aim for the middle of the link, button or field."
            ),
            parameters: json!({
                "type": "object",
                "properties": {
                    "x": { "type": "integer", "description": format!("Pixels from the left edge, 0 to {}", WIDTH - 1) },
                    "y": { "type": "integer", "description": format!("Pixels from the top edge, 0 to {}", HEIGHT - 1) },
                    "count": { "type": "integer", "description": "How many times to click: 2 for a double click, 3 for a triple click. Default 1" }
                },
                "required": ["x", "y"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let click = ClickArgs::parse(arguments);
        Box::pin(async move { self.0.act(click?).await })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }

    fn mutates(&self) -> bool {
        true
    }

    /// `click at (640, 400)`, or `double click at …`, `triple click at …`.
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let click = ClickArgs::parse(arguments);
        Box::pin(async move {
            let Action::Click { x, y, count } = click? else {
                unreachable!("ClickArgs::parse returns a click");
            };
            let times = match count {
                1 => "click",
                2 => "double click",
                _ => "triple click",
            };
            Ok(format!("{times} at ({x}, {y})"))
        })
    }
}

/// `scroll { direction, amount?, x?, y? }`: turn the mouse wheel.
pub struct Scroll(Arc<Browser>);

/// Arguments of `scroll`.
#[derive(Deserialize)]
struct ScrollArgs {
    direction: String,
    amount: Option<f64>,
    x: Option<f64>,
    y: Option<f64>,
}

impl ScrollArgs {
    /// The scroll to make, from the model's arguments: [`SCROLL_DEFAULT`]
    /// pixels unless told (at most [`SCROLL_MAX`]), over the middle of the
    /// page unless told.
    fn parse(arguments: &str) -> Result<Action> {
        let args = parse_args::<ScrollArgs>(arguments)?;
        let amount = args.amount.unwrap_or(SCROLL_DEFAULT).round();
        if !(1.0..=SCROLL_MAX).contains(&amount) {
            bail!("amount must be between 1 and {SCROLL_MAX} pixels");
        }
        let direction = args.direction.trim().to_ascii_lowercase();
        let (right, down) = match direction.as_str() {
            "up" => (0.0, -amount),
            "down" => (0.0, amount),
            "left" => (-amount, 0.0),
            "right" => (amount, 0.0),
            other => bail!("direction must be up, down, left or right, not {other:?}"),
        };
        let middle = (f64::from(WIDTH / 2), f64::from(HEIGHT / 2));
        let (x, y) = point(args.x.unwrap_or(middle.0), args.y.unwrap_or(middle.1))?;
        Ok(Action::Scroll {
            x,
            y,
            right,
            down,
            said: format!("scrolled {direction} {amount} px"),
        })
    }
}

impl Tool for Scroll {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "scroll".into(),
            description: "Turn the mouse wheel in the browser tab and return a new \
                          screenshot. It scrolls whatever is under the point (`x`, `y`), by \
                          default the middle of the page: point at a list or a side panel to \
                          scroll only that. The scroll position in the result tells how far \
                          down the page is, and when its end is reached."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "direction": { "type": "string", "enum": ["up", "down", "left", "right"], "description": "Which way to move through the page" },
                    "amount": { "type": "integer", "description": format!("How many pixels. Default {SCROLL_DEFAULT}; the screenshot is {HEIGHT} high") },
                    "x": { "type": "integer", "description": format!("Where the mouse is, in pixels from the left edge. Default {}", WIDTH / 2) },
                    "y": { "type": "integer", "description": format!("Where the mouse is, in pixels from the top edge. Default {}", HEIGHT / 2) }
                },
                "required": ["direction"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let scroll = ScrollArgs::parse(arguments);
        Box::pin(async move { self.0.act(scroll?).await })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `wait { seconds? }`: let the page get on with it, then look.
pub struct Wait(Arc<Browser>);

/// Arguments of `wait`.
#[derive(Deserialize)]
struct WaitArgs {
    seconds: Option<f64>,
}

impl Tool for Wait {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "wait".into(),
            description: "Wait, then return a new screenshot of the browser tab. Use it \
                          when a page is still loading or something on it has not finished."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "seconds": { "type": "number", "description": format!("How long to wait. Default {WAIT_DEFAULT}, at most {WAIT_MAX}") }
                }
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<WaitArgs>(arguments);
        Box::pin(async move {
            let seconds = args?.seconds.unwrap_or(WAIT_DEFAULT);
            if !(0.0..=WAIT_MAX).contains(&seconds) {
                bail!("seconds must be between 0 and {WAIT_MAX}");
            }
            self.0.act(Action::Wait { seconds }).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `type { text }`: type into whatever has the keyboard.
pub struct Type(Arc<Browser>);

/// Arguments of `type`.
#[derive(Deserialize)]
struct TypeArgs {
    text: String,
}

impl TypeArgs {
    /// The text to type, from the model's arguments.
    fn parse(arguments: &str) -> Result<String> {
        let text = parse_args::<TypeArgs>(arguments)?.text;
        typeable(&text)?;
        Ok(text)
    }
}

impl Tool for Type {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "type".into(),
            description: "Type text into the field that has the keyboard in the browser tab, \
                          and return a new screenshot. Click the field first. A line break in \
                          the text presses Enter, so end the text with one to send a search or \
                          a form."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "text": { "type": "string", "description": "The text to type" }
                },
                "required": ["text"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let text = TypeArgs::parse(arguments);
        Box::pin(async move { self.0.act(Action::Type { text: text? }).await })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }

    fn mutates(&self) -> bool {
        true
    }

    /// `type "new york"`.
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let text = TypeArgs::parse(arguments);
        Box::pin(async move { Ok(format!("type {}", quoted(&text?))) })
    }
}

/// `key { keys }`: press a key, or several together.
pub struct Key(Arc<Browser>);

/// Arguments of `key`.
#[derive(Deserialize)]
struct KeyArgs {
    keys: String,
}

impl KeyArgs {
    /// The keys to press, from the model's arguments.
    fn parse(arguments: &str) -> Result<Chord> {
        Chord::parse(&parse_args::<KeyArgs>(arguments)?.keys)
    }
}

/// What the model is told about the `keys` argument, here and for the screen.
pub(crate) const KEYS_HELP: &str = "The key, or keys held together joined by +: enter, tab, \
    escape, backspace, delete, space, up, down, left, right, home, end, pageup, pagedown, \
    f1 to f12, a letter or a digit; ctrl, alt, shift and win are held. Examples: enter, \
    ctrl+a, shift+tab, alt+left";

impl Tool for Key {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "key".into(),
            description: "Press a key, or several together, in the browser tab, and return a \
                          new screenshot. For what typing text cannot do: enter, tab, escape, \
                          the arrows, ctrl+a to select all. alt+left goes back a page, \
                          alt+right forward, f5 reloads."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "keys": { "type": "string", "description": KEYS_HELP }
                },
                "required": ["keys"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let chord = KeyArgs::parse(arguments);
        Box::pin(async move { self.0.act(Action::Key { chord: chord? }).await })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }

    fn mutates(&self) -> bool {
        true
    }

    /// `press ctrl+a`.
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let chord = KeyArgs::parse(arguments);
        Box::pin(async move { Ok(format!("press {}", chord?.name())) })
    }
}
