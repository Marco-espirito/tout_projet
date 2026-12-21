import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Link,
  NavLink,
  Route,
  Routes,
  useLocation,
  useParams,
} from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  Clapperboard,
  Globe2,
  LayoutDashboard,
  LogOut,
  Radio,
  Send,
  Settings2,
  ShieldCheck,
  Database,
  ArrowRight,
  RefreshCw,
} from "lucide-react";
import { api, hasToken, mediaBlob, post, setToken } from "../services/api";
import { useQuery } from "../hooks/useQuery";
import {
  ChannelConnection,
  TeamAdministration,
} from "../components/Administration";
import { Badge, date, Empty, EventsTable, Notice } from "../components/common";
import type {
  Article,
  Channel,
  Editorial,
  Metric,
  NewsEvent,
  Notification,
  Page,
  Publication,
  Script,
  Source,
  User,
  Video,
} from "../types";

const links = [
  ["/", "Dashboard", LayoutDashboard],
  ["/live", "Live News", Radio],
  ["/events", "Événements", Globe2],
  ["/videos", "Vidéos", Clapperboard],
  ["/publications", "Publications", Send],
  ["/sources", "Sources", Database],
  ["/analytics", "Analytics", BarChart3],
  ["/settings", "Paramètres", Settings2],
] as const;
const message = (error: unknown) =>
  error instanceof Error ? error.message : "Erreur inconnue";

