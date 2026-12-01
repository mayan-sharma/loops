//! Model servers on another machine, added with `/connect`.
//!
//! ```text
//!  /connect 10.0.0.5        look on the usual ports   ->  every server found
//!  /connect 10.0.0.5:9000   that port only            ->  the one server there
//!  /connect 10.0.0.5 spark   the same, called `spark` in the model list
//! ```
//!
//! A machine can run several servers at once, each on its own port: a vLLM
//! per model, an Ollama, an LM Studio. Given only a host, [`discover`] asks
//! each of [`SCAN_PORTS`] for its models and keeps whatever answers, so the
//! model list shows all of them and each request goes to the port that serves
//! the model it names. Only inference happens there; tools still run here.
//!
//! Looking over every port is slow when most do not answer, so it happens
//! once, on `/connect`. After that only the servers found then are asked for
//! their models; `/connect` again to pick up one started since.

use std::{collections::HashMap, fmt, sync::Mutex, time::Duration};

use anyhow::{Context, Result, anyhow, bail};
use serde::Deserialize;
use tokio::{sync::mpsc, task::JoinSet};

use crate::{
    Message,
    backend::{BoxFuture, ModelBackend, Provider, lock},
    chat::{ChatDelta, RequestOptions},
    lmstudio::{LmStudio, ModelInfo, ModelState, ServerKind},
    tools::ToolSpec,
};

/// The ports looked at when an address names none: LM Studio's default,
/// vLLM's default and the ones after it (one server per model), a common
/// alternative, and Ollama's default.
pub const SCAN_PORTS: [u16; 14] = [
    1234, 8000, 8001, 8002, 8003, 8004, 8005, 8006, 8007, 8008, 8009, 8010, 8080, 11434,
];

/// How long one port gets to answer during [`discover`].
const PROBE_TIMEOUT: Duration = Duration::from_secs(4);

/// How long Ollama gets to describe its models. Kept well under
/// [`PROBE_TIMEOUT`], since the first such answer after a start can be slow
/// and must not cost the server its place in the list.
const DETAILS_TIMEOUT: Duration = Duration::from_secs(2);

/// [`SCAN_PORTS`] as an error message puts them.
const SCAN_PORTS_TEXT: &str = "1234, 8000-8010, 8080, 11434";

/// How long a server already known to be there gets to list its models.
const KNOWN_TIMEOUT: Duration = Duration::from_secs(5);

/// A machine to look for model servers on, as typed after `/connect`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Address {
    /// `scheme://host`, no port and no trailing slash.
    base: String,
    /// The one port to use; `None` to look on [`SCAN_PORTS`].
    port: Option<u16>,
}

impl Address {
    /// Reads what a user types: a host or IP, optionally with a port, a
    /// scheme, or a trailing `/` or `/v1`. `http://` is assumed.
    ///
    /// ```text
    ///  10.0.0.5                  ->  http://10.0.0.5, the usual ports
    ///  spark-1:9000              ->  http://spark-1:9000
    ///  https://llm.example/v1/   ->  https://llm.example:443
    /// ```
    pub fn parse(input: &str) -> Result<Address> {
        let not_an_address = || anyhow!("not an address: {}", input.trim());
        let text = input.trim().trim_end_matches('/');
        let text = text.strip_suffix("/v1").unwrap_or(text);
        if text.is_empty() || text.contains(char::is_whitespace) {
            return Err(not_an_address());
        }
        // Judged before the slashes went, so `http://` is not the host `http:`.
        let with_scheme = if input.contains("://") {
            text.to_owned()
        } else {
            format!("http://{text}")
        };
        let url = reqwest::Url::parse(&with_scheme).map_err(|_| not_an_address())?;
        let host = url.host_str().ok_or_else(not_an_address)?;
        if !matches!(url.scheme(), "http" | "https") {
            return Err(not_an_address());
        }
        // `Url::port` is `None` for a typed `:80`, hence the look at the text.
        let authority = with_scheme.split_once("://").map_or("", |(_, rest)| rest);
        let typed_port = authority.split('/').next().unwrap_or("").contains(':');
        let port = match (typed_port, url.scheme()) {
            (true, _) => url.port_or_known_default(),
            // An `https` address is one service, not a machine to look over.
            (false, "https") => Some(443),
            (false, _) => None,
        };
        Ok(Address {
            base: format!("{}://{host}", url.scheme()),
            port,
        })
    }

