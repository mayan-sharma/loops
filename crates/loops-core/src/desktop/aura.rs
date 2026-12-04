//! How it looks when loops uses the screen (Windows).
//!
//! Two things are drawn, both of them light, neither of them in the way:
//!
//! - **The glow.** Light along the edges of the monitor: a thin bright line
//!   at the very edge and a soft fall-off toward the middle. Its colour
//!   flows slowly round the screen, and a brighter stretch circles it,
//!   unhurried while the model thinks, quicker while it acts. A click or a
//!   key makes the whole of it swell for a moment.
//! - **The pointer's light.** A ring of light under the mouse pointer, a
//!   tail behind it while it moves, and a ripple from every click.
//!
//! When the person takes the computer back the colour drains out of the
//! glow and the pointer's light goes: the pointer is theirs again.
//!
//! Each piece is a window that lets every click through, stays on top, and
//! is kept out of screenshots. Nothing here uses a graphics library: every
//! picture is worked out a pixel at a time into a bitmap that Windows lays
//! over the screen with its own transparency. The glow, the only large one,
//! is four strips along the edges, not a sheet over the screen, and what
//! does not change from frame to frame (how deep a pixel is in the glow, how
//! far round the screen) is worked out once.

use std::{
    collections::VecDeque,
    f32::consts::TAU,
    mem::{size_of, zeroed},
    ptr::{null, null_mut},
    time::{Duration, Instant},
};

use anyhow::{Result, bail};
use windows_sys::Win32::{
    Foundation::{HWND, LPARAM, LRESULT, POINT, SIZE, WPARAM},
    Graphics::Gdi::*,
    System::LibraryLoader::GetModuleHandleW,
    UI::{HiDpi::GetDpiForSystem, WindowsAndMessaging::*},
};

use super::wide;

/// A colour: red, green and blue, each from 0 to 1.
type Rgb = [f32; 3];

/// The colours the glow flows through, and back again: cyan, blue, violet,
/// rose. Neighbours on the colour wheel, so every blend between two of them
/// is a colour too.
const FLOW: [Rgb; 4] = [
    [0.10, 0.89, 1.00],
    [0.24, 0.48, 1.00],
    [0.55, 0.36, 1.00],
    [1.00, 0.31, 0.64],
];
/// What all of it turns to once the person has taken over.
const DRAINED: Rgb = [0.74, 0.77, 0.81];
/// White.
const WHITE: Rgb = [1.0, 1.0, 1.0];

/// Steps round the screen that colours are worked out for.
const ROUND: usize = 1024;

// Sizes are in pixels at normal display scaling.

/// How far the glow reaches in from the edge.
const REACH: f32 = 64.0;
/// How thick the strips holding the glow are: its reach when it swells.
const STRIP: f32 = 92.0;
/// Thickness of the bright line at the very edge.
const LINE: f32 = 2.5;
/// Radius of the light under the pointer.
const HALO: f32 = 24.0;
/// Dots in the pointer's tail, the radius of the first and of the last, and
/// how far apart two are, in radii.
const TAIL: usize = 28;
const TAIL_DOT: (f32, f32) = (6.0, 1.4);
const TAIL_APART: f32 = 0.8;
/// Radius a click's ripple spreads to.
const RIPPLE: f32 = 46.0;

/// How long the pointer's way is remembered, which is how long its tail
/// takes to catch up with it.
const TAIL_TIME: Duration = Duration::from_millis(150);
/// Seconds a click's ripple takes to spread and fade.
const RIPPLE_TIME: f32 = 0.5;
/// Seconds the colours take to flow once round the screen.
const FLOW_TIME: f32 = 18.0;
/// Seconds the bright stretch takes to circle the screen, thinking and acting.
const CIRCLE_TIME: (f32, f32) = (6.0, 2.4);
/// Seconds the bright stretch of the pointer's ring takes to go round it,
/// thinking and acting.
const SPIN_TIME: (f32, f32) = (2.4, 1.1);
/// The least time between two frames: of where the pointer's light is, of
/// what that light looks like, and of the glow. The later ones cost more
/// and change more slowly.
const FRAME: Duration = Duration::from_millis(6);
const HALO_FRAME: Duration = Duration::from_millis(14);
const GLOW_FRAME: Duration = Duration::from_millis(30);
/// How often all of it is put back on top of the other windows, and how
/// often for a moment after a click or a key, which is when a window or a
/// menu comes up that would cover it.
const RAISE: Duration = Duration::from_millis(400);
const RAISE_SOON: (Duration, Duration) = (Duration::from_millis(50), Duration::from_millis(400));

