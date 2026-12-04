//! Windows: the screen, the mouse and the keyboard through the Win32 API,
//! and the watch for the person taking the computer back. What is drawn on
//! the screen meanwhile is in [`aura`].
//!
//! Two threads do it, neither running while the screen is not in use:
//!
//! - The work thread does everything a tool asks, one [`Order`] at a time: it
//!   moves the pointer, presses keys, reads the screen. It also owns what is
//!   drawn on the screen, which is windows, and on Windows those belong to
//!   the thread that made them; so wherever it waits, it draws. It is
//!   started on first use and lives as long as the [`Screen`].
//! - The watch thread only listens to the mouse and the keyboard, from the
//!   first tool call of a turn to the turn's end. Windows hands every input
//!   event to such a listener before anything else and waits for its answer,
//!   so it must answer at once: a thread of its own that does nothing else.
//!
//! A third lives only as long as a screenshot takes to make, a tenth of a
//! second in which the work thread goes on drawing.
//!
//! What the threads share is a few flags, kept in statics because the
//! callbacks Windows calls take no argument of ours. There is one mouse, so
//! one set of flags is all there can be.
//!
//! Sizes: the work thread tells Windows it knows about display scaling, so
//! every number it gets and gives is in the monitor's own pixels, whatever
//! the scaling is set to.

use std::{
    f64::consts::PI,
    ffi::c_void,
    mem::{size_of, zeroed},
    ptr::{null, null_mut},
    sync::{
        Mutex,
        atomic::{AtomicBool, AtomicI32, AtomicU32, Ordering::Relaxed},
        mpsc,
    },
    thread,
    time::{Duration, Instant},
};

use anyhow::{Context, Result, anyhow, bail};
use tokio::sync::oneshot;
use windows_sys::{
    Win32::{
        Foundation::{LPARAM, LRESULT, POINT, WPARAM},
        Graphics::{
            Gdi::*,
            GdiPlus::{
                GdipCreateBitmapFromHBITMAP, GdipDisposeImage, GdipSaveImageToStream,
                GdiplusShutdown, GdiplusStartup, GdiplusStartupInput, GpBitmap, GpImage,
            },
        },
        Media::{timeBeginPeriod, timeEndPeriod},
        System::{
            Com::StructuredStorage::{CreateStreamOnHGlobal, GetHGlobalFromStream},
            LibraryLoader::GetModuleHandleW,
            Memory::{GlobalLock, GlobalSize, GlobalUnlock},
            Threading::GetCurrentThreadId,
        },
        UI::{
            HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetThreadDpiAwarenessContext},
            Input::KeyboardAndMouse::*,
            WindowsAndMessaging::*,
        },
    },
    core::GUID,
};

use self::aura::Aura;
use super::{Button, Job, PICTURE_WIDTH, RECORDABLE_ENV, Seen, TOOK_OVER};
use crate::keys::{Chord, VK_ENTER, VK_META, VK_TAB};

mod aura;

/// The longest the work thread waits without drawing, while a turn uses the
/// screen.
const BEAT: Duration = Duration::from_millis(7);
/// Time between two positions of a gliding pointer.
const STEP: Duration = Duration::from_millis(8);
/// The shortest a glide takes, in milliseconds: long enough to be followed.
const GLIDE_LEAST: f64 = 200.0;
/// The longest a glide takes, in milliseconds.
const GLIDE_MOST: f64 = 640.0;
/// Milliseconds a glide takes per pixel of the way, between those two.
const GLIDE_PER_PIXEL: f64 = 0.42;
/// How far a glide bows out to the side of the straight way there: this
/// share of the way's length, and at most this many pixels.
const BOW: (f64, f64) = (0.07, 60.0);
/// How long a button or a key is held, and the pause before it goes down.
const PRESS: Duration = Duration::from_millis(35);
/// Time between the clicks of a double click: well inside what Windows allows.
const BETWEEN_CLICKS: Duration = Duration::from_millis(70);
/// Time a drag holds still after pressing and before letting go, which is
/// what tells a program it is a drag and not a click.
const HOLD: Duration = Duration::from_millis(90);
/// Time between two typed characters, so that a slow program keeps up.
const KEY_GAP: Duration = Duration::from_millis(8);
/// Time the screen is given to change after an action, before it is read.
const SETTLE: Duration = Duration::from_millis(450);
/// Time the light on the screen is given to come up, before anything moves.
const ARRIVE: Duration = Duration::from_millis(160);
/// Time Windows is given to take the light off the screen, where it has to
/// be hidden for a screenshot.
const CLEAR: Duration = Duration::from_millis(40);
/// The longest the light takes to fade when the turn ends.
const FADE: Duration = Duration::from_millis(450);

/// Pixels the person may move the mouse in one go before it counts as
/// taking over: more than a knock on the desk.
const NUDGE: u32 = 80;
/// Milliseconds without movement after which a move counts as a new one.
const STILL: u32 = 300;