    /// The root URL of every server this address may mean.
    fn urls(&self) -> Vec<String> {
        let url = |port: &u16| format!("{}:{port}", self.base);
        match &self.port {
            Some(port) => vec![url(port)],
            None => SCAN_PORTS.iter().map(url).collect(),
        }
    }
}

/// As saved, and as [`Address::parse`] reads back: `http://10.0.0.5` or
/// `http://10.0.0.5:9000`.
impl fmt::Display for Address {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.base)?;
        match self.port {
            Some(port) => write!(f, ":{port}"),
            None => Ok(()),
        }
    }
}

/// One server that answered, and the chat models it serves.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Server {
    /// Its root URL, e.g. `http://10.0.0.5:11434`.
    pub url: String,
    /// What it is.
    pub kind: ServerKind,
    /// Its models, marked as [`Provider::Remote`]'s.
    pub models: Vec<ModelInfo>,
    /// Ids of the models that say they cannot call tools (Ollama tells;
    /// other servers are taken to be able to).
    pub no_tools: Vec<String>,
}

/// What [`discover`] found at an address.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Discovery {
    /// The servers that listed their models, in port order.
    pub servers: Vec<Server>,
    /// Root URLs of servers that want an API key, which loops cannot send.
    pub locked: Vec<String>,
}

impl Discovery {
    /// The root URLs of the servers found, joined with commas, as they are
    /// saved (see [`Remote::connect`]).
    pub fn server_list(&self) -> String {
        let urls: Vec<&str> = self.servers.iter().map(|s| s.url.as_str()).collect();
        urls.join(",")
    }

    /// Every model found, in server order.
    pub fn models(&self) -> Vec<ModelInfo> {
        let models = self.servers.iter().flat_map(|server| &server.models);
        models.cloned().collect()
    }

    /// One line saying what was found, e.g.
    /// `vLLM on :8001 (1 model) · Ollama on :11434 (3 models)`.
    pub fn summary(&self) -> String {
        let mut parts: Vec<String> = self
            .servers
            .iter()
            .map(|server| {
                let count = server.models.len();
                let models = if count == 1 { "model" } else { "models" };
                format!(
                    "{} on {} ({count} {models})",
                    server.kind,
                    port_of(&server.url)
                )
            })
            .collect();
        for url in &self.locked {
            parts.push(format!("{} needs an API key (skipped)", port_of(url)));
        }
        parts.join(" · ")
    }
}

/// `:8000` of `http://host:8000`.
fn port_of(url: &str) -> &str {
    url.rfind(':').map_or(url, |at| &url[at..])
}

/// `host:8000` of `http://host:8000`.
fn without_scheme(url: &str) -> &str {
    url.split_once("://").map_or(url, |(_, rest)| rest)
}

/// Looks for model servers at `address`: every port it may mean is asked for
/// its models at once, and each gets [`PROBE_TIMEOUT`] to answer. Fails when
/// no server listed its models.
pub async fn discover(address: &Address) -> Result<Discovery> {
    let (discovery, last_error) = ask(address.urls(), PROBE_TIMEOUT).await?;
    if !discovery.servers.is_empty() {
        return Ok(discovery);
    }
    if let Some(url) = discovery.locked.first() {
        bail!("{url} needs an API key, which loops cannot send yet");
    }
    match (address.port, last_error) {
        // One port was asked: its own error says most.
        (Some(_), Some(err)) => Err(err),
        _ => bail!("no model server found at {address} (looked on ports {SCAN_PORTS_TEXT})"),
    }
}

