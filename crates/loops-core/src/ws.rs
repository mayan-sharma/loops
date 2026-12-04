//! A WebSocket client just large enough to talk to Chrome's DevTools port on
//! this machine (see [`crate::browser`]).
//!
//! It opens a plain `ws://` address, sends and receives text messages, answers
//! pings, and puts a message that arrives in several frames back together.
//! That is all the DevTools protocol uses, so that is all there is: no TLS and
//! no extensions. Two shortcuts are taken that are only sound because the
//! other end is a browser on the loopback interface, with nothing in between:
//!
//! - The handshake sends a fixed key and checks only that the answer is
//!   `101 Switching Protocols`. The key and its echo exist so that a server
//!   which does not speak WebSocket (a cache, a proxy) cannot be mistaken for
//!   one that does.
//! - Frames are masked, as the protocol demands of a client, but the mask is
//!   a counter, not a secret. Unpredictable masks keep a page's script from
//!   forging requests at a proxy; there is no proxy and no page script here.
//!
//! Dropping a [`WebSocket::send`] or [`WebSocket::receive`] future halfway
//! leaves the connection in the middle of a frame: drop the connection with it.

use anyhow::{Context, Result, bail};
use tokio::{
    io::{AsyncBufReadExt, AsyncReadExt, AsyncWriteExt, BufReader},
    net::TcpStream,
};

/// The largest message accepted. A screenshot is a few megabytes at most.
const MAX_MESSAGE: u64 = 64 * 1024 * 1024;
/// The most bytes of handshake answer read before giving up on it.
const MAX_HANDSHAKE: usize = 16 * 1024;
/// The handshake key: the example from RFC 6455 (see the module docs).
const KEY: &str = "dGhlIHNhbXBsZSBub25jZQ==";

/// Frame type: more of the message the last data frame started.
const CONTINUATION: u8 = 0x0;
/// Frame type: a text message, or its first part.
const TEXT: u8 = 0x1;
/// Frame type: a binary message, or its first part.
const BINARY: u8 = 0x2;
/// Frame type: the other end is closing the connection.
const CLOSE: u8 = 0x8;
/// Frame type: answer with a pong carrying the same bytes.
const PING: u8 = 0x9;
/// Frame type: the answer to a ping.
const PONG: u8 = 0xA;

/// An open connection.
pub struct WebSocket {
    /// Buffered for reading; written to directly.
    stream: BufReader<TcpStream>,
    /// Frames sent so far, from which each frame's mask is made.
    sent: u32,
}

impl WebSocket {
    /// Connects to `url`, which must be `ws://host:port/path`.
    pub async fn connect(url: &str) -> Result<Self> {
        let rest = url
            .strip_prefix("ws://")
            .with_context(|| format!("not a ws:// address: {url}"))?;
        let (host, path) = match rest.find('/') {
            Some(at) => rest.split_at(at),
            None => (rest, "/"),
        };
        let stream = TcpStream::connect(host)
            .await
            .with_context(|| format!("connecting to {host}"))?;
        // Each message waits for its answer, so none should wait to be batched.
        let _ = stream.set_nodelay(true);
        let mut stream = BufReader::new(stream);
        let request = format!(
            "GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\n\
             Connection: Upgrade\r\nSec-WebSocket-Key: {KEY}\r\n\
             Sec-WebSocket-Version: 13\r\n\r\n"
        );
        stream
            .get_mut()
            .write_all(request.as_bytes())
            .await
            .with_context(|| format!("sending the handshake to {host}"))?;

        // The status line, then headers up to the blank line that ends them.
        let mut status = String::new();
        let mut read = 0;
        loop {
            let mut line = String::new();
            let n = stream
                .read_line(&mut line)
                .await
                .with_context(|| format!("reading the handshake from {host}"))?;
            read += n;
            if n == 0 || read > MAX_HANDSHAKE {
                bail!("{host} did not finish the WebSocket handshake");
            }
            if status.is_empty() {
                status = line.trim_end().to_owned();
            } else if line.trim_end().is_empty() {
                break;
            }
        }
        if status.split_whitespace().nth(1) != Some("101") {
            bail!("{host} refused the WebSocket handshake: {status}");
        }
        Ok(Self { stream, sent: 0 })
    }