/// How far the mouse wheel turns per click, as Windows counts it.
const WHEEL_CLICK: i32 = 120;
/// The PNG encoder that comes with Windows.
const PNG_ENCODER: GUID = GUID::from_u128(0x557cf406_1a04_11d3_9a73_0000f81ef32e);

/// Set when the person took the computer back; cleared when the turn ends.
static TAKEN: AtomicBool = AtomicBool::new(false);
/// Set when the turn ended, so that what is still being done stops; cleared
/// once the work thread has seen it.
static GIVEN_UP: AtomicBool = AtomicBool::new(false);
/// Where the pointer was at the last mouse event, whoever moved it.
static LAST_X: AtomicI32 = AtomicI32::new(0);
static LAST_Y: AtomicI32 = AtomicI32::new(0);
/// How far the person has moved the mouse in the move going on, in pixels.
static TRAVEL: AtomicU32 = AtomicU32::new(0);
/// When the person last moved the mouse, on Windows's millisecond clock.
static MOVED_AT: AtomicU32 = AtomicU32::new(0);

/// The main monitor.
pub struct Screen {
    /// Its size in its own pixels.
    real: (i32, i32),
    /// The size of the picture the model gets of it.
    picture: (u32, u32),
    /// The line to the work thread, once that is started.
    line: Mutex<Option<mpsc::Sender<Order>>>,
}

/// What the work thread is told.
enum Order {
    /// Do this and send back what the screen looks like after it.
    Do(Job, oneshot::Sender<Result<Seen>>),
    /// The turn is over: let the light on the screen go and stop watching.
    Release,
}

impl Screen {
    /// Measures the main monitor. Nothing is started yet.
    pub fn open() -> Result<Self> {
        // SAFETY: plain calls; the awareness set is put back before returning.
        let real = unsafe {
            let before = SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            let real = (GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
            if !before.is_null() {
                SetThreadDpiAwarenessContext(before);
            }
            real
        };
        if real.0 <= 0 || real.1 <= 0 {
            bail!("this session has no screen to use");
        }
        let wide = (real.0 as u32).min(PICTURE_WIDTH);
        let high = (f64::from(real.1) * f64::from(wide) / f64::from(real.0)).round() as u32;
        Ok(Self {
            real,
            picture: (wide, high.max(1)),
            line: Mutex::new(None),
        })
    }

    /// Width and height of the picture the model gets.
    pub fn picture(&self) -> (u32, u32) {
        self.picture
    }

    /// Has the work thread do `job`, starting it first if need be.
    pub async fn run(&self, job: Job) -> Result<Seen> {
        let (reply, answer) = oneshot::channel();
        let stopped = || anyhow!("the thread that drives the screen stopped");
        {
            let mut line = self
                .line
                .lock()
                .unwrap_or_else(|poison| poison.into_inner());
            if line.is_none() {
                let (orders, inbox) = mpsc::channel();
                let (real, picture) = (self.real, self.picture);
                thread::Builder::new()
                    .name("loops-screen".into())
                    .spawn(move || work(inbox, real, picture))
                    .context("starting the thread that drives the screen")?;
                *line = Some(orders);
            }
            let orders = line.as_ref().ok_or_else(stopped)?;
            if orders.send(Order::Do(job, reply)).is_err() {
                *line = None;
                return Err(stopped());
            }
        }
        answer.await.map_err(|_| stopped())?
    }

    /// Ends the turn's use of the screen: what is being done stops, and the
    /// light and the watch go once it has.
    pub fn release(&self) {
        let line = self
            .line
            .lock()
            .unwrap_or_else(|poison| poison.into_inner());
        if let Some(orders) = line.as_ref() {
            GIVEN_UP.store(true, Relaxed);
            let _ = orders.send(Order::Release);
        }
    }
}

/// The error of whatever was going on when it had to stop, if it has to.
fn halted() -> Result<()> {
    if TAKEN.load(Relaxed) {
        bail!(TOOK_OVER);
    }
    if GIVEN_UP.load(Relaxed) {
        bail!("the turn ended");
    }
    Ok(())
}

/// `text` as Windows takes it: UTF-16 with a zero at the end.
fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().chain([0]).collect()
}

/// Handles what Windows has to say to this thread's windows.
fn pump() {
    // SAFETY: the message is only read after PeekMessageW filled it in.
    unsafe {
        let mut message: MSG = zeroed();
        while PeekMessageW(&mut message, null_mut(), 0, 0, PM_REMOVE) != 0 {
            TranslateMessage(&message);
            DispatchMessageW(&message);
        }
    }
}

/// Waits on this thread for at most `time`, or until Windows has something
/// to say to one of its windows.
fn wait(time: Duration) {
    let time = (time.as_millis() as u32).max(1);
    // SAFETY: waits on no handles, only on time and on messages.
    unsafe { MsgWaitForMultipleObjects(0, null(), 0, time, QS_ALLINPUT) };
}