/// Asks each of `urls` for its models at once, giving each `patience` to
/// answer. Returns what answered, in the order of `urls`, and the error of
/// one that did not, if any.
async fn ask(urls: Vec<String>, patience: Duration) -> Result<(Discovery, Option<anyhow::Error>)> {
    let mut probes = JoinSet::new();
    for (index, url) in urls.into_iter().enumerate() {
        probes.spawn(async move {
            let found = tokio::time::timeout(patience, probe(&url)).await;
            let found = found.unwrap_or_else(|_| {
                Err(anyhow!(
                    "{url} did not answer within {}s",
                    patience.as_secs()
                ))
            });
            (index, url, found)
        });
    }
    let mut answers = Vec::new();
    while let Some(answer) = probes.join_next().await {
        answers.push(answer.context("a probe stopped early")?);
    }
    answers.sort_by_key(|(index, ..)| *index);

    let mut discovery = Discovery::default();
    let mut last_error = None;
    for (_, url, found) in answers {
        match found {
            Ok(server) => discovery.servers.push(server),
            Err(err) if wants_a_key(&err) => discovery.locked.push(url),
            Err(err) => last_error = Some(err),
        }
    }
    Ok((discovery, last_error))
}

/// Whether `err` is a server refusing a request for want of a key (401).
fn wants_a_key(err: &anyhow::Error) -> bool {
    err.chain()
        .filter_map(|cause| cause.downcast_ref::<reqwest::Error>())
        .any(|cause| cause.status() == Some(reqwest::StatusCode::UNAUTHORIZED))
}

/// Asks the server at `url` for its models and works out what it is.
async fn probe(url: &str) -> Result<Server> {
    let client = LmStudio::new(url);
    let (mut kind, mut models) = client.list_models_with_kind().await?;
    match kind {
        // LM Studio says itself which models are loaded.
        ServerKind::LmStudio => {}
        // A vLLM server runs what it lists.
        ServerKind::Vllm => mark_loaded(&mut models, None),
        // Ollama lists what is installed; `/api/ps` says what is in memory.
        _ => match ollama_running(url).await {
            Some(running) => {
                kind = ServerKind::Ollama;
                mark_loaded(&mut models, Some(&running));
            }
            None => mark_loaded(&mut models, None),
        },
    }
    let mut no_tools = Vec::new();
    if kind == ServerKind::Ollama {
        // Nice to have: without it a model's window is unknown, and one
        // that cannot call tools is found out on its first request instead.
        let details = tokio::time::timeout(DETAILS_TIMEOUT, ollama_details(url, &models));
        let details = details.await.unwrap_or_default();
        for model in &mut models {
            let Some(detail) = details.get(&model.id) else {
                continue;
            };
            model.max_context_length = model.max_context_length.or(detail.context_length);
            if !detail.tools {
                no_tools.push(model.id.clone());
            }
        }
    }
    for model in &mut models {
        model.provider = Provider::Remote;
    }
    Ok(Server {
        url: url.to_owned(),
        kind,
        models,
        no_tools,
    })
}

/// What Ollama's `POST /api/show` says about one model.
#[derive(Debug)]
struct OllamaDetail {
    /// Whether it can call tools (`tools` among its capabilities).
    tools: bool,
    /// The largest context window it supports, in tokens.
    context_length: Option<u64>,
}

/// Body of `POST /api/show`. Fields the harness does not use are ignored.
#[derive(Debug, Deserialize)]
struct OllamaShow {
    /// E.g. `["completion", "tools", "thinking"]`. Old servers omit it.
    capabilities: Option<Vec<String>>,
    /// Holds `<family>.context_length` among much else.
    #[serde(default)]
    model_info: HashMap<String, serde_json::Value>,
}