    /// Sends `text` as one message.
    pub async fn send(&mut self, text: &str) -> Result<()> {
        self.write_frame(TEXT, text.as_bytes()).await
    }

    /// The next message. Pings are answered and pongs passed over on the way.
    /// The other end closing the connection is an error.
    pub async fn receive(&mut self) -> Result<String> {
        const CLOSED: &str = "the connection was closed";
        let mut message = Vec::new();
        loop {
            let mut head = [0; 2];
            self.stream.read_exact(&mut head).await.context(CLOSED)?;
            let (last, kind) = (head[0] & 0x80 != 0, head[0] & 0x0F);
            let masked = head[1] & 0x80 != 0;
            let length = match head[1] & 0x7F {
                126 => {
                    let mut wide = [0; 2];
                    self.stream.read_exact(&mut wide).await.context(CLOSED)?;
                    u64::from(u16::from_be_bytes(wide))
                }
                127 => {
                    let mut wide = [0; 8];
                    self.stream.read_exact(&mut wide).await.context(CLOSED)?;
                    u64::from_be_bytes(wide)
                }
                short => u64::from(short),
            };
            if length.saturating_add(message.len() as u64) > MAX_MESSAGE {
                bail!(
                    "a message of more than {} MiB arrived",
                    MAX_MESSAGE / 1024 / 1024
                );
            }
            // A server does not mask what it sends, but may.
            let mut mask = [0; 4];
            if masked {
                self.stream.read_exact(&mut mask).await.context(CLOSED)?;
            }
            let mut payload = vec![0; length as usize];
            self.stream.read_exact(&mut payload).await.context(CLOSED)?;
            if masked {
                apply_mask(&mut payload, mask);
            }
            match kind {
                // Control frames may come between the parts of a message.
                PING => self.write_frame(PONG, &payload).await?,
                PONG => {}
                CLOSE => bail!(CLOSED),
                TEXT | BINARY | CONTINUATION => {
                    if message.is_empty() {
                        message = payload;
                    } else {
                        message.extend_from_slice(&payload);
                    }
                    if last {
                        return Ok(String::from_utf8_lossy(&message).into_owned());
                    }
                }
                other => bail!("a WebSocket frame of unknown type {other} arrived"),
            }
        }
    }

    /// Writes one whole, masked frame of type `kind`.
    async fn write_frame(&mut self, kind: u8, payload: &[u8]) -> Result<()> {
        let mut frame = Vec::with_capacity(payload.len() + 14);
        // The high bit says this frame is the whole message.
        frame.push(0x80 | kind);
        // The high bit of the length says a mask follows.
        match payload.len() {
            short @ 0..126 => frame.push(0x80 | short as u8),
            medium @ 126..=0xFFFF => {
                frame.push(0x80 | 126);
                frame.extend_from_slice(&(medium as u16).to_be_bytes());
            }
            long => {
                frame.push(0x80 | 127);
                frame.extend_from_slice(&(long as u64).to_be_bytes());
            }
        }
        self.sent = self.sent.wrapping_add(1);
        let mask = self.sent.wrapping_mul(0x9E37_79B9).to_be_bytes();
        frame.extend_from_slice(&mask);
        let body = frame.len();
        frame.extend_from_slice(payload);
        apply_mask(&mut frame[body..], mask);
        self.stream
            .get_mut()
            .write_all(&frame)
            .await
            .context("the connection was closed")
    }
}

/// Masks or unmasks `bytes` in place: each is XORed with the mask's bytes in turn.
fn apply_mask(bytes: &mut [u8], mask: [u8; 4]) {
    for (byte, key) in bytes.iter_mut().zip(mask.iter().cycle()) {
        *byte ^= key;
    }
}