/// The work thread: does what `orders` say until the [`Screen`] is dropped.
fn work(orders: mpsc::Receiver<Order>, real: (i32, i32), picture: (u32, u32)) {
    let mut gdiplus = 0usize;
    // SAFETY: plain calls; `gdiplus` is closed below only if it was opened.
    unsafe {
        SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let version = GdiplusStartupInput {
            GdiplusVersion: 1,
            DebugEventCallback: 0,
            SuppressBackgroundThread: 0,
            SuppressExternalCodecs: 0,
        };
        GdiplusStartup(&mut gdiplus, &version, null_mut());
    }
    let mut worker = Worker {
        real,
        picture,
        aura: None,
        clock: None,
        watch: None,
    };
    loop {
        // While a turn uses the screen there is light on it to keep moving;
        // the rest of the time there is nothing to do but wait.
        let order = if worker.aura.is_some() {
            pump();
            worker.draw();
            match orders.recv_timeout(BEAT) {
                Ok(order) => order,
                Err(mpsc::RecvTimeoutError::Timeout) => continue,
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
            }
        } else {
            match orders.recv() {
                Ok(order) => order,
                Err(_) => break,
            }
        };
        match order {
            Order::Do(job, reply) => {
                let seen = worker.perform(&job);
                worker.lit(|aura| aura.acting(false));
                let _ = reply.send(seen);
            }
            Order::Release => worker.release(),
        }
    }
    worker.release();
    if gdiplus != 0 {
        // SAFETY: the token GdiplusStartup gave.
        unsafe { GdiplusShutdown(gdiplus) };
    }
}

/// What the work thread keeps.
struct Worker {
    /// Size of the monitor in its own pixels.
    real: (i32, i32),
    /// Size of the picture the model gets.
    picture: (u32, u32),
    /// What is drawn on the screen, while a turn uses it.
    aura: Option<Aura>,
    /// Windows's clock kept quick, for the same time.
    clock: Option<QuickClock>,
    /// The watch for the person taking over, for the same time.
    watch: Option<Watch>,
}

impl Worker {
    /// Starts the watch and lights the screen, if this is the turn's first
    /// use of it.
    fn engage(&mut self) -> Result<()> {
        if self.watch.is_none() {
            self.watch = Some(Watch::start()?);
        }
        if self.aura.is_none() {
            let recordable = std::env::var_os(RECORDABLE_ENV).is_some_and(|set| !set.is_empty());
            self.clock = Some(QuickClock::start());
            self.aura = Some(Aura::open(self.real, recordable)?);
            // Let it be seen before anything moves.
            self.pause(ARRIVE)?;
        }
        Ok(())
    }

    /// Stops the watch, lets the light fade, and forgets how the turn ended.
    fn release(&mut self) {
        // The watch first: what the person does from here on is theirs alone.
        let stopped = TAKEN.load(Relaxed);
        self.watch = None;
        if let Some(mut aura) = self.aura.take() {
            let until = Instant::now() + FADE;
            while !aura.leave() && Instant::now() < until {
                pump();
                aura.frame(stopped);
                wait(STEP);
            }
        }
        pump();
        self.clock = None;
        TAKEN.store(false, Relaxed);
        GIVEN_UP.store(false, Relaxed);
    }

    /// Does `with` to what is drawn on the screen, if anything is.
    fn lit(&mut self, with: impl FnOnce(&mut Aura)) {
        if let Some(aura) = &mut self.aura {
            with(aura);
        }
    }

    /// Draws what is on the screen as it is by now.
    fn draw(&mut self) {
        self.lit(|aura| aura.frame(TAKEN.load(Relaxed)));
    }

    /// Waits for `time`, drawing meanwhile, and gives up with [`halted`]'s
    /// error as soon as there is one.
    fn pause(&mut self, time: Duration) -> Result<()> {
        let until = Instant::now() + time;
        loop {
            pump();
            self.draw();
            halted()?;
            let left = until.saturating_duration_since(Instant::now());
            if left.is_zero() {
                return Ok(());
            }
            wait(left.min(BEAT));
        }
    }

    /// Has `job` done on a thread of its own, and draws until it is.
    fn meanwhile<T: Send>(&mut self, job: impl FnOnce() -> T + Send) -> T {
        thread::scope(|scope| {
            let job = scope.spawn(job);
            while !job.is_finished() {
                pump();
                self.draw();
                wait(Duration::from_millis(2));
            }
            job.join()
                .unwrap_or_else(|panic| std::panic::resume_unwind(panic))
        })
    }