/// Asks the Ollama server at `url` about each of `models` at once. A model
/// it does not answer for is left out.
async fn ollama_details(url: &str, models: &[ModelInfo]) -> HashMap<String, OllamaDetail> {
    let http = reqwest::Client::new();
    let mut asks = JoinSet::new();
    for model in models {
        let request = http
            .post(format!("{url}/api/show"))
            .timeout(DETAILS_TIMEOUT)
            .json(&serde_json::json!({ "model": model.id }));
        let id = model.id.clone();
        asks.spawn(async move {
            let response = request.send().await.ok()?.error_for_status().ok()?;
            let show: OllamaShow = response.json().await.ok()?;
            let window = |(key, value): (&String, &serde_json::Value)| {
                key.ends_with(".context_length")
                    .then(|| value.as_u64())
                    .flatten()
            };
            let detail = OllamaDetail {
                // A server too old to say is taken to be able to.
                tools: show
                    .capabilities
                    .is_none_or(|all| all.iter().any(|one| one == "tools")),
                context_length: show.model_info.iter().find_map(window),
            };
            Some((id, detail))
        });
    }
    let mut details = HashMap::new();
    while let Some(answer) = asks.join_next().await {
        if let Ok(Some((id, detail))) = answer {
            details.insert(id, detail);
        }
    }
    details
}

/// Marks the models in `running` (id to context window) as loaded and the
/// rest as not; with no `running`, all of them as loaded.
fn mark_loaded(models: &mut [ModelInfo], running: Option<&HashMap<String, Option<u64>>>) {
    for model in models {
        let window = match running {
            Some(running) => running.get(&model.id),
            None => Some(&model.loaded_context_length),
        };
        match window {
            Some(window) => {
                model.state = ModelState::Loaded;
                model.loaded_context_length = window.or(model.loaded_context_length);
            }
            None => model.state = ModelState::NotLoaded,
        }
    }
}

/// Body of Ollama's `GET /api/ps`: the models in memory.
#[derive(Debug, Deserialize)]
struct OllamaRunning {
    models: Vec<OllamaModel>,
}

/// One entry of `GET /api/ps`.
#[derive(Debug, Deserialize)]
struct OllamaModel {
    name: String,
    context_length: Option<u64>,
}

/// The models an Ollama server at `url` has in memory, each with its context
/// window; `None` when `url` is not an Ollama server.
async fn ollama_running(url: &str) -> Option<HashMap<String, Option<u64>>> {
    let response = reqwest::Client::new()
        .get(format!("{url}/api/ps"))
        .timeout(PROBE_TIMEOUT)
        .send()
        .await
        .ok()?
        .error_for_status()
        .ok()?;
    let running: OllamaRunning = response.json().await.ok()?;
    let entry = |model: OllamaModel| (model.name, model.context_length);
    Some(running.models.into_iter().map(entry).collect())
}

/// What is connected: the address, and where each model seen there lives.
#[derive(Debug)]
struct Connection {
    address: Address,
    /// What the user calls the machine, if they named it.
    name: Option<String>,
    /// Root URLs of the servers found there when it was last looked over;
    /// empty until it has been.
    servers: Vec<String>,
    /// Model id to the server that listed it, as of the last look.
    routes: HashMap<String, Route>,
}

/// Where one model lives.
#[derive(Debug, Clone)]
struct Route {
    server: LmStudio,
    /// What that server is.
    kind: ServerKind,
    /// False when the server says the model cannot call tools.
    tools: bool,
}

/// The connected machine, if any. Starts out not connected.
#[derive(Debug, Default)]
pub struct Remote {
    connection: Mutex<Option<Connection>>,
}

impl Remote {
    /// Uses the machine at `address` (see [`Address::parse`]) from now on.
    /// `servers` are the ones found there before (see
    /// [`Discovery::server_list`]; may be empty), and `name` what the user
    /// calls the machine. Nothing is asked of the servers yet.
    pub fn connect(&self, address: &str, servers: &str, name: Option<&str>) -> Result<()> {
        let address = Address::parse(address)?;
        let servers = servers
            .split(',')
            .map(str::trim)
            .filter(|url| !url.is_empty())
            .map(str::to_owned)
            .collect();
        *lock(&self.connection) = Some(Connection {
            address,
            name: name.map(str::to_owned),
            servers,
            routes: HashMap::new(),
        });
        Ok(())
    }

