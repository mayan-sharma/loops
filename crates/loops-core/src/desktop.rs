//! The tools that let the model use this computer's own screen, mouse and
//! keyboard: `screenshot`, `zoom`, `click`, `drag`, `scroll`, `type`, `key`
//! and `wait`.
//!
//! ```text
//!  model ──click {x, y}──> tool ──> the real mouse ──> whatever is on screen
//!    ^                                                        │
//!    └── text (window in front) + a screenshot <──────────────┘
//! ```
//!
//! # What the model sees and does
//!
//! The same as in a browser tab ([`crate::browser`]), with the same tool
//! names and the same result format, so a model that has learnt one can do
//! the other: it sees a picture, and acts by position. The picture is the
//! main monitor, scaled down to at most [`PICTURE_WIDTH`] pixels across, and
//! the coordinates the model gives are pixels of that picture. `zoom` returns
//! a part of the screen at full size, for text too small to read scaled down.
//!
//! # What the person sees
//!
//! While a turn uses the screen its edges glow, and the pointer glides to
//! where it is going, with a light of its own, instead of jumping there. The
//! person can take the computer back at any moment: pressing Esc, a mouse
//! button or the wheel, or moving the mouse more than a nudge, stops
//! everything. After that every tool of the turn fails with [`TOOK_OVER`],
//! which tells the model to stop.
//!
//! None of that light is in the screenshots the model gets, and Windows
//! keeps it out of everyone else's too, screen recorders included. Setting
//! [`RECORDABLE_ENV`] lets them see it; then it has to go dark for the
//! moment each of the model's screenshots takes.
//!
//! # Permission
//!
//! There is no sandbox here: this is the person's own session, with their
//! windows and their logins. So the tools are offered only after the person
//! turns them on, which is the one time they are asked; after that none of
//! them asks, since a prompt before every click would make them useless.
//! What stands in for it is the light and the stop above.
//!
//! # Where it works
//!
//! Windows only so far ([`Desktop::new`] says so elsewhere). Windows that run
//! as administrator cannot be driven: Windows drops input sent to them by a
//! program that does not.

use std::sync::Arc;

use anyhow::{Result, bail};
use serde::Deserialize;
use serde_json::json;
use tokio::{sync::Mutex, time::sleep};

use crate::{
    Image,
    backend::BoxFuture,
    browser::{KEYS_HELP, typeable, typed},
    keys::Chord,
    tools::{Tool, ToolOutput, ToolSpec, parse_args},
};

#[cfg(windows)]
#[path = "desktop/windows.rs"]
mod os;

/// Every other system: nothing can be opened, so nothing else is reached.
#[cfg(not(windows))]
mod os {
    use super::{Job, Seen};
    use anyhow::{Result, bail};

    pub struct Screen;

    impl Screen {
        pub fn open() -> Result<Self> {
            bail!("using the screen is only built for Windows so far")
        }

        pub fn picture(&self) -> (u32, u32) {
            (0, 0)
        }

        pub async fn run(&self, _job: Job) -> Result<Seen> {
            bail!("using the screen is only built for Windows so far")
        }

        pub fn release(&self) {}
    }
}

/// The most pixels across of the picture the model gets of the screen.
pub const PICTURE_WIDTH: u32 = 1280;

/// The environment variable that, set to anything, lets screenshots and
/// screen recordings show the light loops draws on the screen while it uses
/// it. For recording loops at work: left unset, only the person sees it.
pub const RECORDABLE_ENV: &str = "LOOPS_RECORDABLE";

/// The error of every tool once the person has taken the computer back.
pub const TOOK_OVER: &str = "the person took the mouse and keyboard back, so nothing more can be \
     done on the screen this turn: stop, and tell them how far you got";

