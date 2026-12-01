//! The seam between a front end and whatever serves models.
//!
//! LM Studio ([`crate::lmstudio::LmStudio`]) serves local models,
//! [`crate::anthropic::Anthropic`] serves Claude, and a server added with
//! `/connect` ([`crate::remote::Remote`]) serves its own; a [`Router`] puts
//! them behind one [`ModelBackend`] and sends each call to the provider of the model
//! it names. Front ends hold an `Arc<dyn ModelBackend>`, so tests can swap in a
//! fake that needs no running server.

use std::{
    collections::HashMap,
    fmt,
    future::Future,
    pin::Pin,
    sync::{Arc, Mutex, MutexGuard, PoisonError},
};

use anyhow::{Result, anyhow};
use serde::{Deserialize, Serialize};
use tokio::sync::mpsc;

use crate::{
    Message,
    anthropic::Anthropic,
    chat::{ChatDelta, RequestOptions},
    lmstudio::ModelInfo,
    remote::Remote,
    tools::ToolSpec,
};

/// A boxed, sendable future. Trait methods return this so the trait stays
/// object-safe (`async fn` in a trait cannot be called through `dyn`).
pub type BoxFuture<'a, T> = Pin<Box<dyn Future<Output = T> + Send + 'a>>;

/// Something that can be started, asked for its models, told to load or unload
/// one, and chatted with.
pub trait ModelBackend: Send + Sync {
    /// Makes the backend reachable and reports the model already loaded, if any.
    fn start(&self) -> BoxFuture<'_, Result<Option<ModelInfo>>>;

    /// Lists chat-capable models, in the backend's own order.
    fn list_models(&self) -> BoxFuture<'_, Result<Vec<ModelInfo>>>;

    /// Loads `id` and returns its updated entry once it is ready.
    fn load_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<ModelInfo>>;

    /// Unloads `id` and resolves once the backend no longer reports it loaded.
    fn unload_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<()>>;

    /// Sends `messages` to `model`, offering it `tools` (none if empty) under
    /// the limits in `options`, and streams the reply into `sink` as it is
    /// generated. Resolves once the stream ends. To cancel, drop the future
    /// (e.g. abort the task running it).
    fn chat<'a>(
        &'a self,
        model: &'a str,
        messages: &'a [Message],
        tools: &'a [ToolSpec],
        options: &'a RequestOptions,
        sink: mpsc::Sender<ChatDelta>,
    ) -> BoxFuture<'a, Result<()>>;
}

/// Who serves a model.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub enum Provider {
    /// A local LM Studio server.
    #[default]
    LmStudio,
    /// The Anthropic Messages API.
    Anthropic,
    /// The server added with `/connect`.
    Remote,
}

impl Provider {
    /// The provider a model id belongs to, judged by its name alone: `claude-…`
    /// is Anthropic's, anything else LM Studio's (never the `/connect`
    /// server's, whose models are always listed first). Only a fallback for ids no
    /// listing has reported; a listed [`ModelInfo::provider`] is authoritative.
    pub fn of_model(id: &str) -> Provider {
        if id.starts_with("claude-") {
            Provider::Anthropic
        } else {
            Provider::LmStudio
        }
    }
}

impl fmt::Display for Provider {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Provider::LmStudio => "LM Studio",
            Provider::Anthropic => "Anthropic",
            Provider::Remote => "Remote server",
        })
    }
}

/// LM Studio, the `/connect` server and Anthropic behind one [`ModelBackend`].
///
/// Listings are every provider's models, in that order. Every other call
/// goes to the provider of the model it names: the one a listing reported,
/// else [`Provider::of_model`]. A provider that fails while another one is
/// usable does not fail the call; its error is kept as a notice instead, for
/// the front end to show (see [`Router::take_notices`]).
pub struct Router {
    lmstudio: Arc<dyn ModelBackend>,
    anthropic: Arc<Anthropic>,
    /// Where Anthropic's calls go: `anthropic` itself, or a fake in tests.
    remote: Arc<dyn ModelBackend>,
    /// The `/connect` server; asked, and counted, only while connected.
    connection: Arc<Remote>,
    /// The provider of every model a listing, start or load reported.
    providers: Mutex<HashMap<String, Provider>>,
    /// Errors of one provider that did not fail the call, oldest first.
    notices: Mutex<Vec<String>>,
}

impl fmt::Debug for Router {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Router")
            .field("anthropic", &self.anthropic)
            .finish_non_exhaustive()
    }
}

impl Router {
    /// Routes between `lmstudio` (whatever serves local models) and `anthropic`.
    pub fn new(lmstudio: Arc<dyn ModelBackend>, anthropic: Arc<Anthropic>) -> Router {
        let remote: Arc<dyn ModelBackend> = anthropic.clone();
        Router::with_remote(lmstudio, anthropic, remote)
    }

    /// A router whose Anthropic calls go to `remote`, while whether Anthropic
    /// is signed in is read from `anthropic`.
    fn with_remote(
        lmstudio: Arc<dyn ModelBackend>,
        anthropic: Arc<Anthropic>,
        remote: Arc<dyn ModelBackend>,
    ) -> Router {
        Router {
            lmstudio,
            anthropic,
            remote,
            connection: Arc::default(),
            providers: Mutex::default(),
            notices: Mutex::default(),
        }
    }