    /// Uses the machine at `address`, which was just looked over (`found`)
    /// and which the user calls `name`, if anything.
    pub fn connect_to(&self, address: Address, found: &Discovery, name: Option<String>) {
        *lock(&self.connection) = Some(Connection {
            address,
            name,
            servers: found.servers.iter().map(|s| s.url.clone()).collect(),
            routes: routes_of(found),
        });
    }

    /// Forgets the machine; true if there was one.
    pub fn disconnect(&self) -> bool {
        lock(&self.connection).take().is_some()
    }

    /// The connected address, as it is saved.
    pub fn url(&self) -> Option<String> {
        let connection = lock(&self.connection);
        connection.as_ref().map(|c| c.address.to_string())
    }

    /// Whether a machine is connected.
    pub fn connected(&self) -> bool {
        lock(&self.connection).is_some()
    }

    /// What to call the connected machine: its name, else its address.
    pub fn label(&self) -> Option<String> {
        let connection = lock(&self.connection);
        let connection = connection.as_ref()?;
        Some(match &connection.name {
            Some(name) => name.clone(),
            None => connection.address.to_string(),
        })
    }

    /// Where `id` runs: the server that listed it, as `10.0.0.5:8001`, or as
    /// `spark:8001` on a machine named `spark`. For a model no server has
    /// listed, the machine alone.
    pub fn place_of(&self, id: &str) -> Option<String> {
        let connection = lock(&self.connection);
        let connection = connection.as_ref()?;
        let server = connection.routes.get(id).map(|r| r.server.base_url());
        Some(match (&connection.name, server) {
            (Some(name), Some(url)) => format!("{name}{}", port_of(url)),
            (Some(name), None) => name.clone(),
            (None, Some(url)) => without_scheme(url).to_owned(),
            (None, None) => without_scheme(&connection.address.to_string()).to_owned(),
        })
    }

    fn address(&self) -> Result<Address> {
        let connection = lock(&self.connection);
        let connection = connection.as_ref();
        connection
            .map(|c| c.address.clone())
            .context("no server connected; use /connect")
    }

    /// Asks the connected machine for its models again and remembers where
    /// each one is. Only the servers found before are asked, and when none
    /// of them answers the machine counts as down; every port is looked over
    /// only when no servers are known yet.
    async fn look(&self) -> Result<Discovery> {
        let (address, known) = {
            let connection = lock(&self.connection);
            let connection = connection
                .as_ref()
                .context("no server connected; use /connect")?;
            (connection.address.clone(), connection.servers.clone())
        };
        let rescanned = known.is_empty();
        let found = if rescanned {
            discover(&address).await?
        } else {
            let (found, _) = ask(known, KNOWN_TIMEOUT).await?;
            if found.servers.is_empty() {
                let label = self.label().unwrap_or_else(|| address.to_string());
                bail!("{label} is not answering; its models are left out (/connect to look again)");
            }
            found
        };
        // `/disconnect`, or another `/connect`, may have come meanwhile.
        if let Some(connection) = lock(&self.connection).as_mut()
            && connection.address == address
        {
            connection.routes = routes_of(&found);
            // A known server that is down for now stays known.
            if rescanned {
                connection.servers = found.servers.iter().map(|s| s.url.clone()).collect();
            }
        }
        Ok(found)
    }

    /// What kind of server lists `id` (vLLM, Ollama, …), once one has.
    pub fn kind_of(&self, id: &str) -> Option<ServerKind> {
        let connection = lock(&self.connection);
        let route = connection.as_ref().and_then(|c| c.routes.get(id));
        route.map(|route| route.kind)
    }