/// Pixels `scroll` moves when the model does not say.
const SCROLL_DEFAULT: f64 = 600.0;
/// About how many pixels one click of the mouse wheel moves a page. Programs
/// differ; this turns the pixels the model asks for into wheel clicks.
const PIXELS_PER_WHEEL_CLICK: f64 = 100.0;
/// Most wheel clicks one `scroll` turns.
const WHEEL_MAX: f64 = 50.0;
/// Seconds `wait` waits when the model does not say.
const WAIT_DEFAULT: f64 = 2.0;
/// Most seconds one `wait` waits.
const WAIT_MAX: f64 = 30.0;
/// The smallest part of the picture `zoom` shows, in its pixels each way.
const ZOOM_MIN: u32 = 16;
/// Most characters of the front window's title handed on.
const TITLE_CHARS: usize = 200;

/// The eight tools, all driving `desktop`, in the order they are offered.
pub fn tools(desktop: Arc<Desktop>) -> Vec<Arc<dyn Tool>> {
    vec![
        Arc::new(Screenshot(Arc::clone(&desktop))),
        Arc::new(Zoom(Arc::clone(&desktop))),
        Arc::new(Click(Arc::clone(&desktop))),
        Arc::new(Drag(Arc::clone(&desktop))),
        Arc::new(Type(Arc::clone(&desktop))),
        Arc::new(Key(Arc::clone(&desktop))),
        Arc::new(Scroll(Arc::clone(&desktop))),
        Arc::new(Wait(desktop)),
    ]
}

/// A mouse button.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) enum Button {
    Left,
    Right,
    Middle,
}

/// One thing to do on the screen. Points and sizes are in the picture's pixels.
#[derive(Debug)]
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) enum Job {
    /// Only look.
    Look,
    /// Look at this part of the screen, at full size.
    Zoom {
        x: u32,
        y: u32,
        width: u32,
        height: u32,
    },
    /// Press and release `button` `count` times at a point.
    Click {
        x: u32,
        y: u32,
        button: Button,
        count: u8,
    },
    /// Hold the left button down from one point to another.
    Drag { from: (u32, u32), to: (u32, u32) },
    /// Turn the wheel over a point, this many clicks; negative is left or up.
    Scroll {
        x: u32,
        y: u32,
        right: i32,
        down: i32,
    },
    /// Type this; a line break presses Enter.
    Type { text: String },
    /// Press these keys together.
    Key { chord: Chord },
}

/// What the screen looks like after a [`Job`].
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) struct Seen {
    /// The picture, as a PNG file.
    pub png: Vec<u8>,
    /// The title of the window in front, if it has one.
    pub window: String,
}

/// This computer's main screen, with its mouse and keyboard. Nothing is
/// started or shown until a tool is first used.
pub struct Desktop {
    /// The screen itself.
    screen: os::Screen,
    /// Held for the whole of a tool call: there is one mouse.
    busy: Mutex<()>,
}

/// A turn's hold on the screen (see [`Desktop::control`]).
pub struct Control(Arc<Desktop>);

impl Drop for Control {
    fn drop(&mut self) {
        self.0.screen.release();
    }
}

impl Desktop {
    /// The main screen, or why it cannot be used: only Windows can so far.
    pub fn new() -> Result<Self> {
        Ok(Self {
            screen: os::Screen::open()?,
            busy: Mutex::default(),
        })
    }

    /// Width and height of the picture the model gets, in pixels.
    pub fn size(&self) -> (u32, u32) {
        self.screen.picture()
    }

    /// Marks a turn that may use the screen. When what is returned is dropped,
    /// at the end of the turn or when it is cancelled, whatever was being
    /// done stops, the light goes, and the person taking over is forgotten.
    pub fn control(self: &Arc<Self>) -> Control {
        Control(Arc::clone(self))
    }

    /// Does `job` and returns what the screen looks like after it, with
    /// `did` (what was done, in words) as the first line of the text.
    async fn act(&self, did: String, job: Job) -> Result<ToolOutput> {
        let _busy = self.busy.lock().await;
        let seen = self.screen.run(job).await?;
        let mut text = did;
        let title: String = seen.window.split_whitespace().collect::<Vec<_>>().join(" ");
        if !title.is_empty() {
            let cut: String = title.chars().take(TITLE_CHARS).collect();
            text.push_str(&format!("\nwindow in front: {cut}"));
        }
        Ok(ToolOutput {
            text,
            images: vec![Image {
                media_type: "image/png".to_owned(),
                data: base64(&seen.png),
            }],
        })
    }