    /// Does `job`, then reads the screen.
    fn perform(&mut self, job: &Job) -> Result<Seen> {
        self.engage()?;
        halted()?;
        self.lit(|aura| aura.acting(true));
        let mut part = None;
        match job {
            Job::Look => {}
            Job::Zoom {
                x,
                y,
                width,
                height,
            } => part = Some((*x, *y, *width, *height)),
            Job::Click {
                x,
                y,
                button,
                count,
            } => self.click(self.real_point(*x, *y), *button, *count)?,
            Job::Drag { from, to } => {
                self.drag(self.real_point(from.0, from.1), self.real_point(to.0, to.1))?
            }
            Job::Scroll { x, y, right, down } => {
                self.scroll(self.real_point(*x, *y), *right, *down)?;
            }
            Job::Type { text } => self.type_text(text)?,
            Job::Key { chord } => self.press(chord)?,
        }
        if !matches!(job, Job::Look | Job::Zoom { .. }) {
            self.pause(SETTLE)?;
        }
        let png = self.capture(part)?;
        Ok(Seen {
            png,
            window: front_title(),
        })
    }

    /// The middle of the picture's pixel (`x`, `y`), in the monitor's pixels.
    fn real_point(&self, x: u32, y: u32) -> (i32, i32) {
        let across = |at: u32, real: i32, picture: u32| {
            let middle = (f64::from(at) + 0.5) * f64::from(real) / f64::from(picture);
            (middle as i32).clamp(0, real - 1)
        };
        (
            across(x, self.real.0, self.picture.0),
            across(y, self.real.1, self.picture.1),
        )
    }

    /// Puts the pointer at a point of the monitor, as a mouse would.
    fn place(&self, at: (i32, i32)) {
        // An absolute position is given in 65536ths of the monitor: aim for
        // the middle of the pixel meant.
        let share =
            |at: i32, size: i32| ((2 * i64::from(at) + 1) * 65536 / (2 * i64::from(size))) as i32;
        mouse(
            MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE,
            share(at.0, self.real.0),
            share(at.1, self.real.1),
            0,
        );
    }

    /// Moves the pointer to `to` the way a hand would, so that the person
    /// can follow it: slowly away, quickly across, slowly in, and unless
    /// `straight`, along a slight bow. `slower` is how many times longer
    /// than usual it takes.
    fn glide(&mut self, to: (i32, i32), slower: f64, straight: bool) -> Result<()> {
        let mut from = POINT { x: 0, y: 0 };
        // SAFETY: fills in the point given.
        unsafe { GetCursorPos(&mut from) };
        // A pointer on another monitor starts from the edge of this one.
        let from = (
            from.x.clamp(0, self.real.0 - 1),
            from.y.clamp(0, self.real.1 - 1),
        );
        let (dx, dy) = (f64::from(to.0 - from.0), f64::from(to.1 - from.1));
        let far = dx.hypot(dy);
        if far >= 1.0 {
            let time = (far * GLIDE_PER_PIXEL).clamp(GLIDE_LEAST, GLIDE_MOST) * slower / 1000.0;
            // The bow goes to the side of the way that is up on the screen.
            let bow = if straight {
                0.0
            } else {
                (far * BOW.0).min(BOW.1) * if dx < 0.0 { -1.0 } else { 1.0 }
            };
            let side = (dy / far * bow, -dx / far * bow);
            let started = Instant::now();
            loop {
                // Where it is depends on the time alone, so a wait that
                // takes longer than asked does not slow the glide down.
                let t = (started.elapsed().as_secs_f64() / time).min(1.0);
                let gone = t * t * t * (t * (6.0 * t - 15.0) + 10.0);
                let out = (PI * gone).sin();
                let along = |from: i32, way: f64, side: f64, size: i32| {
                    ((f64::from(from) + way * gone + side * out).round() as i32).clamp(0, size - 1)
                };
                self.place((
                    along(from.0, dx, side.0, self.real.0),
                    along(from.1, dy, side.1, self.real.1),
                ));
                if t >= 1.0 {
                    break;
                }
                self.pause(STEP)?;
            }
        }
        // If rounding left it a pixel off, put it exactly there.
        let mut now = POINT { x: 0, y: 0 };
        // SAFETY: fills in the point given; then a plain call.
        unsafe {
            GetCursorPos(&mut now);
            if (now.x, now.y) != to {
                SetCursorPos(to.0, to.1);
            }
        }
        Ok(())
    }