/// `a` on the way to `b`: all `a` at 0, all `b` at 1.
fn mix(a: Rgb, b: Rgb, t: f32) -> Rgb {
    [
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    ]
}

/// 0 at `from` and before it, 1 at `to` and past it, and an easy curve
/// between. `from` may be the larger.
fn smooth(from: f32, to: f32, x: f32) -> f32 {
    let t = ((x - from) / (to - from)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// `value` moved toward `target` as far as `dt` seconds allow, when it gets
/// about two thirds of the way in `time` seconds.
fn ease(value: f32, target: f32, dt: f32, time: f32) -> f32 {
    value + (target - value) * (1.0 - (-dt / time).exp())
}

/// The pixel for `colour` at opacity `alpha`, as Windows wants it: opacity
/// first, then the colour already multiplied by it.
fn pixel(colour: Rgb, alpha: f32) -> u32 {
    let alpha = alpha.clamp(0.0, 1.0);
    let part = |value: f32| (value.clamp(0.0, 1.0) * alpha * 255.0 + 0.5) as u32;
    ((alpha * 255.0 + 0.5) as u32) << 24
        | part(colour[0]) << 16
        | part(colour[1]) << 8
        | part(colour[2])
}

/// `colour` at opacity `alpha` laid over the pixel `under`.
fn over(under: u32, colour: Rgb, alpha: f32) -> u32 {
    let alpha = alpha.clamp(0.0, 1.0);
    if alpha <= 0.0 {
        return under;
    }
    let top = pixel(colour, alpha);
    let keep = 1.0 - alpha;
    let part = |shift: u32| {
        let below = ((under >> shift) & 255) as f32 * keep;
        (((top >> shift) & 255) + (below + 0.5) as u32).min(255) << shift
    };
    part(24) | part(16) | part(8) | part(0)
}

/// The colour `step` steps of [`ROUND`] along the flow: out through the
/// colours of [`FLOW`] and back, so that it has no seam.
fn flow(step: usize) -> Rgb {
    let turn = (step % ROUND) as f32 / ROUND as f32;
    let there_and_back = 1.0 - (2.0 * turn - 1.0).abs();
    let place = there_and_back * (FLOW.len() - 1) as f32;
    let from = (place as usize).min(FLOW.len() - 2);
    mix(
        FLOW[from],
        FLOW[from + 1],
        smooth(0.0, 1.0, place - from as f32),
    )
}

/// The middle of pixel `place` of a picture `wide` pixels wide.
fn middle_of(place: usize, wide: i32) -> (f32, f32) {
    let place = place as i32;
    ((place % wide) as f32 + 0.5, (place / wide) as f32 + 0.5)
}

/// What Windows needs to know to make a bitmap of `size` pixels, four bytes
/// each, rows from the top down.
fn bitmap_of(size: (i32, i32)) -> BITMAPINFO {
    // SAFETY: all zeroes is a valid one of these.
    let mut header: BITMAPINFO = unsafe { zeroed() };
    header.bmiHeader.biSize = size_of::<BITMAPINFOHEADER>() as u32;
    header.bmiHeader.biWidth = size.0;
    // Negative is what says top down.
    header.bmiHeader.biHeight = -size.1;
    header.bmiHeader.biPlanes = 1;
    header.bmiHeader.biBitCount = 32;
    header.bmiHeader.biCompression = BI_RGB;
    header
}

/// One see-through window and the picture shown in it.
struct Layer {
    window: HWND,
    /// The drawing context the picture lives in, and what it held before.
    context: HDC,
    before: HGDIOBJ,
    bitmap: HBITMAP,
    /// The picture's pixels, row after row from the top.
    bits: *mut u32,
    /// Where its top-left corner is on the screen, and its size.
    at: (i32, i32),
    size: (i32, i32),
    /// Whether screenshots show it: Windows would not leave it out, or was
    /// not asked to.
    in_shots: bool,
    /// Where and how opaque it was last shown, if the picture has not been
    /// drawn on since.
    shown: Option<((i32, i32), u8)>,
}

impl Layer {
    /// A window of `size` pixels at `at`, hidden until [`Layer::visible`].
    /// `recordable` leaves it in screenshots and recordings.
    fn new(at: (i32, i32), size: (i32, i32), recordable: bool) -> Result<Self> {
        let size = (size.0.max(1), size.1.max(1));
        // SAFETY: everything made here is checked, and let go of in `drop`
        // or, where this fails halfway, before returning.
        unsafe {
            let module = GetModuleHandleW(null());
            let name = wide("LoopsAura");
            let mut class: WNDCLASSW = zeroed();
            class.lpfnWndProc = Some(layer_proc);
            class.hInstance = module;
            class.lpszClassName = name.as_ptr();
            // Fails when it is there already; fine.
            RegisterClassW(&class);
            let window = CreateWindowExW(
                WS_EX_LAYERED
                    | WS_EX_TRANSPARENT
                    | WS_EX_TOPMOST
                    | WS_EX_TOOLWINDOW
                    | WS_EX_NOACTIVATE,
                name.as_ptr(),
                name.as_ptr(),
                WS_POPUP,
                at.0,
                at.1,
                size.0,
                size.1,
                null_mut(),
                null_mut(),
                module,
                null(),
            );
            if window.is_null() {
                bail!("the light around the screen could not be drawn");
            }
            let screen = GetDC(null_mut());
            let context = CreateCompatibleDC(screen);
            ReleaseDC(null_mut(), screen);
            let mut bits = null_mut();
            let bitmap = CreateDIBSection(
                context,
                &bitmap_of(size),
                DIB_RGB_COLORS,
                &mut bits,
                null_mut(),
                0,
            );
            if bitmap.is_null() || bits.is_null() {
                DeleteDC(context);
                DestroyWindow(window);
                bail!("no memory for the light around the screen");
            }
            let before = SelectObject(context, bitmap);
            let in_shots =
                recordable || SetWindowDisplayAffinity(window, WDA_EXCLUDEFROMCAPTURE) == 0;
            Ok(Self {
                window,
                context,
                before,
                bitmap,
                bits: bits.cast(),
                at,
                size,
                in_shots,
                shown: None,
            })
        }
    }

    /// The picture's pixels, to draw on.
    fn pixels(&mut self) -> &mut [u32] {
        self.shown = None;
        // SAFETY: the bitmap is this many pixels and lives as long as `self`.
        unsafe { std::slice::from_raw_parts_mut(self.bits, (self.size.0 * self.size.1) as usize) }
    }

    /// Shows the picture as it now is, where it was, at `opacity`.
    fn show(&mut self, opacity: f32) {
        self.put(self.at, opacity);
    }

    /// Shows the picture as it now is with its corner at `at`, at `opacity`.
    fn put(&mut self, at: (i32, i32), opacity: f32) {
        let opacity = (opacity.clamp(0.0, 1.0) * 255.0 + 0.5) as u8;
        if self.shown == Some((at, opacity)) {
            return;
        }
        self.at = at;
        self.shown = Some((at, opacity));
        let to = POINT { x: at.0, y: at.1 };
        let size = SIZE {
            cx: self.size.0,
            cy: self.size.1,
        };
        let from = POINT { x: 0, y: 0 };
        let blend = BLENDFUNCTION {
            BlendOp: AC_SRC_OVER as u8,
            BlendFlags: 0,
            SourceConstantAlpha: opacity,
            AlphaFormat: AC_SRC_ALPHA as u8,
        };
        // SAFETY: the window and the context are this layer's own, and
        // Windows has finished drawing on the bitmap before it is read.
        unsafe {
            GdiFlush();
            UpdateLayeredWindow(
                self.window,
                null_mut(),
                &to,
                &size,
                self.context,
                &from,
                0,
                &blend,
                ULW_ALPHA,
            );
        }
    }

    /// Shows or hides the window, without taking the keyboard.
    fn visible(&self, shown: bool) {
        let how = if shown { SW_SHOWNOACTIVATE } else { SW_HIDE };
        // SAFETY: this layer's own window.
        unsafe { ShowWindow(self.window, how) };
    }
}

impl Drop for Layer {
    fn drop(&mut self) {
        // SAFETY: made in `new`, on this thread, and not used after this.
        unsafe {
            DestroyWindow(self.window);
            SelectObject(self.context, self.before);
            DeleteObject(self.bitmap);
            DeleteDC(self.context);
        }
    }
}

/// What a layer's window answers Windows: it is not there when asked what
/// is under the pointer, and has nothing else to say.
unsafe extern "system" fn layer_proc(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match message {
        WM_NCHITTEST => HTTRANSPARENT as LRESULT,
        // SAFETY: everything else is passed on as it came.
        _ => unsafe { DefWindowProcW(window, message, wparam, lparam) },
    }
}

/// One strip of the glow along an edge of the screen.
struct Strip {
    layer: Layer,
    /// For each pixel, how many pixels it is in from the edge.
    depth: Vec<u8>,
    /// For each pixel, how far round the screen it is, in steps of
    /// [`ROUND`], clockwise from the top-left corner.
    round: Vec<u16>,
}

impl Strip {
    /// The strip of `size` at `at` on a screen of `real` pixels.
    fn new(real: (i32, i32), at: (i32, i32), size: (i32, i32), recordable: bool) -> Result<Self> {
        let layer = Layer::new(at, size, recordable)?;
        let (wide, high) = real;
        let all_round = 2.0 * (wide + high) as f32;
        let count = (layer.size.0 * layer.size.1) as usize;
        let (mut depth, mut round) = (Vec::with_capacity(count), Vec::with_capacity(count));
        for y in at.1..at.1 + layer.size.1 {
            for x in at.0..at.0 + layer.size.0 {
                let (from_side, from_top) = (x.min(wide - 1 - x), y.min(high - 1 - y));
                depth.push(from_side.min(from_top).clamp(0, 255) as u8);
                // Along the top, down the right, back along the bottom, up
                // the left.
                let way = if from_top <= from_side {
                    if y < high / 2 {
                        x
                    } else {
                        wide + high + (wide - x)
                    }
                } else if x >= wide / 2 {
                    wide + y
                } else {
                    2 * wide + high + (high - y)
                };
                round.push(((way as f32 / all_round * ROUND as f32) as usize % ROUND) as u16);
            }
        }
        Ok(Self {
            layer,
            depth,
            round,
        })
    }
}

/// Everything drawn while loops uses the screen, and how it is moving.
pub(super) struct Aura {
    /// The screen's size, and pixels here per pixel at normal scaling.
    real: (i32, i32),
    scale: f32,
    /// The glow: top, bottom, left, right.
    strips: Vec<Strip>,
    /// The light under the pointer, its tail, and a click's ripple.
    halo: Layer,
    tail: Vec<Layer>,
    ripple: Layer,

    /// When the pointer's light was last put in its place, when its
    /// picture was last drawn, when the glow was, and when all of it was
    /// last put on top.
    drawn: Instant,
    halo_drawn: Instant,
    glow_drawn: Instant,
    raised: Instant,
    /// Seconds all of this has been up.
    age: f32,
    /// 0 when it is not there, 1 when it is: fades in, and out when `leaving`.
    presence: f32,
    leaving: bool,
    /// How lively it is: calm while the model thinks, full while it acts.
    energy: f32,
    acting: bool,
    /// 1 right after a click or a key, then quickly back to 0.
    swell: f32,
    /// 1 while a mouse button goes down, then quickly back to 0.
    press: f32,
    /// 0 in colour, 1 drained of it: the person has taken over.
    drained: f32,
    /// How far the colours have flowed and the bright stretch has circled,
    /// both in turns round the screen, and how far the bright stretch of
    /// the pointer's ring has turned.
    flowed: f32,
    circled: f32,
    spun: f32,
    /// The colour the tail's dots were last drawn in, coarsely.
    tail_tint: [u8; 3],
    /// Where the pointer has been lately and when, newest first.
    path: VecDeque<(Instant, (f32, f32))>,
    /// When and where the last click was, and when loops last did anything
    /// to the screen.
    clicked: Option<(Instant, (i32, i32))>,
    acted: Option<Instant>,
}

impl Aura {
    /// Makes all of it for a screen of `real` pixels, and lets it fade in.
    /// `recordable` leaves it in screenshots and recordings; otherwise only
    /// the person at the screen sees it.
    pub(super) fn open(real: (i32, i32), recordable: bool) -> Result<Self> {
        // SAFETY: a plain call.
        let scale = unsafe { GetDpiForSystem() }.max(96) as f32 / 96.0;
        let px = |size: f32| (size * scale).round() as i32;
        let (wide, high) = real;
        let strip = px(STRIP).min(high / 4).min(wide / 4);
        let across = (wide, strip);
        let down = (strip, high - 2 * strip);
        let strips = vec![
            Strip::new(real, (0, 0), across, recordable)?,
            Strip::new(real, (0, high - strip), across, recordable)?,
            Strip::new(real, (0, strip), down, recordable)?,
            Strip::new(real, (wide - strip, strip), down, recordable)?,
        ];
        let halo_size = 2 * px(HALO) + 2;
        let halo = Layer::new((0, 0), (halo_size, halo_size), recordable)?;
        let ripple_size = 2 * px(RIPPLE + 10.0);
        let ripple = Layer::new((0, 0), (ripple_size, ripple_size), recordable)?;
        let mut tail = Vec::with_capacity(TAIL);
        for dot in 0..TAIL {
            let radius = Self::tail_dot(dot) * scale;
            let size = (2.0 * radius).ceil() as i32 + 2;
            tail.push(Layer::new((0, 0), (size, size), recordable)?);
        }
        let now = Instant::now();
        let long_ago = |time: Duration| now.checked_sub(time).unwrap_or(now);
        let mut aura = Self {
            real,
            scale,
            strips,
            halo,
            tail,
            ripple,
            drawn: long_ago(FRAME),
            halo_drawn: long_ago(HALO_FRAME),
            glow_drawn: long_ago(GLOW_FRAME),
            raised: now,
            age: 0.0,
            presence: 0.0,
            leaving: false,
            energy: 0.0,
            acting: false,
            swell: 0.0,
            press: 0.0,
            drained: 0.0,
            flowed: 0.0,
            // The bright stretch sets out from the middle of the top edge.
            circled: wide as f32 / (4.0 * (wide + high) as f32),
            spun: 0.0,
            // No colour comes out as this, so the first frame draws them.
            tail_tint: [u8::MAX; 3],
            path: VecDeque::new(),
            clicked: None,
            acted: None,
        };
        aura.frame(false);
        aura.visible(true);
        aura.raise();
        Ok(aura)
    }

    /// The radius of dot `dot` of the tail, at normal scaling: each a little
    /// smaller than the one before.
    fn tail_dot(dot: usize) -> f32 {
        TAIL_DOT.0 + (TAIL_DOT.1 - TAIL_DOT.0) * dot as f32 / (TAIL - 1) as f32
    }

    /// Every window of it, the lowest first.
    fn layers(&self) -> impl DoubleEndedIterator<Item = &Layer> {
        self.strips
            .iter()
            .map(|strip| &strip.layer)
            .chain(&self.tail)
            .chain([&self.halo, &self.ripple])
    }

    /// Puts all of it back on top of the other windows. It is done in one
    /// step, each window told which of the others it sits under, so that at
    /// no moment does one of them show above another it belongs below.
    fn raise(&self) {
        // SAFETY: the windows are this thread's own, none is moved or
        // resized, and the list Windows keeps of the moves is used only
        // while it is good.
        unsafe {
            let mut moves = BeginDeferWindowPos(self.layers().count() as i32);
            let mut above = HWND_TOPMOST;
            for layer in self.layers().rev() {
                if moves.is_null() {
                    return;
                }
                let how = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE;
                moves = DeferWindowPos(moves, layer.window, above, 0, 0, 0, 0, how);
                above = layer.window;
            }
            if !moves.is_null() {
                EndDeferWindowPos(moves);
            }
        }
    }

    /// Whether screenshots show any of it, so that it has to be hidden for
    /// one the model gets.
    pub(super) fn in_shots(&self) -> bool {
        self.layers().any(|layer| layer.in_shots)
    }

    /// Hides all of it, or shows it again.
    pub(super) fn visible(&self, shown: bool) {
        for layer in self.layers() {
            layer.visible(shown);
        }
    }

    /// Says whether loops is doing something on the screen right now, and
    /// not waiting for the model to think.
    pub(super) fn acting(&mut self, acting: bool) {
        self.acting = acting;
    }

    /// A key went down, or something else worth a swell of light.
    pub(super) fn pulse(&mut self) {
        self.swell = 1.0;
        self.acted = Some(Instant::now());
    }

    /// A mouse button went down at `at`.
    pub(super) fn click(&mut self, at: (i32, i32)) {
        self.pulse();
        self.press = 1.0;
        self.clicked = self.acted.map(|when| (when, at));
    }

    /// Starts it fading away. True once it has gone.
    pub(super) fn leave(&mut self) -> bool {
        self.leaving = true;
        self.presence < 0.02
    }

    /// Pixels here for `size` pixels at normal scaling.
    fn px(&self, size: f32) -> f32 {
        size * self.scale
    }

    /// The colour of the glow at the middle of the top edge right now,
    /// which the pointer's light takes.
    fn colour(&self) -> Rgb {
        let top = self.real.0 as f32 / (4.0 * (self.real.0 + self.real.1) as f32);
        let step = ((top - self.flowed).rem_euclid(1.0) * ROUND as f32) as usize;
        mix(flow(step), DRAINED, self.drained)
    }

    /// Moves everything on by the time that has passed and draws what is
    /// due. `stopped` is whether the person has taken over. To be called
    /// often: it does nothing when called sooner than there is to see.
    pub(super) fn frame(&mut self, stopped: bool) {
        let now = Instant::now();
        let passed = now.duration_since(self.drawn);
        if passed < FRAME {
            return;
        }
        self.drawn = now;
        // After a long gap, do not leap.
        let dt = passed.as_secs_f32().min(0.1);
        self.age += dt;
        let (here, fade) = if self.leaving {
            (0.0, 0.09)
        } else {
            (1.0, 0.16)
        };
        self.presence = ease(self.presence, here, dt, fade);
        let lively = match (stopped, self.acting) {
            (true, _) => 0.3,
            (false, true) => 1.0,
            (false, false) => 0.6,
        };
        self.energy = ease(self.energy, lively, dt, 0.25);
        self.drained = ease(self.drained, if stopped { 1.0 } else { 0.0 }, dt, 0.22);
        self.swell = ease(self.swell, 0.0, dt, 0.3);
        self.press = ease(self.press, 0.0, dt, 0.13);
        self.flowed = (self.flowed + dt / FLOW_TIME).fract();
        let quick = smooth(0.6, 1.0, self.energy);
        let circle_time = CIRCLE_TIME.0 + (CIRCLE_TIME.1 - CIRCLE_TIME.0) * quick;
        self.circled = (self.circled + dt / circle_time).fract();
        let spin_time = SPIN_TIME.0 + (SPIN_TIME.1 - SPIN_TIME.0) * quick;
        self.spun = (self.spun + dt / spin_time).fract();

        let mut pointer = POINT { x: 0, y: 0 };
        // SAFETY: fills in the point given.
        unsafe { GetCursorPos(&mut pointer) };
        self.path
            .push_front((now, (pointer.x as f32, pointer.y as f32)));
        while self.path.len() > 1
            && self
                .path
                .back()
                .is_some_and(|(when, _)| now.duration_since(*when) > TAIL_TIME)
        {
            self.path.pop_back();
        }

        self.draw_pointer(now);
        if now.duration_since(self.glow_drawn) >= GLOW_FRAME {
            self.glow_drawn = now;
            self.draw_glow();
        }
        // A menu or a window that asks to be on top would otherwise cover it.
        let just_acted = self
            .acted
            .is_some_and(|when| now.duration_since(when) < RAISE_SOON.1);
        let every = if just_acted { RAISE_SOON.0 } else { RAISE };
        if now.duration_since(self.raised) >= every {
            self.raised = now;
            self.raise();
        }
    }

    /// The glow: for every pixel of the strips, a colour from how far round
    /// the screen it is and an opacity from how deep in it is.
    fn draw_glow(&mut self) {
        // Slow breathing, under everything else.
        let breath = 1.0 + 0.09 * (self.age * TAU / 3.8).sin();
        let reach = self.px(REACH) * (0.82 + 0.18 * self.energy + 0.25 * self.swell);
        let strength = (0.46 + 0.32 * self.energy + 0.3 * self.swell) * breath;
        let (line, bloom_reach) = (self.px(LINE), self.px(5.0));
        // Opacity by depth: the line, a short bright bloom, the long fall-off.
        let mut by_depth = [0u32; 256];
        for (depth, opacity) in by_depth.iter_mut().enumerate() {
            let depth = depth as f32 + 0.5;
            let soft = (1.0 - depth / reach).max(0.0).powf(2.3);
            let bloom = 0.4 * (-depth / bloom_reach).exp();
            let edge = 0.96 * (line + 1.0 - depth).clamp(0.0, 1.0);
            let all = edge.max((strength * (soft + bloom)).min(1.0));
            *opacity = (self.presence * all * 255.0 + 0.5) as u32;
        }
        // Colour and brightness by the way round: the flow, and the bright
        // stretch that circles through it.
        let mut by_round = [([0u32; 3], 0u32); ROUND];
        let flowed = (self.flowed * ROUND as f32) as usize;
        for (step, (colour, gain)) in by_round.iter_mut().enumerate() {
            let turn = step as f32 / ROUND as f32;
            let from_bright = (turn - self.circled + 0.5).rem_euclid(1.0) - 0.5;
            let bright = (-(from_bright / 0.06).powi(2)).exp() * (1.0 - self.drained);
            let base = mix(flow(step + ROUND - flowed), DRAINED, self.drained);
            let lit = mix(base, WHITE, 0.6 * bright);
            *colour = lit.map(|part| (part.clamp(0.0, 1.0) * 255.0 + 0.5) as u32);
            *gain = (256.0 * (1.0 + 1.2 * bright)) as u32;
        }
        for strip in &mut self.strips {
            let Strip {
                layer,
                depth,
                round,
            } = strip;
            let places = depth.iter().zip(round.iter());
            for (here, (depth, round)) in layer.pixels().iter_mut().zip(places) {
                let opacity = by_depth[usize::from(*depth)];
                if opacity == 0 {
                    *here = 0;
                    continue;
                }
                let (colour, gain) = by_round[usize::from(*round)];
                let opacity = ((opacity * gain) >> 8).min(255);
                *here = opacity << 24
                    | (colour[0] * opacity / 255) << 16
                    | (colour[1] * opacity / 255) << 8
                    | (colour[2] * opacity / 255);
            }
            layer.show(1.0);
        }
    }

    /// The pointer's light, its tail, and the ripple of the last click.
    fn draw_pointer(&mut self, now: Instant) {
        let Some(&(_, pointer)) = self.path.front() else {
            return;
        };
        let colour = self.colour();
        let on_screen = (0.0..self.real.0 as f32).contains(&pointer.0)
            && (0.0..self.real.1 as f32).contains(&pointer.1);
        // The person's own pointer gets no light, nor one on another screen.
        let ours = if on_screen {
            self.presence * (1.0 - self.drained)
        } else {
            0.0
        };

        // The halo: a soft glow, and round it a thin ring with one bright
        // stretch, which turns. Both draw in while a button goes down. A
        // faint dark edge outside the ring keeps it visible on a white page.
        let size = self.halo.size.0;
        let middle = size as f32 / 2.0;
        let press = self.press;
        let radius = self.px(HALO) * (1.0 - 0.26 * press);
        let ring = radius * 0.68;
        let line = self.px(1.5);
        let lively = 0.6 + 0.4 * self.energy;
        let turned = self.spun * TAU;
        if now.duration_since(self.halo_drawn) >= HALO_FRAME {
            self.halo_drawn = now;
            for (place, here) in self.halo.pixels().iter_mut().enumerate() {
                let (x, y) = middle_of(place, size);
                let (dx, dy) = (x - middle, y - middle);
                let far = dx.hypot(dy);
                let glow = (0.44 + 0.3 * press) * (-(far / (radius * 0.5)).powi(2)).exp();
                let bright = (0.5 + 0.5 * (dy.atan2(dx) - turned).cos()).powf(2.2);
                let on_ring = (1.0 - (far - ring).abs() / line).clamp(0.0, 1.0);
                let edge = (1.0 - (far - ring - line).abs() / (line * 1.3)).clamp(0.0, 1.0);
                *here = pixel([0.0; 3], 0.2 * edge);
                *here = over(*here, colour, glow * lively);
                let rim = (0.3 + 0.7 * bright) * on_ring * lively;
                *here = over(*here, mix(colour, WHITE, 0.6 * bright), rim);
            }
        }
        let corner = |at: (f32, f32), size: i32| {
            (
                at.0.round() as i32 - size / 2,
                at.1.round() as i32 - size / 2,
            )
        };
        self.halo.put(corner(pointer, size), ours);

        // The tail: dots along the way the pointer came, each a little
        // further back and fainter than the one before. Where the pointer
        // has not been lately there is no dot, so a pointer at rest has none.
        // They take the colour too, and are drawn again only when that has
        // changed enough to see.
        let tint = colour.map(|part| (part * 31.0) as u8);
        if tint != self.tail_tint {
            self.tail_tint = tint;
            for (dot, layer) in self.tail.iter_mut().enumerate() {
                let radius = Self::tail_dot(dot) * self.scale;
                let size = layer.size.0;
                let middle = size as f32 / 2.0;
                for (place, here) in layer.pixels().iter_mut().enumerate() {
                    let (x, y) = middle_of(place, size);
                    let far = (x - middle).hypot(y - middle);
                    let light = (-(far / (radius * 0.62)).powi(2)).exp();
                    let rim = smooth(radius, radius * 0.8, far);
                    *here = pixel(mix(colour, WHITE, 0.6 * light), light * rim);
                }
            }
        }
        let mut way = self.path.iter().map(|(_, at)| *at);
        let mut from = way.next().unwrap_or(pointer);
        let mut to = way.next();
        let (mut walked, mut wanted) = (0.0, 0.0);
        for (dot, layer) in self.tail.iter_mut().enumerate() {
            wanted += Self::tail_dot(dot) * self.scale * TAIL_APART;
            let place = loop {
                let Some(next) = to else {
                    break None;
                };
                let length = (next.0 - from.0).hypot(next.1 - from.1);
                if walked + length >= wanted {
                    let t = (wanted - walked) / length.max(0.001);
                    break Some((
                        from.0 + (next.0 - from.0) * t,
                        from.1 + (next.1 - from.1) * t,
                    ));
                }
                walked += length;
                from = next;
                to = way.next();
            };
            let fade = (1.0 - dot as f32 / TAIL as f32).powf(1.2);
            match place {
                Some(at) => layer.put(corner(at, layer.size.0), 0.9 * ours * fade),
                None => layer.show(0.0),
            }
        }

        // The ripple: spreads fast, then slower, thinning and fading.
        let spread = self
            .clicked
            .map(|(when, at)| (when.elapsed().as_secs_f32() / RIPPLE_TIME, at));
        match spread {
            Some((time, at)) if time < 1.0 => {
                let size = self.ripple.size.0;
                let middle = size as f32 / 2.0;
                let radius = self.px(RIPPLE) * (1.0 - (1.0 - time).powi(3));
                let width = self.px(4.5 - 3.0 * time);
                let fade = (1.0 - time).powf(1.3);
                let tint = mix(colour, WHITE, 0.3);
                for (place, here) in self.ripple.pixels().iter_mut().enumerate() {
                    let (x, y) = middle_of(place, size);
                    let far = (x - middle).hypot(y - middle);
                    let band = (-((far - radius) / width).powi(2)).exp();
                    let fill = 0.16 * (1.0 - time).powi(2) * (radius - far).clamp(0.0, 1.0);
                    *here = pixel(tint, fade * band + fill);
                }
                self.ripple.put((at.0 - size / 2, at.1 - size / 2), ours);
            }
            Some(_) => {
                self.clicked = None;
                self.ripple.show(0.0);
            }
            None => {}
        }
    }
}