    /// The point (`x`, `y`) of the picture as whole pixels, refused when it
    /// is outside it. Fractions between 0 and 1 are refused as well: they are
    /// a share of the picture's size, which some models give instead of pixels.
    fn point(&self, x: f64, y: f64) -> Result<(u32, u32)> {
        let (width, height) = self.size();
        let inside = (0.0..f64::from(width)).contains(&x) && (0.0..f64::from(height)).contains(&y);
        let shares = x < 1.0 && y < 1.0 && (x.fract() != 0.0 || y.fract() != 0.0);
        if !inside || shares {
            bail!(
                "({x}, {y}) is not a point of the screenshot: give whole pixels, x from 0 to {} \
                 and y from 0 to {}, counted from its top-left corner",
                width.saturating_sub(1),
                height.saturating_sub(1)
            );
        }
        Ok((x.round() as u32, y.round() as u32))
    }

    /// "It is 1280 wide and 720 high", for the tools' descriptions.
    fn measures(&self) -> String {
        let (width, height) = self.size();
        format!("it is {width} wide and {height} high")
    }
}

/// `bytes` in base64, as images travel in a conversation.
fn base64(bytes: &[u8]) -> String {
    const LETTERS: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut text = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for group in bytes.chunks(3) {
        let bits = group
            .iter()
            .fold(0u32, |bits, byte| bits << 8 | u32::from(*byte))
            << (8 * (3 - group.len()));
        for place in 0..4 {
            if place <= group.len() {
                let letter = LETTERS[(bits >> (18 - 6 * place) & 63) as usize];
                text.push(letter as char);
            } else {
                text.push('=');
            }
        }
    }
    text
}

/// One line about a result for the transcript: what was done, then the
/// window it was done in.
fn summary(output: &str) -> String {
    let mut lines = output.lines();
    let did = lines.next().unwrap_or_default();
    match output
        .lines()
        .find_map(|line| line.strip_prefix("window in front: "))
    {
        Some(window) => format!("{did} · {window}"),
        None => did.to_owned(),
    }
}

/// `screenshot {}`: look at the screen without doing anything.
pub struct Screenshot(Arc<Desktop>);

impl Tool for Screenshot {
    fn spec(&self) -> ToolSpec {
        let (width, height) = self.0.size();
        ToolSpec {
            name: "screenshot".into(),
            description: format!(
                "Look at the computer's screen: returns a screenshot of it, {width}x{height} \
                 pixels, and the title of the window in front. Use it to see where things \
                 are before you act. click, drag, type, key, scroll and wait already return \
                 a screenshot, so do not call this right after them."
            ),
            parameters: json!({ "type": "object", "properties": {} }),
        }
    }