    /// Clicks `button` `count` times at `at`.
    fn click(&mut self, at: (i32, i32), button: Button, count: u8) -> Result<()> {
        let (down, up) = match button {
            Button::Left => (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
            Button::Right => (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
            Button::Middle => (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
        };
        self.glide(at, 1.0, false)?;
        self.pause(PRESS)?;
        for click in 0..count {
            if click > 0 {
                self.pause(BETWEEN_CLICKS)?;
            }
            self.lit(|aura| aura.click(at));
            mouse(down, 0, 0, 0);
            // Whatever happens, the button comes up again.
            let held = self.pause(PRESS);
            mouse(up, 0, 0, 0);
            held?;
        }
        Ok(())
    }

    /// Holds the left button down from `from` to `to`, straight across:
    /// where a drag draws a line, it should be the line asked for.
    fn drag(&mut self, from: (i32, i32), to: (i32, i32)) -> Result<()> {
        self.glide(from, 1.0, false)?;
        self.pause(PRESS)?;
        self.lit(|aura| aura.click(from));
        mouse(MOUSEEVENTF_LEFTDOWN, 0, 0, 0);
        let moved = (|| {
            self.pause(HOLD)?;
            self.glide(to, 1.5, true)?;
            self.pause(HOLD)
        })();
        mouse(MOUSEEVENTF_LEFTUP, 0, 0, 0);
        self.lit(|aura| aura.click(to));
        moved
    }

    /// Turns the wheel over `at`: `right` and `down` clicks, negative for
    /// left and up.
    fn scroll(&mut self, at: (i32, i32), right: i32, down: i32) -> Result<()> {
        self.glide(at, 1.0, false)?;
        self.pause(PRESS)?;
        // Windows counts a turn away from the hand, which moves a page up,
        // as positive.
        for _ in 0..down.abs() {
            mouse(MOUSEEVENTF_WHEEL, 0, 0, -WHEEL_CLICK * down.signum());
            self.lit(Aura::pulse);
            self.pause(STEP * 2)?;
        }
        for _ in 0..right.abs() {
            mouse(MOUSEEVENTF_HWHEEL, 0, 0, WHEEL_CLICK * right.signum());
            self.lit(Aura::pulse);
            self.pause(STEP * 2)?;
        }
        Ok(())
    }

    /// Types `text`, a character at a time. A line break is the Enter key
    /// and a tab the Tab key; everything else is sent as the character
    /// itself, so it does not matter which keyboard layout is set.
    fn type_text(&mut self, text: &str) -> Result<()> {
        for unit in text.encode_utf16() {
            match unit {
                0x0D => continue,
                0x0A => {
                    key(VK_ENTER, false, false);
                    key(VK_ENTER, false, true);
                }
                0x09 => {
                    key(VK_TAB, false, false);
                    key(VK_TAB, false, true);
                }
                unit => {
                    keyboard(0, unit, KEYEVENTF_UNICODE, false);
                    keyboard(0, unit, KEYEVENTF_UNICODE, true);
                }
            }
            self.lit(Aura::pulse);
            self.pause(KEY_GAP)?;
        }
        Ok(())
    }

    /// Presses `chord`: the held keys go down, the key is pressed, and they
    /// come up again in reverse, also when this has to stop halfway.
    fn press(&mut self, chord: &Chord) -> Result<()> {
        let held = chord.held();
        self.lit(Aura::pulse);
        let pressed = (|| {
            for vk in &held {
                key(*vk, *vk == VK_META, false);
                self.pause(KEY_GAP)?;
            }
            key(chord.key.vk, chord.key.extended, false);
            self.pause(PRESS)
        })();
        key(chord.key.vk, chord.key.extended, true);
        for vk in held.iter().rev() {
            key(*vk, *vk == VK_META, true);
        }
        pressed
    }

    /// The screen as a PNG file: all of it at the picture's size, or the
    /// `part` of the picture given as (x, y, width, height), at full size
    /// unless that is wider than the picture.
    fn capture(&mut self, part: Option<(u32, u32, u32, u32)>) -> Result<Vec<u8>> {
        let scale = f64::from(self.real.0) / f64::from(self.picture.0);
        let (at, size, out) = match part {
            None => (
                (0, 0),
                self.real,
                (self.picture.0 as i32, self.picture.1 as i32),
            ),
            Some((x, y, width, height)) => {
                let real = |picture: u32| (f64::from(picture) * scale).round() as i32;
                let (left, top) = (
                    real(x).clamp(0, self.real.0 - 1),
                    real(y).clamp(0, self.real.1 - 1),
                );
                let wide = real(width).clamp(1, self.real.0 - left);
                let high = real(height).clamp(1, self.real.1 - top);
                let shrink = (f64::from(self.picture.0) / f64::from(wide)).min(1.0);
                let out = |real: i32| ((f64::from(real) * shrink).round() as i32).max(1);
                ((left, top), (wide, high), (out(wide), out(high)))
            }
        };
        // Light that a screenshot would show is hidden while one is taken:
        // the model is to see the screen, not loops.
        let hide = self.aura.as_ref().is_some_and(Aura::in_shots);
        if hide {
            self.lit(|aura| aura.visible(false));
            if let Err(stopped) = self.pause(CLEAR) {
                self.lit(|aura| aura.visible(true));
                return Err(stopped);
            }
        }
        let shot = self.meanwhile(move || Shot::take(at, size));
        if hide {
            self.lit(|aura| aura.visible(true));
        }
        let shot = shot?;
        self.meanwhile(move || shot.png(out))
    }
}

/// A copy of a part of the screen, as Windows keeps pictures.
struct Shot {
    /// The drawing context the copy lives in, and what it held before.
    context: HDC,
    before: HGDIOBJ,
    bitmap: HBITMAP,
    size: (i32, i32),
}

// SAFETY: what it holds are Windows's names for a picture and for where that
// is drawn, which are good on any thread, and only the one thread that has
// the `Shot` uses them.
unsafe impl Send for Shot {}

impl Shot {
    /// Copies the `size` pixels of the screen whose top-left corner is `at`,
    /// with the pointer drawn in.
    fn take(at: (i32, i32), size: (i32, i32)) -> Result<Self> {
        // SAFETY: everything made here is let go of when the `Shot` is
        // dropped, which it also is when this fails.
        unsafe {
            // The thread this runs on is new, and has yet to say that it
            // counts in the monitor's own pixels.
            SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            let screen = GetDC(null_mut());
            let context = CreateCompatibleDC(screen);
            let bitmap = CreateCompatibleBitmap(screen, size.0, size.1);
            let shot = Self {
                context,
                before: SelectObject(context, bitmap),
                bitmap,
                size,
            };
            let copied = BitBlt(
                context,
                0,
                0,
                size.0,
                size.1,
                screen,
                at.0,
                at.1,
                SRCCOPY | CAPTUREBLT,
            );
            ReleaseDC(null_mut(), screen);
            if bitmap.is_null() || copied == 0 {
                bail!("the screen could not be read");
            }
            draw_pointer(context, at.0, at.1);
            Ok(shot)
        }
    }

    /// The copy as a PNG file, `size` pixels large.
    fn png(self, size: (i32, i32)) -> Result<Vec<u8>> {
        // SAFETY: every object made here is let go of before returning, and
        // the bitmap is taken out of its context before it is encoded.
        unsafe {
            let screen = GetDC(null_mut());
            let context = CreateCompatibleDC(screen);
            let small = CreateCompatibleBitmap(screen, size.0, size.1);
            ReleaseDC(null_mut(), screen);
            let before = SelectObject(context, small);
            // Halftone averages the pixels it folds together, which keeps
            // small text readable.
            SetStretchBltMode(context, HALFTONE);
            SetBrushOrgEx(context, 0, 0, null_mut());
            StretchBlt(
                context,
                0,
                0,
                size.0,
                size.1,
                self.context,
                0,
                0,
                self.size.0,
                self.size.1,
                SRCCOPY,
            );
            SelectObject(context, before);
            let png = if small.is_null() {
                Err(anyhow!("the screen could not be read"))
            } else {
                png_of(small)
            };
            DeleteObject(small);
            DeleteDC(context);
            png
        }
    }
}

impl Drop for Shot {
    fn drop(&mut self) {
        // SAFETY: made in `take`, and not used after this.
        unsafe {
            SelectObject(self.context, self.before);
            DeleteObject(self.bitmap);
            DeleteDC(self.context);
        }
    }
}

/// Draws the mouse pointer into `dc`, a copy of the screen whose top-left
/// corner is the screen's point (`left`, `top`): Windows leaves it out of
/// what it copies, and the model should see where it is.
///
/// # Safety
///
/// `dc` must be a device context with a bitmap selected into it.
unsafe fn draw_pointer(dc: HDC, left: i32, top: i32) {
    // SAFETY: both structures are filled in by Windows before they are read,
    // and the bitmaps GetIconInfo makes are deleted.
    unsafe {
        let mut pointer: CURSORINFO = zeroed();
        pointer.cbSize = size_of::<CURSORINFO>() as u32;
        if GetCursorInfo(&mut pointer) == 0 || pointer.flags & CURSOR_SHOWING == 0 {
            return;
        }
        let mut icon: ICONINFO = zeroed();
        if GetIconInfo(pointer.hCursor, &mut icon) == 0 {
            return;
        }
        DrawIconEx(
            dc,
            pointer.ptScreenPos.x - left - icon.xHotspot as i32,
            pointer.ptScreenPos.y - top - icon.yHotspot as i32,
            pointer.hCursor,
            0,
            0,
            0,
            null_mut(),
            DI_NORMAL,
        );
        if !icon.hbmMask.is_null() {
            DeleteObject(icon.hbmMask);
        }
        if !icon.hbmColor.is_null() {
            DeleteObject(icon.hbmColor);
        }
    }
}

/// `bitmap` as a PNG file, encoded by Windows into memory.
///
/// # Safety
///
/// `bitmap` must be a bitmap that is not selected into a device context.
unsafe fn png_of(bitmap: HBITMAP) -> Result<Vec<u8>> {
    // SAFETY: each pointer is checked before use, the memory behind the
    // stream is read only while locked, and the stream is let go of once.
    unsafe {
        let mut image: *mut GpBitmap = null_mut();
        if GdipCreateBitmapFromHBITMAP(bitmap, null_mut(), &mut image) != 0 || image.is_null() {
            bail!("the screenshot could not be made into a picture");
        }
        let mut stream: *mut c_void = null_mut();
        if CreateStreamOnHGlobal(null_mut(), 1, &mut stream) < 0 || stream.is_null() {
            GdipDisposeImage(image.cast::<GpImage>());
            bail!("no memory for the screenshot");
        }
        let saved = GdipSaveImageToStream(image.cast::<GpImage>(), stream, &PNG_ENCODER, null());
        GdipDisposeImage(image.cast::<GpImage>());
        let mut memory = null_mut();
        let mut bytes = Vec::new();
        if saved == 0 && GetHGlobalFromStream(stream, &mut memory) >= 0 && !memory.is_null() {
            let start = GlobalLock(memory).cast::<u8>();
            if !start.is_null() {
                bytes = std::slice::from_raw_parts(start, GlobalSize(memory)).to_vec();
                GlobalUnlock(memory);
            }
        }
        // Let go of the stream, and its memory with it: the third function
        // of every COM object is the one that does.
        type Release = unsafe extern "system" fn(*mut c_void) -> u32;
        let functions = *stream.cast::<*const Release>();
        (*functions.add(2))(stream);
        // The memory may be longer than the file written into it.
        let end = png_end(&bytes).context("the screenshot could not be encoded")?;
        bytes.truncate(end);
        Ok(bytes)
    }
}

/// Where the PNG file at the start of `bytes` ends: after its `IEND` chunk.
fn png_end(bytes: &[u8]) -> Option<usize> {
    // Eight bytes of signature, then chunks: length, name, data, checksum.
    let mut at = 8;
    loop {
        let head = bytes.get(at..at + 8)?;
        let length = u32::from_be_bytes(head[..4].try_into().ok()?) as usize;
        let end = at.checked_add(length)?.checked_add(12)?;
        if &head[4..] == b"IEND" {
            return (end <= bytes.len()).then_some(end);
        }
        at = end;
    }
}

/// Sends one mouse event: `flags` say which, `x` and `y` where (for a move)
/// and `data` how far (for the wheel).
fn mouse(flags: MOUSE_EVENT_FLAGS, x: i32, y: i32, data: i32) {
    // SAFETY: a zeroed INPUT is valid, and the part written is the one
    // `type` names.
    unsafe {
        let mut input: INPUT = zeroed();
        input.r#type = INPUT_MOUSE;
        input.Anonymous.mi = MOUSEINPUT {
            dx: x,
            dy: y,
            mouseData: data as u32,
            dwFlags: flags,
            time: 0,
            dwExtraInfo: 0,
        };
        SendInput(1, &input, size_of::<INPUT>() as i32);
    }
}

/// Sends one keyboard event: the key with Windows code `vk` (or, when that
/// is 0, the character `scan`) going down or `up`.
fn keyboard(vk: u16, scan: u16, flags: KEYBD_EVENT_FLAGS, up: bool) {
    // SAFETY: as in `mouse`.
    unsafe {
        let mut input: INPUT = zeroed();
        input.r#type = INPUT_KEYBOARD;
        input.Anonymous.ki = KEYBDINPUT {
            wVk: vk,
            wScan: scan,
            dwFlags: flags | if up { KEYEVENTF_KEYUP } else { 0 },
            time: 0,
            dwExtraInfo: 0,
        };
        SendInput(1, &input, size_of::<INPUT>() as i32);
    }
}

/// Moves the key with Windows code `vk` down or `up`.
fn key(vk: u16, extended: bool, up: bool) {
    // SAFETY: a plain call.
    let scan = unsafe { MapVirtualKeyW(u32::from(vk), MAPVK_VK_TO_VSC) } as u16;
    let flags = if extended { KEYEVENTF_EXTENDEDKEY } else { 0 };
    keyboard(vk, scan, flags, up);
}

/// The title of the window in front, or nothing if it has none.
fn front_title() -> String {
    let mut title = [0u16; 512];
    // SAFETY: Windows writes at most as many characters as it is told fit.
    let length = unsafe {
        GetWindowTextW(
            GetForegroundWindow(),
            title.as_mut_ptr(),
            title.len() as i32,
        )
    };
    String::from_utf16_lossy(&title[..length.clamp(0, title.len() as i32) as usize])
}

/// Windows's clock made to tick every millisecond, for as long as this
/// lives. Left alone it ticks every sixteen, and no wait is shorter than a
/// tick: too coarse for a pointer that is to glide.
struct QuickClock;

impl QuickClock {
    /// Quickens the clock.
    fn start() -> Self {
        // SAFETY: a plain call, undone in `drop`.
        unsafe { timeBeginPeriod(1) };
        Self
    }
}

impl Drop for QuickClock {
    fn drop(&mut self) {
        // SAFETY: a plain call, with the number `start` gave.
        unsafe { timeEndPeriod(1) };
    }
}

/// The watch for the person taking over: a thread that Windows tells of
/// every mouse and keyboard event while it runs.
struct Watch {
    /// The thread's number, to tell it to stop.
    thread: u32,
    /// The thread, to wait for it to have stopped.
    done: Option<thread::JoinHandle<()>>,
}

impl Watch {
    /// Starts watching. Fails if Windows will not let it listen: without the
    /// watch there would be no way to stop.
    fn start() -> Result<Self> {
        let mut pointer = POINT { x: 0, y: 0 };
        // SAFETY: fills in the point given.
        unsafe { GetCursorPos(&mut pointer) };
        LAST_X.store(pointer.x, Relaxed);
        LAST_Y.store(pointer.y, Relaxed);
        TRAVEL.store(0, Relaxed);

        let (ready, started) = mpsc::channel();
        let done = thread::Builder::new()
            .name("loops-watch".into())
            .spawn(move || {
                // SAFETY: the hooks are taken out again on this same thread,
                // and the message is only a place for GetMessageW to write.
                unsafe {
                    let module = GetModuleHandleW(null());
                    let mice = SetWindowsHookExW(WH_MOUSE_LL, Some(mouse_seen), module, 0);
                    let keys = SetWindowsHookExW(WH_KEYBOARD_LL, Some(key_seen), module, 0);
                    let listening = !mice.is_null() && !keys.is_null();
                    let _ = ready.send(listening.then(|| GetCurrentThreadId()));
                    if listening {
                        let mut message: MSG = zeroed();
                        while GetMessageW(&mut message, null_mut(), 0, 0) > 0 {}
                    }
                    if !mice.is_null() {
                        UnhookWindowsHookEx(mice);
                    }
                    if !keys.is_null() {
                        UnhookWindowsHookEx(keys);
                    }
                }
            })
            .context("starting the watch for the person taking over")?;
        match started.recv_timeout(Duration::from_secs(3)) {
            Ok(Some(thread)) => Ok(Self {
                thread,
                done: Some(done),
            }),
            _ => bail!(
                "Windows would not let loops listen for you taking the mouse back, so it \
                 will not use the screen"
            ),
        }
    }
}

impl Drop for Watch {
    fn drop(&mut self) {
        // SAFETY: a plain call; the thread ends when it reads the message.
        unsafe { PostThreadMessageW(self.thread, WM_QUIT, 0, 0) };
        if let Some(done) = self.done.take() {
            let _ = done.join();
        }
    }
}

/// Told of every mouse event. One the person made (not one loops sent) is
/// them taking over, unless it is only a nudge of the mouse.
unsafe extern "system" fn mouse_seen(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if code == HC_ACTION as i32 {
        // SAFETY: for this kind of hook `lparam` points to this structure.
        let event = unsafe { &*(lparam as *const MSLLHOOKSTRUCT) };
        let by_person = event.flags & (LLMHF_INJECTED | LLMHF_LOWER_IL_INJECTED) == 0;
        if wparam as u32 == WM_MOUSEMOVE {
            let moved = (event.pt.x - LAST_X.swap(event.pt.x, Relaxed)).unsigned_abs()
                + (event.pt.y - LAST_Y.swap(event.pt.y, Relaxed)).unsigned_abs();
            if by_person {
                if event.time.wrapping_sub(MOVED_AT.swap(event.time, Relaxed)) > STILL {
                    TRAVEL.store(0, Relaxed);
                }
                if TRAVEL.fetch_add(moved, Relaxed) + moved > NUDGE {
                    TAKEN.store(true, Relaxed);
                }
            }
        } else if by_person {
            // A button or the wheel.
            TAKEN.store(true, Relaxed);
        }
    }
    // SAFETY: passes the event on unchanged, as a hook must.
    unsafe { CallNextHookEx(null_mut(), code, wparam, lparam) }
}

/// Told of every keyboard event. Esc pressed by the person is them taking
/// over; the key still reaches the program in front.
unsafe extern "system" fn key_seen(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if code == HC_ACTION as i32 {
        // SAFETY: for this kind of hook `lparam` points to this structure.
        let event = unsafe { &*(lparam as *const KBDLLHOOKSTRUCT) };
        let by_person = event.flags & (LLKHF_INJECTED | LLKHF_LOWER_IL_INJECTED) == 0;
        let down = matches!(wparam as u32, WM_KEYDOWN | WM_SYSKEYDOWN);
        if by_person && down && event.vkCode == u32::from(VK_ESCAPE) {
            TAKEN.store(true, Relaxed);
        }
    }
    // SAFETY: passes the event on unchanged, as a hook must.
    unsafe { CallNextHookEx(null_mut(), code, wparam, lparam) }
}