export default function App() {
  const currentLocation = useLocation();
  const [authenticated, setAuthenticated] = useState(hasToken()),
    [user, setUser] = useState<User | null>(null),
    [loginError, setLoginError] = useState("");
  useEffect(() => {
    if (authenticated)
      api<User>("/auth/me")
        .then(setUser)
        .catch(() => {
          setToken("");
          setAuthenticated(false);
        });
  }, [authenticated]);
  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const result = await post<{ access_token: string }>("/auth/login", {
        email: form.get("email"),
        password: form.get("password"),
      });
      setToken(result.access_token);
      setAuthenticated(true);
      setLoginError("");
    } catch (error) {
      setLoginError(message(error));
    }
  }
  if (!authenticated)
    return (
      <main className="login">
        <div className="login-card">
          <div className="brand">
            <Globe2 />
            <span>
              GEOFLASH<span className="ai"> AI</span>
            </span>
          </div>
          <span className="eyebrow">VOTRE RÉDACTION INTERNATIONALE</span>
          <h1>
            Comprendre le monde.
            <br />
            <span>Informer avec rigueur.</span>
          </h1>
          <p className="muted">
            Connectez-vous pour suivre les événements, vérifier les sources et
            préparer vos vidéos.
          </p>
          <form onSubmit={login}>
            <label>
              Email
              <input
                name="email"
                type="email"
                autoComplete="username"
                required
              />
            </label>
            <label>
              Mot de passe
              <input
                name="password"
                type="password"
                autoComplete="current-password"
                required
              />
            </label>
            <button type="submit">
              Se connecter <ArrowRight size={18} />
            </button>
          </form>
          {loginError && <Notice>{loginError}</Notice>}
          <p className="muted small">
            Premier accès : créez votre administrateur avec la commande indiquée
            dans le README.
          </p>
        </div>
        <div className="login-art">
          <Globe2 size={260} strokeWidth={0.4} />
          <p>
            Une information.
            <br />
            Plusieurs perspectives.
            <br />
            Une vérification.
          </p>
        </div>
      </main>
    );
  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <Globe2 size={27} />
          <span>
            GEOFLASH<span className="ai"> AI</span>
          </span>
        </div>
        <div className="workspace">
          <span className="workspace-icon">G</span>
          <div>
            Newsroom
            <span className="muted small">
              Organisation {user?.organization_id ?? "…"}
            </span>
          </div>
        </div>
        <span className="nav-label">ESPACE ÉDITORIAL</span>
        <nav>
          {links.map(([path, label, Icon]) => (
            <NavLink key={path} to={path} end={path === "/"}>
              <Icon size={18} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="editorial">
            <ShieldCheck size={19} />
            <div>
              Validation humaine
              <span className="muted small">Avant chaque publication</span>
            </div>
          </div>
          <button
            className="logout"
            onClick={() => {
              setToken("");
              setAuthenticated(false);
              setUser(null);
            }}
          >
            <LogOut size={16} />
            Déconnexion
          </button>
        </div>
      </aside>
      <div className="content">
        <header>
          <div className="muted">
            Newsroom <span>/</span>{" "}
            <b>
              {links.find(([path]) => path === currentLocation.pathname)?.[1] ??
                "Détail"}
            </b>
          </div>
          <div className="header-right">
            <span className="small muted">{user?.email}</span>
            <Link to="/notifications" aria-label="Notifications">
              <Bell size={19} />
            </Link>
            <span className="avatar">
              {user?.email?.[0]?.toUpperCase() ?? "G"}
            </span>
          </div>
        </header>
        <main>
          {user?.environment === "test" && (
            <Notice>
              Environnement de test : articles RSS réels, analyse IA et
              publication non activées.
            </Notice>
          )}
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/live" element={<Live />} />
            <Route path="/events" element={<Events />} />
            <Route path="/events/:id" element={<EventDetail />} />
            <Route path="/videos" element={<Videos />} />
            <Route path="/videos/:id" element={<VideoDetail />} />
            <Route path="/sources" element={<Sources />} />
            <Route path="/publications" element={<Publications />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/notifications" element={<Notifications />} />
            <Route
              path="*"
              element={
                <Empty>
                  Page introuvable. <Link to="/">Retour au dashboard</Link>
                </Empty>
              }
            />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function Title({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="page-title">
      <span className="eyebrow">{eyebrow}</span>
      <h1>{title}</h1>
      <p className="muted">{description}</p>
    </div>
  );
}

function Dashboard() {
  const stats = useQuery<Record<string, number>>("/dashboard", 15000),
    events = useQuery<Page<NewsEvent>>("/events?limit=8", 15000);
  const [notice, setNotice] = useState("");
  return (
    <>
      <div className="title-row">
        <Title
          eyebrow="LE MONDE, EN PERSPECTIVE"
          title="Votre veille internationale"
          description="De l’actualité brute à une information vérifiée, en un seul endroit."
        />
        <button
          onClick={() =>
            post("/collect")
              .then(() => setNotice("Collecte envoyée au worker."))
              .catch((e) => setNotice(message(e)))
          }
        >
          <RefreshCw size={16} />
          Lancer une collecte
        </button>
      </div>
      {(stats.error || events.error || notice) && (
        <Notice>{stats.error || events.error || notice}</Notice>
      )}
      <div className="stats">
        {[
          ["news_today", "Actualités aujourd’hui", Radio],
          ["active_events", "Événements actifs", Globe2],
          ["breaking", "Breaking news", Activity],
          ["videos", "Vidéos créées", Clapperboard],
          ["published", "Publications", Send],
        ].map(([key, label, Icon]) => {
          const Symbol = Icon as typeof Radio;
          return (
            <div className="stat" key={String(key)}>
              <div className="stat-top">
                <span>{String(label)}</span>
                <Symbol size={18} />
              </div>
              <strong>{stats.data?.[String(key)] ?? "—"}</strong>
              <span className="muted small">Données de votre organisation</span>
            </div>
          );
        })}
      </div>
      <section className="panel">
        <div className="panel-title">
          <div>
            <h2>À la une de votre veille</h2>
            <p className="muted small">
              Les événements les plus récemment détectés
            </p>
          </div>
          <Link to="/events" className="text-link">
            Tout voir <ArrowRight size={15} />
          </Link>
        </div>
        {events.loading ? (
          <Empty>Chargement…</Empty>
        ) : (
          <EventsTable events={events.data?.items ?? []} />
        )}
      </section>
      <div className="bottom-grid">
        <section className="panel workflow">
          <span className="eyebrow">VOTRE CHAÎNE ÉDITORIALE</span>
          <h2>Chaque étape compte.</h2>
          <div className="steps">
            {["Collecter", "Croiser", "Analyser", "Créer", "Valider"].map(
              (label, index) => (
                <div key={label}>
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  {label}
                </div>
              ),
            )}
          </div>
        </section>
        <section className="panel principle">
          <ShieldCheck />
          <h2>La confiance avant la vitesse.</h2>
          <p className="muted">
            Les déclarations, les faits corroborés et les informations
            contestées restent distincts. Vous gardez la décision finale.
          </p>
        </section>
      </div>
    </>
  );
}

function Events() {
  const [status, setStatus] = useState(""),
    [offset, setOffset] = useState(0);
  const result = useQuery<Page<NewsEvent>>(
    `/events?limit=20&offset=${offset}${status ? "&status=" + status : ""}`,
    15000,
  );
  return (
    <>
      <Title
        eyebrow="VEILLE & ANALYSE"
        title="Événements"
        description="Retrouvez les sources et le dossier de vérification de chaque événement."
      />
      <div className="toolbar">
        <select
          aria-label="Filtrer par statut"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">Tous les statuts</option>
          {[
            "detected",
            "developing",
            "uncertain",
            "verified",
            "video_ready",
            "published",
            "rejected",
          ].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <span className="muted">{result.data?.total ?? "—"} événements</span>
      </div>
      {result.error && <Notice>{result.error}</Notice>}
      <section className="panel">
        <EventsTable events={result.data?.items ?? []} />
      </section>
      <div className="pagination">
        <button
          className="secondary"
          disabled={offset === 0}
          onClick={() => setOffset(offset - 20)}
        >
          Précédent
        </button>
        <button
          className="secondary"
          disabled={offset + 20 >= (result.data?.total ?? 0)}
          onClick={() => setOffset(offset + 20)}
        >
          Suivant
        </button>
      </div>
    </>
  );
}

function Live() {
  const news = useQuery<Page<Article>>("/news?limit=50", 15000);
  const [connection, setConnection] = useState("Actualisation périodique");
  useEffect(() => {
    let socket: WebSocket | undefined;
    let disposed = false;
    post<{ ticket: string }>("/auth/ws-ticket")
      .then(({ ticket }) => {
        if (disposed) return;
        socket = new WebSocket(
          `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/news?ticket=${encodeURIComponent(ticket)}`,
        );
        socket.onopen = () => setConnection("Connexion en direct");
        socket.onmessage = (event) => {
          if (JSON.parse(event.data).type !== "heartbeat") void news.refresh();
        };
        socket.onclose = () => setConnection("Actualisation périodique");
      })
      .catch(() => setConnection("Actualisation périodique"));
    return () => {
      disposed = true;
      socket?.close();
    };
  }, [news.refresh]);
  return (
    <>
      <Title
        eyebrow="FLUX D’ACTUALITÉ"
        title="Live News"
        description="Les derniers articles collectés. Une détection n’est pas une confirmation."
      />
      <div className="live-status">
        <span className="dot" />
        {connection}
      </div>
      {news.error && <Notice>{news.error}</Notice>}
      <div className="news-list">
        {news.data?.items.map((article) => (
          <article className="panel news-card" key={article.id}>
            <div className="muted small">
              SOURCE #{article.source_id} · {article.language.toUpperCase()} ·{" "}
              {date(article.collected_at)}
            </div>
            <h2>
              <a href={article.url} target="_blank" rel="noreferrer">
                {article.title}
              </a>
            </h2>
            <p className="muted">{article.cleaned_content.slice(0, 350)}</p>
            <span className="small muted">
              Publication : {date(article.published_at)}
            </span>
          </article>
        ))}
        {!news.loading && !news.data?.items.length && (
          <Empty>Aucun article collecté.</Empty>
        )}
      </div>
    </>
  );
}

function EventDetail() {
  const { id } = useParams();
  const event = useQuery<NewsEvent>("/events/" + id, 10000),
    scripts = useQuery<Script[]>(`/events/${id}/scripts`);
  const [duration, setDuration] = useState(60),
    [language, setLanguage] = useState("fr"),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  async function action(path: string, body: unknown = {}) {
    setBusy(true);
    try {
      await post(path, body);
      setNotice("Demande enregistrée.");
      void scripts.refresh();
      void event.refresh();
    } catch (e) {
      setNotice(message(e));
    } finally {
      setBusy(false);
    }
  }
  const item = event.data;
  return (
    <>
      {event.error && <Notice>{event.error}</Notice>}
      {item && (
        <>
          <Link to="/events" className="text-link">
            ← Événements
          </Link>
          <Title
            eyebrow={
              (item.country ?? "INTERNATIONAL") +
              " / " +
              (item.category ?? "À CLASSER")
            }
            title={item.title}
            description={item.summary ?? "Cet événement attend son analyse."}
          />
          <div className="toolbar">
            <Badge status={item.status} />
            {item.sensitive && (
              <span className="badge uncertain">Sujet sensible</span>
            )}
            <button
              disabled={busy}
              onClick={() => action(`/events/${id}/analyze`)}
            >
              Analyser et croiser les sources
            </button>
          </div>
          {notice && <Notice>{notice}</Notice>}
          <div className="score-grid">
            {[
              ["Importance", item.importance_score],
              ["Confiance", item.confidence_score],
              ["Urgence", item.urgency_score],
            ].map(([label, value]) => (
              <div className="stat" key={String(label)}>
                <span>{label}</span>
                <strong>
                  {value ?? "—"}
                  <small>/100</small>
                </strong>
              </div>
            ))}
          </div>
          <div className="detail-grid">
            <section className="panel prose">
              <h2>Dossier de vérification</h2>
              {item.analysis ? (
                Object.entries(item.analysis.fact_check).map(
                  ([kind, entries]) => (
                    <div key={kind}>
                      <h3>
                        {(
                          {
                            confirmed_facts: "Faits corroborés",
                            official_statements: "Déclarations officielles",
                            claims: "Accusations et affirmations",
                            disputed_information: "Informations contestées",
                            unknown_information: "Ce qui reste inconnu",
                            estimates: "Estimations",
                            opinions: "Analyses et opinions",
                          } as Record<string, string>
                        )[kind] ?? kind}
                      </h3>
                      {entries.length ? (
                        <ul>
                          {entries.map((entry, index) => (
                            <li key={index}>
                              {typeof entry === "string" ? entry : entry.text}
                              {typeof entry !== "string" && (
                                <span className="muted small">
                                  {" "}
                                  — articles {entry.article_ids.join(", ")}
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="muted small">Aucun élément identifié.</p>
                      )}
                    </div>
                  ),
                )
              ) : (
                <Empty>Lancez une analyse pour constituer le dossier.</Empty>
              )}
              {item.analysis && (
                <>
                  <h3>Pourquoi c’est important</h3>
                  <p>{item.analysis.summary.why_it_matters}</p>
                  <h3>Entités</h3>
                  <div className="tags">
                    {item.analysis.classification.entities.map((entity) => (
                      <span className="badge" key={entity.name}>
                        {entity.name}
                      </span>
                    ))}
                  </div>
                </>
              )}
            </section>
            <div>
              <section className="panel prose">
                <h2>Sources et chronologie</h2>
                {item.articles?.map((article) => (
                  <div className="source-item" key={article.id}>
                    <a href={article.url} target="_blank" rel="noreferrer">
                      {article.title}
                    </a>
                    <p className="muted small">
                      Article #{article.id} · Source #{article.source_id}
                      <br />
                      {date(article.published_at)}
                    </p>
                  </div>
                ))}
              </section>
              <section className="panel prose production">
                <h2>Préparer une vidéo</h2>
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => action(`/events/${id}/visuals`)}
                >
                  Rechercher des visuels sous licence
                </button>
                <button
                  className="secondary"
                  disabled={
                    busy || !item.analysis?.classification.countries.length
                  }
                  onClick={() =>
                    action(`/events/${id}/map`, {
                      countries: item.analysis?.classification.countries,
                    })
                  }
                >
                  Créer une carte géographique
                </button>
                <label>
                  Format
                  <select
                    value={duration}
                    onChange={(e) => setDuration(Number(e.target.value))}
                  >
                    {[30, 60, 90].map((d) => (
                      <option key={d} value={d}>
                        {d} secondes
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Langue
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                  >
                    <option value="fr">Français</option>
                    <option value="en">English</option>
                  </select>
                </label>
                <button
                  disabled={busy || !item.analysis}
                  onClick={() =>
                    action(`/events/${id}/generate-script`, {
                      duration,
                      language,
                    })
                  }
                >
                  Générer le script
                </button>
                <button
                  className="secondary"
                  disabled={busy || !item.analysis}
                  onClick={() =>
                    action(`/events/${id}/generate-video`, {
                      duration,
                      language,
                      script_id: scripts.data?.[0]?.id,
                    })
                  }
                >
                  Générer la vidéo
                </button>
                <p className="muted small">
                  Voix IA, cartes éditoriales et sous-titres. La vidéo sera
                  soumise à votre validation.
                </p>
              </section>
            </div>
          </div>
          {scripts.data?.map((script) => (
            <ScriptEditor
              key={script.id}
              script={script}
              onSaved={() => scripts.refresh()}
            />
          ))}
        </>
      )}
    </>
  );
}

function ScriptEditor({
  script,
  onSaved,
}: {
  script: Script;
  onSaved: () => void;
}) {
  const [values, setValues] = useState({
      hook: script.hook,
      full_script: script.full_script,
      title: script.title,
      caption: script.caption,
      hashtags: script.hashtags.join(" "),
    }),
    [notice, setNotice] = useState("");
  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      await api(`/scripts/${script.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          ...values,
          hashtags: values.hashtags.split(/\s+/).filter(Boolean),
        }),
      });
      setNotice(
        "Nouvelle version enregistrée. Régénérez la vidéo avec cette version.",
      );
      onSaved();
    } catch (e) {
      setNotice(message(e));
    }
  }
  return (
    <section className="panel prose">
      <h2>
        Script · version {script.version} · {script.duration_target}s
      </h2>
      <div className="tags">
        {script.hooks.map((hook, index) => (
          <span className="hook" key={index}>
            {String.fromCharCode(65 + index)} · {hook}
          </span>
        ))}
      </div>
      <form onSubmit={save}>
        {Object.entries(values).map(([key, value]) => (
          <label key={key}>
            {
              (
                {
                  hook: "Hook",
                  full_script: "Texte narré",
                  title: "Titre",
                  caption: "Description",
                  hashtags: "Hashtags",
                } as Record<string, string>
              )[key]
            }
            {key === "full_script" || key === "caption" ? (
              <textarea
                value={value}
                rows={key === "full_script" ? 6 : 3}
                onChange={(e) =>
                  setValues({ ...values, [key]: e.target.value })
                }
              />
            ) : (
              <input
                value={value}
                onChange={(e) =>
                  setValues({ ...values, [key]: e.target.value })
                }
              />
            )}
          </label>
        ))}
        <button>Enregistrer une nouvelle version</button>
      </form>
      {notice && <Notice>{notice}</Notice>}
    </section>
  );
}

function Videos() {
  const videos = useQuery<Page<Video>>("/videos", 10000);
  return (
    <>
      <Title
        eyebrow="STUDIO ÉDITORIAL"
        title="Vidéos"
        description="Vérifiez le script, les sources et le rendu avant d’approuver."
      />
      {videos.error && <Notice>{videos.error}</Notice>}
      <div className="video-grid">
        {videos.data?.items.map((video) => (
          <Link
            to={"/videos/" + video.id}
            className="panel video-card"
            key={video.id}
          >
            <div className="video-placeholder">
              <Clapperboard size={38} />
              <span>GEOFLASH</span>
            </div>
            <div className="prose">
              <Badge status={video.status} />
              <h2>Vidéo #{video.id}</h2>
              <p className="muted small">
                Événement #{video.event_id} ·{" "}
                {video.duration
                  ? Math.round(video.duration) + " sec"
                  : "En préparation"}
              </p>
              {video.error_code && <Notice>{video.error_code}</Notice>}
            </div>
          </Link>
        ))}
        {!videos.loading && !videos.data?.items.length && (
          <Empty>Créez votre première vidéo depuis un événement analysé.</Empty>
        )}
      </div>
    </>
  );
}

function VideoDetail() {
  const { id } = useParams();
  const video = useQuery<Video>("/videos/" + id, 10000),
    channels = useQuery<Channel[]>("/channels");
  const [url, setUrl] = useState(""),
    [previewId, setPreviewId] = useState<number | null>(null),
    [channel, setChannel] = useState(""),
    [privacy, setPrivacy] = useState(""),
    [options, setOptions] = useState<string[]>([]),
    [notice, setNotice] = useState("");
  const item = video.data;
  useEffect(() => {
    if (!item || !["ready", "approved", "rejected"].includes(item.status))
      return;
    let resource = "";
    let cancelled = false;
    mediaBlob(item.id)
      .then((value) => {
        if (cancelled) {
          URL.revokeObjectURL(value);
          return;
        }
        resource = value;
        setUrl(value);
        setPreviewId(item.id);
      })
      .catch((e) => setNotice(message(e)));
    return () => {
      cancelled = true;
      if (resource) URL.revokeObjectURL(resource);
    };
  }, [item?.id, item?.status]);
  useEffect(() => {
    setPrivacy("");
    setOptions([]);
    if (channel)
      api<{ privacy_level_options: string[] }>(`/channels/${channel}/creator`)
        .then((result) => setOptions(result.privacy_level_options))
        .catch((e) => setNotice(message(e)));
  }, [channel]);
  async function action(path: string, body: unknown = {}) {
    try {
      await post(path, body);
      setNotice("Action enregistrée.");
      void video.refresh();
    } catch (e) {
      setNotice(message(e));
    }
  }
  return (
    <>
      {video.error && <Notice>{video.error}</Notice>}
      {item && (
        <>
          <Title
            eyebrow="VALIDATION HUMAINE"
            title={item.script?.title ?? `Vidéo #${id}`}
            description="Vérifiez le rendu complet et ses sources avant publication."
          />
          {notice && <Notice>{notice}</Notice>}
          <div className="detail-grid">
            <section className="panel preview">
              {url && previewId === item.id ? (
                <video controls src={url} preload="metadata" />
              ) : (
                <Empty>
                  Rendu {item.status}. {item.error_code}
                </Empty>
              )}
              <Badge status={item.status} />
            </section>
            <section className="panel prose">
              <h2>Revue éditoriale</h2>
              <p className="script-text">{item.script?.full_script}</p>
              <h3>Description et crédits à publier</h3>
              <p className="script-text">{item.script?.caption}</p>
              <p>{item.script?.hashtags.join(" ")}</p>
              <Link className="text-link" to={"/events/" + item.event_id}>
                Consulter les sources et modifier le script{" "}
                <ArrowRight size={16} />
              </Link>
              <div className="toolbar">
                <button
                  disabled={item.status !== "ready"}
                  onClick={() => action(`/videos/${id}/approve`)}
                >
                  Approuver
                </button>
                <button
                  className="danger"
                  disabled={["rendering", "queued"].includes(item.status)}
                  onClick={() => action(`/videos/${id}/reject`)}
                >
                  Rejeter
                </button>
                <button
                  className="secondary"
                  disabled={!item.script}
                  onClick={() =>
                    action(`/events/${item.event_id}/generate-video`, {
                      script_id: item.script_id,
                      duration: item.script?.duration_target,
                      language: item.script?.language,
                    })
                  }
                >
                  Régénérer
                </button>
              </div>
              <h3>Publication</h3>
              <label>
                Chaîne
                <select
                  value={channel}
                  onChange={(e) => setChannel(e.target.value)}
                >
                  <option value="">Choisir une chaîne connectée</option>
                  {channels.data
                    ?.filter((c) => c.connected)
                    .map((c) => (
                      <option value={c.id} key={c.id}>
                        {c.name} · {c.platform}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                Visibilité
                <select
                  value={privacy}
                  onChange={(e) => setPrivacy(e.target.value)}
                >
                  <option value="">Choisir explicitement</option>
                  {options.map((option) => (
                    <option key={option}>{option}</option>
                  ))}
                </select>
              </label>
              <button
                disabled={item.status !== "approved" || !channel || !privacy}
                onClick={() =>
                  action(`/videos/${id}/publish`, {
                    channel_id: Number(channel),
                    privacy_level: privacy,
                  })
                }
              >
                Publier le contenu approuvé
              </button>
              <p className="muted small">
                Les appels de publication ne sont jamais relancés
                automatiquement si leur résultat est incertain.
              </p>
            </section>
          </div>
        </>
      )}
    </>
  );
}

function Sources() {
  const sources = useQuery<Page<Source>>("/sources?limit=100"),
    [notice, setNotice] = useState("");
  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await post("/sources", {
        name: form.get("name"),
        url: form.get("url"),
        rss_url: form.get("rss_url"),
        language: form.get("language"),
        independence_group: form.get("group") || null,
      });
      void sources.refresh();
      setNotice("Source ajoutée.");
    } catch (e) {
      setNotice(message(e));
    }
  }
  async function patch(source: Source, body: unknown) {
    try {
      await api("/sources/" + source.id, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      void sources.refresh();
    } catch (e) {
      setNotice(message(e));
    }
  }
  return (
    <>
      <Title
        eyebrow="ORIGINE DE L’INFORMATION"
        title="Sources"
        description="Configurez vos médias et identifiez les reprises d’une même agence."
      />
      {(sources.error || notice) && <Notice>{sources.error || notice}</Notice>}
      <section className="panel table-wrap">
        <table>
          <thead>
            <tr>
              <th>Média</th>
              <th>Indépendance</th>
              <th>Fiabilité</th>
              <th>Collecte</th>
            </tr>
          </thead>
          <tbody>
            {sources.data?.items.map((source) => (
              <tr key={source.id}>
                <td>
                  <b>{source.name}</b>
                  <div className="muted small">
                    {source.language} · {source.source_type}
                  </div>
                </td>
                <td>{source.independence_group ?? source.name}</td>
                <td>
                  <input
                    className="score-input"
                    type="number"
                    min="0"
                    max="100"
                    aria-label={"Fiabilité de " + source.name}
                    placeholder="Non évaluée"
                    defaultValue={source.reliability_score ?? ""}
                    onBlur={(e) =>
                      patch(source, {
                        reliability_score:
                          e.target.value === "" ? null : Number(e.target.value),
                      })
                    }
                  />
                </td>
                <td>
                  <button
                    className="secondary"
                    onClick={() => patch(source, { active: !source.active })}
                  >
                    {source.active ? "Active" : "Désactivée"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="panel prose">
        <h2>Ajouter un flux RSS</h2>
        <form className="form-grid" onSubmit={add}>
          <label>
            Nom
            <input name="name" required />
          </label>
          <label>
            Site web
            <input name="url" type="url" required />
          </label>
          <label>
            URL du flux
            <input name="rss_url" type="url" required />
          </label>
          <label>
            Langue
            <select name="language">
              <option value="fr">Français</option>
              <option value="en">English</option>
            </select>
          </label>
          <label>
            Groupe d’indépendance
            <input name="group" placeholder="Agence d’origine, si reprise" />
          </label>
          <button>Ajouter la source</button>
        </form>
      </section>
    </>
  );
}

function Publications() {
  const publications = useQuery<Publication[]>("/publications", 15000),
    [notice, setNotice] = useState("");
  async function action(id: number, kind: string) {
    try {
      await post(`/publications/${id}/${kind}`);
      void publications.refresh();
      setNotice("Données synchronisées.");
    } catch (e) {
      setNotice(message(e));
    }
  }
  return (
    <>
      <Title
        eyebrow="DIFFUSION"
        title="Publications"
        description="Suivez les résultats confirmés par les plateformes."
      />
      {(publications.error || notice) && (
        <Notice>{publications.error || notice}</Notice>
      )}
      <section className="panel table-wrap">
        <table>
          <thead>
            <tr>
              <th>Vidéo</th>
              <th>Plateforme</th>
              <th>Statut</th>
              <th>Publication</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {publications.data?.map((p) => (
              <tr key={p.id}>
                <td>
                  <Link to={"/videos/" + p.video_id}>#{p.video_id}</Link>
                </td>
                <td>{p.platform}</td>
                <td>
                  <Badge status={p.status} />
                  {p.error_code && (
                    <p className="muted small">{p.error_code}</p>
                  )}
                </td>
                <td>
                  {p.url ? (
                    <a href={p.url} target="_blank" rel="noreferrer">
                      Voir la publication ↗
                    </a>
                  ) : (
                    date(p.published_at)
                  )}
                </td>
                <td>
                  <button
                    className="secondary"
                    onClick={() => action(p.id, "sync")}
                  >
                    Synchroniser
                  </button>
                  <button
                    className="secondary"
                    disabled={p.status !== "published"}
                    onClick={() => action(p.id, "analytics")}
                  >
                    Statistiques
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!publications.data?.length && (
          <Empty>
            Aucune publication. Vos vidéos attendent votre validation.
          </Empty>
        )}
      </section>
    </>
  );
}

function Analytics() {
  const analytics = useQuery<{
    records: Metric[];
    samples: number;
    note: string;
    breakdown: Record<
      string,
      { value: string; samples: number; median_views: number | null }[]
    >;
  }>("/analytics");
  return (
    <>
      <Title
        eyebrow="PERFORMANCES OBSERVÉES"
        title="Analytics"
        description="Comprendre ce qui fonctionne, sans déformer l’information."
      />
      {analytics.error && <Notice>{analytics.error}</Notice>}
      {analytics.data?.samples ? (
        <section className="panel table-wrap">
          <table>
            <thead>
              <tr>
                <th>Hook</th>
                <th>Sujet</th>
                <th>Durée</th>
                <th>Vues</th>
                <th>Likes</th>
                <th>Partages</th>
                <th>Complétion</th>
              </tr>
            </thead>
            <tbody>
              {analytics.data.records.map((m) => (
                <tr key={m.publication_id}>
                  <td>{m.hook}</td>
                  <td>{m.category}</td>
                  <td>{m.duration}s</td>
                  <td>{m.views ?? "Indisponible"}</td>
                  <td>{m.likes ?? "Indisponible"}</td>
                  <td>{m.shares ?? "Indisponible"}</td>
                  <td>
                    {m.completion_rate === null
                      ? "Indisponible"
                      : m.completion_rate + " %"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : (
        <Empty>
          Aucune statistique reçue. Synchronisez une publication publique pour
          importer les métriques disponibles.
        </Empty>
      )}
      <p className="muted small">
        La durée de visionnage et la complétion restent indisponibles si la
        plateforme ne les fournit pas.
      </p>
      {analytics.data?.breakdown && (
        <div className="detail-grid">
          {Object.entries(analytics.data.breakdown).map(([key, groups]) => (
            <section key={key} className="panel prose">
              <h2>
                {
                  (
                    {
                      hook: "Hooks",
                      duration: "Durées",
                      category: "Sujets",
                      hour: "Heures (Paris)",
                    } as Record<string, string>
                  )[key]
                }
              </h2>
              {groups.length ? (
                groups.map((group) => (
                  <p key={group.value}>
                    <b>{group.value}</b> · {group.samples} publications ·{" "}
                    {group.median_views === null
                      ? "Échantillon insuffisant"
                      : `${group.median_views} vues médianes`}
                  </p>
                ))
              ) : (
                <p className="muted">Aucune observation.</p>
              )}
              <p className="muted small">
                Comparaison descriptive à partir de trois publications. Elle ne
                prouve pas un effet causal.
              </p>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

function Settings() {
  const result = useQuery<{
      editorial: Partial<Editorial>;
      providers: Record<string, unknown>;
    }>("/settings"),
    channels = useQuery<Channel[]>("/channels"),
    [values, setValues] = useState<Editorial>({
      semantic_threshold: 0.82,
      confidence_verified: 70,
      confidence_uncertain: 40,
      sensitive_min_sources: 3,
      tts_provider: "openai",
      categories: [],
      countries: [],
      prompts: {},
    }),
    [notice, setNotice] = useState("");
  useEffect(() => {
    if (result.data)
      setValues((v) => ({
        ...v,
        tts_provider: String(
          result.data!.providers.tts_provider || v.tts_provider,
        ),
        ...result.data!.editorial,
      }));
  }, [result.data]);
  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/settings", { method: "PUT", body: JSON.stringify(values) });
      setNotice("Paramètres enregistrés.");
    } catch (e) {
      setNotice(message(e));
    }
  }
  async function addChannel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await post("/channels", {
        name: form.get("name"),
        platform: form.get("platform"),
      });
      void channels.refresh();
    } catch (e) {
      setNotice(message(e));
    }
  }
  async function connect(channel: Channel) {
    try {
      const result = await post<{ url: string }>(
        `/auth/tiktok/${channel.id}/connect`,
      );
      location.href = result.url;
    } catch (e) {
      setNotice(message(e));
    }
  }
  return (
    <>
      <Title
        eyebrow="ADMINISTRATION"
        title="Paramètres"
        description="Seuils éditoriaux, fournisseurs, prompts et chaînes de diffusion."
      />
      {(result.error || notice) && <Notice>{result.error || notice}</Notice>}
      <section className="panel prose">
        <h2>Vérification et génération</h2>
        <form onSubmit={save} className="form-grid">
          {(
            [
              "semantic_threshold",
              "confidence_verified",
              "confidence_uncertain",
              "sensitive_min_sources",
            ] as const
          ).map((key) => (
            <label key={key}>
              {
                {
                  semantic_threshold: "Similarité sémantique",
                  confidence_verified: "Seuil de vérification",
                  confidence_uncertain: "Seuil d’incertitude",
                  sensitive_min_sources: "Sources pour un sujet sensible",
                }[key]
              }
              <input
                type="number"
                step={key === "semantic_threshold" ? ".01" : "1"}
                min={key === "semantic_threshold" ? ".01" : "0"}
                max={key === "semantic_threshold" ? "1" : "100"}
                value={values[key]}
                onChange={(e) =>
                  setValues({ ...values, [key]: Number(e.target.value) })
                }
              />
            </label>
          ))}
          <label>
            Fournisseur de voix
            <select
              value={values.tts_provider}
              onChange={(e) =>
                setValues({ ...values, tts_provider: e.target.value })
              }
            >
              <option value="openai">OpenAI</option>
              <option value="gemini">Google AI Studio (Gemini)</option>
              <option value="elevenlabs">ElevenLabs</option>
            </select>
          </label>
          <label>
            Catégories suivies
            <input
              value={values.categories.join(", ")}
              onChange={(e) =>
                setValues({
                  ...values,
                  categories: e.target.value
                    .split(",")
                    .map((x) => x.trim())
                    .filter(Boolean),
                })
              }
            />
          </label>
          <label>
            Pays suivis (ISO)
            <input
              value={values.countries.join(", ")}
              onChange={(e) =>
                setValues({
                  ...values,
                  countries: e.target.value
                    .split(",")
                    .map((x) => x.trim())
                    .filter(Boolean),
                })
              }
            />
          </label>
          {[
            "classify_news",
            "fact_check_event",
            "summarize_event",
            "generate_tiktok_script",
            "generate_visual_plan",
          ].map((name) => (
            <label key={name}>
              {name}
              <textarea
                placeholder="Vide : prompt par défaut du projet"
                value={values.prompts[name] ?? ""}
                onChange={(e) =>
                  setValues({
                    ...values,
                    prompts: { ...values.prompts, [name]: e.target.value },
                  })
                }
              />
            </label>
          ))}
          <button>Enregistrer</button>
        </form>
      </section>
      <section className="panel prose">
        <h2>Chaînes</h2>
        {channels.data?.map((channel) => (
          <div className="channel-row" key={channel.id}>
            <div>
              <b>{channel.name}</b>
              <p className="muted small">
                {channel.platform} ·{" "}
                {channel.connected ? "Connectée" : "À connecter"}
              </p>
            </div>
            {channel.platform === "tiktok" && (
              <button className="secondary" onClick={() => connect(channel)}>
                Connecter TikTok
              </button>
            )}
            {channel.platform !== "tiktok" && (
              <ChannelConnection
                channel={channel}
                onSaved={() => void channels.refresh()}
              />
            )}
          </div>
        ))}
        <form className="form-grid" onSubmit={addChannel}>
          <label>
            Nom de la chaîne
            <input name="name" required />
          </label>
          <label>
            Plateforme
            <select name="platform">
              {["tiktok", "youtube", "instagram", "x"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </label>
          <button>Créer la chaîne</button>
        </form>
      </section>
      <TeamAdministration />
    </>
  );
}

function Notifications() {
  const result = useQuery<Notification[]>("/notifications", 15000);
  return (
    <>
      <Title
        eyebrow="ACTIVITÉ ÉDITORIALE"
        title="Notifications"
        description="Breaking news, vidéos prêtes et erreurs nécessitant une intervention."
      />
      {result.error && <Notice>{result.error}</Notice>}
      {result.data?.map((item) => (
        <div className="panel notification" key={item.id}>
          <div>
            <p>{item.message}</p>
            <span className="muted small">{date(item.created_at)}</span>
            {item.event_id && (
              <Link to={"/events/" + item.event_id}> · Ouvrir l’événement</Link>
            )}
          </div>
          <button
            className="secondary"
            disabled={item.read}
            onClick={() =>
              post(`/notifications/${item.id}/read`).then(() =>
                result.refresh(),
              )
            }
          >
            {item.read ? "Lue" : "Marquer comme lue"}
          </button>
        </div>
      ))}
      {!result.data?.length && <Empty>Aucune notification.</Empty>}
    </>
  );
}
