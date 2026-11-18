//! The seam between a front end and whatever serves models.
//!
//! LM Studio ([`crate::lmstudio::LmStudio`]) serves local models and
//! [`crate::anthropic::Anthropic`] serves Claude; a [`Router`] puts the two
//! behind one [`ModelBackend`] and sends each call to the provider of the model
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
}

impl Provider {
    /// The provider a model id belongs to, judged by its name alone: `claude-…`
    /// is Anthropic's, anything else LM Studio's. Only a fallback for ids no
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
        })
    }
}

/// LM Studio and Anthropic behind one [`ModelBackend`].
///
/// Listings are both providers' models, LM Studio's first. Every other call
/// goes to the provider of the model it names: the one a listing reported,
/// else [`Provider::of_model`]. A provider that fails while the other one is
/// usable does not fail the call; its error is kept as a notice instead, for
/// the front end to show (see [`Router::take_notices`]).
pub struct Router {
    lmstudio: Arc<dyn ModelBackend>,
    anthropic: Arc<Anthropic>,
    /// Where Anthropic's calls go: `anthropic` itself, or a fake in tests.
    remote: Arc<dyn ModelBackend>,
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
            providers: Mutex::default(),
            notices: Mutex::default(),
        }
    }

    /// The Anthropic client, for signing in and out.
    pub fn anthropic(&self) -> &Arc<Anthropic> {
        &self.anthropic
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
        }
    }
}

/// Locks `mutex`, ignoring poisoning: what it guards is never left half-written.
fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