    /// Whether the server that lists `id` says it cannot call tools. Such a
    /// model is sent none, so it can chat but not read or change anything.
    pub fn lacks_tools(&self, id: &str) -> bool {
        let connection = lock(&self.connection);
        let route = connection.as_ref().and_then(|c| c.routes.get(id));
        route.is_some_and(|route| !route.tools)
    }

    /// Where `id` lives, looking again if it is not known yet.
    async fn route_of(&self, id: &str) -> Result<Route> {
        let known = |remote: &Remote| {
            let connection = lock(&remote.connection);
            connection.as_ref().and_then(|c| c.routes.get(id).cloned())
        };
        if let Some(server) = known(self) {
            return Ok(server);
        }
        self.look().await?;
        let address = self.address()?;
        known(self).ok_or_else(|| anyhow!("no server at {address} serves {id}"))
    }
}

/// Model id to its server. An id two servers list goes to the later one.
fn routes_of(found: &Discovery) -> HashMap<String, Route> {
    let mut routes = HashMap::new();
    for server in &found.servers {
        let client = LmStudio::new(&server.url);
        for model in &server.models {
            let route = Route {
                server: client.clone(),
                kind: server.kind,
                tools: !server.no_tools.contains(&model.id),
            };
            routes.insert(model.id.clone(), route);
        }
    }
    routes
}

impl ModelBackend for Remote {
    /// Nothing to start, and no model is picked on the user's behalf.
    fn start(&self) -> BoxFuture<'_, Result<Option<ModelInfo>>> {
        Box::pin(async { Ok(None) })
    }

    fn list_models(&self) -> BoxFuture<'_, Result<Vec<ModelInfo>>> {
        Box::pin(async move { Ok(self.look().await?.models()) })
    }

    /// Nothing here can load a model, so this only looks `id` up. Ollama and
    /// LM Studio load one that is not in memory when it is first chatted with.
    fn load_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<ModelInfo>> {
        Box::pin(async move {
            let address = self.address()?;
            let models = self.look().await?.models();
            let mut model = models
                .into_iter()
                .find(|model| model.id == id)
                .ok_or_else(|| anyhow!("no server at {address} serves {id}"))?;
            model.state = ModelState::Loaded;
            Ok(model)
        })
    }

    fn unload_model<'a>(&'a self, id: &'a str) -> BoxFuture<'a, Result<()>> {
        Box::pin(async move { bail!("nothing to unload: {id} runs remotely") })
    }

    fn chat<'a>(
        &'a self,
        model: &'a str,
        messages: &'a [Message],
        tools: &'a [ToolSpec],
        options: &'a RequestOptions,
        sink: mpsc::Sender<ChatDelta>,
    ) -> BoxFuture<'a, Result<()>> {
        Box::pin(async move {
            let route = self.route_of(model).await?;
            // Offering tools to a model that cannot call them is refused.
            let tools = if route.tools { tools } else { &[] };
            let first = route
                .server
                .chat(model, messages, tools, options, sink.clone())
                .await;
            let sent = match first {
                // Refused for that reason after all (the server did not say
                // beforehand): remember it, and ask again without tools.
                // Nothing was streamed yet, as the refusal is the whole reply.
                Err(err)
                    if !tools.is_empty()
                        && format!("{err:#}").contains("does not support tools") =>
                {
                    if let Some(connection) = lock(&self.connection).as_mut()
                        && let Some(route) = connection.routes.get_mut(model)
                    {
                        route.tools = false;
                    }
                    route.server.chat(model, messages, &[], options, sink).await
                }
                other => other,
            };
            sent.map_err(|err| {
                // A dead connection says so in a line, not as a stack of causes.
                let cause = err.chain().find_map(|c| c.downcast_ref::<reqwest::Error>());
                let why = match cause {
                    Some(cause) if cause.is_timeout() => "timed out",
                    Some(cause) if cause.is_connect() => "could not connect",
                    _ => return err,
                };
                let place = self.place_of(model).unwrap_or_default();
                anyhow!("{place} is not answering ({why}); is the server still up? /model to pick another")
            })
        })
    }
}