    /// The Anthropic client, for signing in and out.
    pub fn anthropic(&self) -> &Arc<Anthropic> {
        &self.anthropic
    }

    /// The `/connect` server, for connecting and disconnecting.
    pub fn connection(&self) -> &Arc<Remote> {
        &self.connection
    }

    /// The providers that can serve models without LM Studio right now.
    fn others_usable(&self) -> Vec<Provider> {
        let mut usable = Vec::new();
        if self.connection.connected() {
            usable.push(Provider::Remote);
        }
        if self.anthropic.signed_in() {
            usable.push(Provider::Anthropic);
        }
        usable
    }

    /// The notices gathered since the last call, oldest first, e.g.
    /// `LM Studio: <error>; Anthropic models are available`. Front ends read
    /// them after `start` and after each listing.
    pub fn take_notices(&self) -> Vec<String> {
        std::mem::take(&mut *lock(&self.notices))
    }

    /// Who serves `id`: what a listing said, else [`Provider::of_model`].
    pub fn provider_of(&self, id: &str) -> Provider {
        lock(&self.providers)
            .get(id)
            .copied()
            .unwrap_or_else(|| Provider::of_model(id))
    }

    fn notice(&self, text: String) {
        lock(&self.notices).push(text);
    }

    fn remember<'m>(&self, models: impl IntoIterator<Item = &'m ModelInfo>) {
        let mut providers = lock(&self.providers);
        for model in models {
            providers.insert(model.id.clone(), model.provider);
        }
    }

    fn backend_for(&self, id: &str) -> &dyn ModelBackend {
        match self.provider_of(id) {
            Provider::LmStudio => self.lmstudio.as_ref(),
            Provider::Anthropic => self.remote.as_ref(),
            Provider::Remote => self.connection.as_ref(),
        }
    }
}

/// Locks `mutex`, ignoring poisoning: what it guards is never left half-written.
pub(crate) fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

impl ModelBackend for Router {
    /// Starts LM Studio. When that fails while another provider is usable
    /// (Anthropic signed in, or a server connected), the error becomes a
    /// notice and nothing is loaded; it fails only when no provider is usable.
    fn start(&self) -> BoxFuture<'_, Result<Option<ModelInfo>>> {
        Box::pin(async move {
            match self.lmstudio.start().await {
                Ok(model) => {
                    self.remember(model.iter());
                    Ok(model)
                }
                Err(err) => {
                    let others: Vec<String> = self
                        .others_usable()
                        .iter()
                        .map(Provider::to_string)
                        .collect();
                    if others.is_empty() {
                        return Err(err);
                    }
                    self.notice(format!(
                        "{}: {err:#}; {} models are available",
                        Provider::LmStudio,
                        others.join(" and ")
                    ));
                    Ok(None)
                }
            }
        })
    }

    /// Every provider's models: LM Studio's, the connected server's, then
    /// Anthropic's. A provider that fails leaves a notice; the call fails
    /// only when no provider answered. The server is asked, and counts, only
    /// while connected, and Anthropic only while signed in.
    fn list_models(&self) -> BoxFuture<'_, Result<Vec<ModelInfo>>> {
        Box::pin(async move {
            let (local, connected, remote) = tokio::join!(
                self.lmstudio.list_models(),
                async {
                    match self.connection.connected() {
                        true => Some(self.connection.list_models().await),
                        false => None,
                    }
                },
                async {
                    match self.anthropic.signed_in() {
                        true => Some(self.remote.list_models().await),
                        false => None,
                    }
                }
            );
            let answers = [
                (Provider::LmStudio, Some(local)),
                (Provider::Remote, connected),
                (Provider::Anthropic, remote),
            ];
            let asked = answers
                .iter()
                .filter(|(_, answer)| answer.is_some())
                .count();
            let mut models = Vec::new();
            let mut errors = Vec::new();
            for (provider, answer) in answers {
                match answer {
                    Some(Ok(listed)) => models.extend(listed),
                    Some(Err(err)) => errors.push((provider, err)),
                    None => {}
                }
            }
            if errors.len() == asked {
                // LM Studio alone keeps its error as it is.
                if asked == 1 {
                    return Err(errors.remove(0).1);
                }
                let all: Vec<String> = errors
                    .iter()
                    .map(|(provider, err)| format!("{provider}: {err:#}"))
                    .collect();
                return Err(anyhow!(all.join("; ")));
            }
            for (provider, err) in errors {
                self.notice(match provider {
                    // Its error already names the machine.
                    Provider::Remote => format!("{err:#}"),
                    _ => format!("{provider}: {err:#}"),
                });
            }
            self.remember(&models);
            Ok(models)
        })
    }

    fn load_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<ModelInfo>> {
        Box::pin(async move {
            let model = self.backend_for(id).load_model(id).await?;
            self.remember([&model]);
            Ok(model)
        })
    }

    fn unload_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<()>> {
        self.backend_for(id).unload_model(id)
    }

    fn chat<'a>(
        &'a self,
        model: &'a str,
        messages: &'a [Message],
        tools: &'a [ToolSpec],
        options: &'a RequestOptions,
        sink: mpsc::Sender<ChatDelta>,
    ) -> BoxFuture<'a, Result<()>> {
        self.backend_for(model)
            .chat(model, messages, tools, options, sink)
    }
}