    fn run(&self, _arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        Box::pin(self.0.act("took a screenshot".to_owned(), Job::Look))
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `zoom { x, y, width, height }`: a part of the screen at full size.
pub struct Zoom(Arc<Desktop>);

/// Arguments of `zoom`. Numbers are read as floats, since some models write
/// `640.0`.
#[derive(Deserialize)]
struct ZoomArgs {
    x: f64,
    y: f64,
    width: f64,
    height: f64,
}

impl Tool for Zoom {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "zoom".into(),
            description: format!(
                "Look closely at a part of the screen: returns that rectangle of the latest \
                 screenshot enlarged, for text too small to read. `x` and `y` are its top-left \
                 corner and `width` and `height` its size, in pixels of the full screenshot \
                 ({}). The picture returned is only for reading: click by the full \
                 screenshot's coordinates.",
                self.0.measures()
            ),
            parameters: json!({
                "type": "object",
                "properties": {
                    "x": { "type": "integer", "description": "Left edge of the rectangle" },
                    "y": { "type": "integer", "description": "Top edge of the rectangle" },
                    "width": { "type": "integer", "description": "Its width" },
                    "height": { "type": "integer", "description": "Its height" }
                },
                "required": ["x", "y", "width", "height"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<ZoomArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let (x, y) = self.0.point(args.x, args.y)?;
            let (most_wide, most_high) = self.0.size();
            // A rectangle that runs off the screen is cut to it.
            let width = (args.width.round().max(0.0) as u32).min(most_wide - x);
            let height = (args.height.round().max(0.0) as u32).min(most_high - y);
            if width < ZOOM_MIN || height < ZOOM_MIN {
                bail!("the rectangle must be at least {ZOOM_MIN} pixels each way");
            }
            let did = format!("zoomed in on {width}x{height} at ({x}, {y})");
            let job = Job::Zoom {
                x,
                y,
                width,
                height,
            };
            self.0.act(did, job).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `click { x, y, button?, count? }`: click a point.
pub struct Click(Arc<Desktop>);

/// Arguments of `click`.
#[derive(Deserialize)]
struct ClickArgs {
    x: f64,
    y: f64,
    button: Option<String>,
    count: Option<f64>,
}

impl Tool for Click {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "click".into(),
            description: format!(
                "Click a mouse button on the computer's screen, at a point of the latest \
                 screenshot, and return a new screenshot taken after the click. `x` and `y` \
                 are pixels counted from the screenshot's top-left corner; {}. Aim for the \
                 middle of the button, link or field.",
                self.0.measures()
            ),
            parameters: json!({
                "type": "object",
                "properties": {
                    "x": { "type": "integer", "description": "Pixels from the left edge" },
                    "y": { "type": "integer", "description": "Pixels from the top edge" },
                    "button": { "type": "string", "enum": ["left", "right", "middle"], "description": "Which button. Default left; right opens a menu about what is under the pointer" },
                    "count": { "type": "integer", "description": "How many times to click: 2 for a double click, 3 for a triple click. Default 1" }
                },
                "required": ["x", "y"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<ClickArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let (x, y) = self.0.point(args.x, args.y)?;
            let count = args.count.map_or(1.0, f64::round);
            if !(1.0..=3.0).contains(&count) {
                bail!("count must be 1, 2 or 3");
            }
            let (button, with) = match args.button.as_deref().map(str::trim) {
                None | Some("" | "left") => (Button::Left, ""),
                Some("right") => (Button::Right, "right-"),
                Some("middle") => (Button::Middle, "middle-"),
                Some(other) => bail!("{other:?} is not a button: use left, right or middle"),
            };
            let times = match count as u8 {
                1 => "clicked",
                2 => "double-clicked",
                _ => "triple-clicked",
            };
            let job = Job::Click {
                x,
                y,
                button,
                count: count as u8,
            };
            self.0
                .act(format!("{with}{times} at ({x}, {y})"), job)
                .await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `drag { from_x, from_y, to_x, to_y }`: hold the left button from one
/// point to another.
pub struct Drag(Arc<Desktop>);

/// Arguments of `drag`.
#[derive(Deserialize)]
struct DragArgs {
    from_x: f64,
    from_y: f64,
    to_x: f64,
    to_y: f64,
}

impl Tool for Drag {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "drag".into(),
            description: format!(
                "Press the left mouse button at one point of the latest screenshot, move to \
                 another with it held, and let go; returns a new screenshot. For moving a \
                 window or a file, a slider, or selecting text. Points are pixels of the \
                 screenshot; {}.",
                self.0.measures()
            ),
            parameters: json!({
                "type": "object",
                "properties": {
                    "from_x": { "type": "integer", "description": "Where to press: pixels from the left edge" },
                    "from_y": { "type": "integer", "description": "Where to press: pixels from the top edge" },
                    "to_x": { "type": "integer", "description": "Where to let go: pixels from the left edge" },
                    "to_y": { "type": "integer", "description": "Where to let go: pixels from the top edge" }
                },
                "required": ["from_x", "from_y", "to_x", "to_y"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<DragArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let from = self.0.point(args.from_x, args.from_y)?;
            let to = self.0.point(args.to_x, args.to_y)?;
            let did = format!(
                "dragged from ({}, {}) to ({}, {})",
                from.0, from.1, to.0, to.1
            );
            self.0.act(did, Job::Drag { from, to }).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `type { text }`: type on the keyboard.
pub struct Type(Arc<Desktop>);

/// Arguments of `type`.
#[derive(Deserialize)]
struct TypeArgs {
    text: String,
}

impl Tool for Type {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "type".into(),
            description: "Type text on the computer's keyboard, into whatever has the \
                          keyboard, and return a new screenshot. Click the field or the window \
                          first. A line break in the text presses Enter, so end the text with \
                          one to send a search or a form."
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
        let args = parse_args::<TypeArgs>(arguments);
        Box::pin(async move {
            let text = args?.text;
            typeable(&text)?;
            self.0.act(typed(&text), Job::Type { text }).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `key { keys }`: press a key, or several together.
pub struct Key(Arc<Desktop>);

/// Arguments of `key`.
#[derive(Deserialize)]
struct KeyArgs {
    keys: String,
}

impl Tool for Key {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "key".into(),
            description: "Press a key, or several together, on the computer's keyboard, and \
                          return a new screenshot. For what typing text cannot do: enter, tab, \
                          escape, the arrows, and shortcuts such as ctrl+s, alt+tab to change \
                          window, or win to open the Start menu."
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
        let args = parse_args::<KeyArgs>(arguments);
        Box::pin(async move {
            let chord = Chord::parse(&args?.keys)?;
            let did = format!("pressed {}", chord.name());
            self.0.act(did, Job::Key { chord }).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `scroll { direction, amount?, x?, y? }`: turn the mouse wheel.
pub struct Scroll(Arc<Desktop>);

/// Arguments of `scroll`.
#[derive(Deserialize)]
struct ScrollArgs {
    direction: String,
    amount: Option<f64>,
    x: Option<f64>,
    y: Option<f64>,
}

impl Tool for Scroll {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "scroll".into(),
            description: "Turn the mouse wheel on the computer's screen and return a new \
                          screenshot. It scrolls whatever is under the point (`x`, `y`), by \
                          default the middle of the screen: point at the window, list or panel \
                          to scroll."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "direction": { "type": "string", "enum": ["down", "up", "left", "right"], "description": "Which way to move through the content" },
                    "amount": { "type": "integer", "description": format!("About how far, in pixels; programs differ in how far the wheel takes them. Default {SCROLL_DEFAULT}") },
                    "x": { "type": "integer", "description": "Point to scroll at: pixels from the left edge. Default the middle" },
                    "y": { "type": "integer", "description": "Point to scroll at: pixels from the top edge. Default the middle" }
                },
                "required": ["direction"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<ScrollArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let (width, height) = self.0.size();
            let (x, y) = self.0.point(
                args.x.unwrap_or(f64::from(width / 2)),
                args.y.unwrap_or(f64::from(height / 2)),
            )?;
            let amount = args.amount.unwrap_or(SCROLL_DEFAULT);
            if amount <= 0.0 {
                bail!("amount must be more than 0");
            }
            let clicks = (amount / PIXELS_PER_WHEEL_CLICK)
                .round()
                .clamp(1.0, WHEEL_MAX) as i32;
            let direction = args.direction.trim().to_ascii_lowercase();
            let (right, down) = match direction.as_str() {
                "down" => (0, clicks),
                "up" => (0, -clicks),
                "right" => (clicks, 0),
                "left" => (-clicks, 0),
                other => bail!("{other:?} is not a direction: use down, up, left or right"),
            };
            let turns = if clicks == 1 { "click" } else { "clicks" };
            let did = format!("scrolled {direction} {clicks} {turns} of the wheel");
            let job = Job::Scroll { x, y, right, down };
            self.0.act(did, job).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}

/// `wait { seconds? }`: let the computer get on with it, then look.
pub struct Wait(Arc<Desktop>);

/// Arguments of `wait`.
#[derive(Deserialize)]
struct WaitArgs {
    seconds: Option<f64>,
}

impl Tool for Wait {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "wait".into(),
            description: "Wait, then return a new screenshot of the computer's screen. Use \
                          it when a program is still starting or something has not finished."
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
            sleep(std::time::Duration::from_secs_f64(seconds)).await;
            self.0.act(format!("waited {seconds} s"), Job::Look).await
        })
    }

    fn summarize(&self, output: &str) -> String {
        summary(output)
    }
}