impl ModelBackend for Router {
    /// Starts LM Studio. When that fails while Anthropic is signed in, the
    /// error becomes a notice and nothing is loaded; it fails only when no
    /// provider is usable.
    fn start(&self) -> BoxFuture<'_, Result<Option<ModelInfo>>> {
        Box::pin(async move {
            match self.lmstudio.start().await {
                Ok(model) => {
                    self.remember(model.iter());
                    Ok(model)
                }
                Err(err) if self.anthropic.signed_in() => {
                    self.notice(format!(
                        "{}: {err:#}; {} models are available",
                        Provider::LmStudio,
                        Provider::Anthropic
                    ));
                    Ok(None)
                }
                Err(err) => Err(err),
            }
        })
    }

    /// Both providers' models, LM Studio's first. A provider that fails
    /// leaves a notice; the call fails only when no usable provider answered.
    /// Anthropic is asked, and counts, only while signed in.
    fn list_models(&self) -> BoxFuture<'_, Result<Vec<ModelInfo>>> {
        Box::pin(async move {
            let signed_in = self.anthropic.signed_in();
            let (local, remote) = tokio::join!(self.lmstudio.list_models(), async {
                if signed_in {
                    self.remote.list_models().await
                } else {
                    Ok(Vec::new())
                }
            });
            let models = match (local, remote) {
                (Ok(mut local), Ok(remote)) => {
                    local.extend(remote);
                    local
                }
                (Ok(local), Err(err)) => {
                    self.notice(format!("{}: {err:#}", Provider::Anthropic));
                    local
                }
                (Err(err), Ok(remote)) if signed_in => {
                    self.notice(format!("{}: {err:#}", Provider::LmStudio));
                    remote
                }
                (Err(err), Ok(_)) => return Err(err),
                (Err(local), Err(remote)) => {
                    return Err(anyhow!(
                        "{}: {local:#}; {}: {remote:#}",
                        Provider::LmStudio,
                        Provider::Anthropic
                    ));
                }
            };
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::lmstudio::ModelState;

    /// A provider that answers from fixed results and records what it was asked.
    #[derive(Default)]
    struct Fake {
        /// `start` and `list_models` fail with this when set.
        down: Option<&'static str>,
        models: Vec<ModelInfo>,
        /// Every call, as `<method> <id>`.
        calls: Mutex<Vec<String>>,
    }

    impl Fake {
        fn serving(provider: Provider, ids: &[&str]) -> Arc<Fake> {
            Arc::new(Fake {
                models: ids.iter().map(|id| model(id, provider)).collect(),
                ..Fake::default()
            })
        }

        fn down(err: &'static str) -> Arc<Fake> {
            Arc::new(Fake {
                down: Some(err),
                ..Fake::default()
            })
        }

        fn calls(&self) -> Vec<String> {
            self.calls.lock().unwrap().clone()
        }

        fn record(&self, call: String) {
            self.calls.lock().unwrap().push(call);
        }

        fn result<T>(&self, ok: T) -> Result<T> {
            match self.down {
                Some(err) => Err(anyhow!(err)),
                None => Ok(ok),
            }
        }
    }

    fn model(id: &str, provider: Provider) -> ModelInfo {
        ModelInfo {
            id: id.into(),
            kind: "llm".into(),
            arch: None,
            quantization: None,
            state: ModelState::Loaded,
            max_context_length: None,
            loaded_context_length: None,
            capabilities: Vec::new(),
            provider,
            max_output_tokens: None,
        }
    }

    impl ModelBackend for Fake {
        fn start(&self) -> BoxFuture<'_, Result<Option<ModelInfo>>> {
            self.record("start".into());
            Box::pin(async move { self.result(self.models.first().cloned()) })
        }

        fn list_models(&self) -> BoxFuture<'_, Result<Vec<ModelInfo>>> {
            self.record("list".into());
            Box::pin(async move { self.result(self.models.clone()) })
        }

        fn load_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<ModelInfo>> {
            self.record(format!("load {id}"));
            Box::pin(async move { Ok(model(id, Provider::of_model(id))) })
        }

        fn unload_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<()>> {
            self.record(format!("unload {id}"));
            Box::pin(async { Ok(()) })
        }

        fn chat<'a>(
            &'a self,
            model: &'a str,
            _messages: &'a [Message],
            _tools: &'a [ToolSpec],
            _options: &'a RequestOptions,
            _sink: mpsc::Sender<ChatDelta>,
        ) -> BoxFuture<'a, Result<()>> {
            self.record(format!("chat {model}"));
            Box::pin(async { Ok(()) })
        }
    }

    fn anthropic(signed_in: bool) -> Arc<Anthropic> {
        let anthropic = Anthropic::new();
        anthropic.set_key(signed_in.then(|| "sk-ant-test-key".to_owned()));
        Arc::new(anthropic)
    }

    fn router(local: &Arc<Fake>, signed_in: bool, remote: &Arc<Fake>) -> Router {
        Router::with_remote(local.clone(), anthropic(signed_in), remote.clone())
    }

    fn ids(models: &[ModelInfo]) -> Vec<&str> {
        models.iter().map(|m| m.id.as_str()).collect()
    }

    #[test]
    fn providers_print_and_are_guessed_from_the_id() {
        assert_eq!(Provider::LmStudio.to_string(), "LM Studio");
        assert_eq!(Provider::Anthropic.to_string(), "Anthropic");
        assert_eq!(Provider::of_model("claude-opus-5-5"), Provider::Anthropic);
        assert_eq!(Provider::of_model("google/gemma-4-e4b"), Provider::LmStudio);
        assert_eq!(Provider::of_model("my-claude-finetune"), Provider::LmStudio);
        assert_eq!(Provider::default(), Provider::LmStudio);
    }

    #[tokio::test]
    async fn a_failed_lm_studio_start_is_a_notice_when_anthropic_is_signed_in() {
        let remote = Fake::serving(Provider::Anthropic, &["claude-opus-5-5"]);
        let router = router(&Fake::down("`lms` not found"), true, &remote);
        assert_eq!(router.start().await.unwrap(), None);
        assert_eq!(
            router.take_notices(),
            ["LM Studio: `lms` not found; Anthropic models are available"]
        );
        assert!(router.take_notices().is_empty(), "taken once");
        assert!(remote.calls().is_empty(), "Anthropic needs no start");
    }

    #[tokio::test]
    async fn start_fails_when_no_provider_is_usable() {
        let router = router(&Fake::down("`lms` not found"), false, &Fake::down("x"));
        let err = router.start().await.unwrap_err();
        assert_eq!(err.to_string(), "`lms` not found");
        assert!(router.take_notices().is_empty());
    }

    #[tokio::test]
    async fn start_reports_the_model_lm_studio_has_loaded() {
        let local = Fake::serving(Provider::LmStudio, &["qwen"]);
        let router = router(&local, true, &Fake::down("x"));
        assert_eq!(router.start().await.unwrap().unwrap().id, "qwen");
        assert!(router.take_notices().is_empty());
    }

    #[tokio::test]
    async fn listings_join_both_providers_and_keep_one_sides_failure_as_a_notice() {
        let local = Fake::serving(Provider::LmStudio, &["qwen", "gemma"]);
        let remote = Fake::serving(Provider::Anthropic, &["claude-opus-5-5"]);

        let both = router(&local, true, &remote);
        assert_eq!(
            ids(&both.list_models().await.unwrap()),
            ["qwen", "gemma", "claude-opus-5-5"]
        );
        assert!(both.take_notices().is_empty());

        let no_remote = router(&local, true, &Fake::down("401 invalid x-api-key"));
        assert_eq!(
            ids(&no_remote.list_models().await.unwrap()),
            ["qwen", "gemma"]
        );
        assert_eq!(
            no_remote.take_notices(),
            ["Anthropic: 401 invalid x-api-key"]
        );

        let no_local = router(&Fake::down("connection refused"), true, &remote);
        assert_eq!(
            ids(&no_local.list_models().await.unwrap()),
            ["claude-opus-5-5"]
        );
        assert_eq!(no_local.take_notices(), ["LM Studio: connection refused"]);
    }

    #[tokio::test]
    async fn a_listing_fails_when_no_usable_provider_answers() {
        let remote = Fake::serving(Provider::Anthropic, &["claude-opus-5-5"]);
        let signed_out = router(&Fake::down("connection refused"), false, &remote);
        let err = signed_out.list_models().await.unwrap_err();
        assert_eq!(err.to_string(), "connection refused");
        assert!(remote.calls().is_empty(), "not asked while signed out");
        assert!(signed_out.take_notices().is_empty());

        let both_down = router(&Fake::down("connection refused"), true, &Fake::down("401"));
        let err = both_down.list_models().await.unwrap_err();
        assert_eq!(
            err.to_string(),
            "LM Studio: connection refused; Anthropic: 401"
        );
    }

    #[tokio::test]
    async fn calls_go_to_the_listed_provider_else_the_one_the_id_suggests() {
        let local = Fake::serving(Provider::LmStudio, &["qwen"]);
        // Listed by Anthropic under a name that does not start with `claude-`.
        let remote = Fake::serving(Provider::Anthropic, &["sonnet-x"]);
        let router = router(&local, true, &remote);
        router.list_models().await.unwrap();
        assert_eq!(router.provider_of("sonnet-x"), Provider::Anthropic);
        assert_eq!(router.provider_of("claude-unlisted"), Provider::Anthropic);
        assert_eq!(router.provider_of("unlisted"), Provider::LmStudio);

        let (tx, _rx) = mpsc::channel(1);
        let options = RequestOptions::default();
        for id in ["qwen", "sonnet-x", "claude-unlisted"] {
            router
                .chat(id, &[], &[], &options, tx.clone())
                .await
                .unwrap();
        }
        router.load_model("qwen").await.unwrap();
        router.unload_model("sonnet-x").await.unwrap();
        assert_eq!(local.calls(), ["list", "chat qwen", "load qwen"]);
        assert_eq!(
            remote.calls(),
            [
                "list",
                "chat sonnet-x",
                "chat claude-unlisted",
                "unload sonnet-x"
            ]
        );
    }

    #[test]
    fn debug_shows_no_key() {
        let router = Router::new(Fake::serving(Provider::LmStudio, &[]), anthropic(true));
        let shown = format!("{router:?}");
        assert!(!shown.contains("sk-ant-test-key"), "{shown}");
        assert!(shown.contains("key: set"), "{shown}");
    }
}
