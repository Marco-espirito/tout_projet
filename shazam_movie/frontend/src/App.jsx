import { useEffect, useRef, useState } from 'react'
import './App.css'

const API = '/api'

const MODES = {
  dialogue: {
    endpoint: `${API}/recognize/dialogue`,
    label: 'Par dialogue',
    hint: "N'importe quel film connu — on transcrit l'audio et on cherche la réplique.",
    loading: "Transcription de l'audio puis recherche du film…",
  },
  visual: {
    endpoint: `${API}/recognize`,
    label: 'Par empreinte',
    hint: 'Collection locale de référence — comparaison image par image.',
    loading: 'Analyse des images…',
  },
}

function formatTime(seconds) {
  const s = Math.max(0, Math.round(seconds))
  const m = Math.floor(s / 60)
  return `${m}:${String(s % 60).padStart(2, '0')}`
}

function ConfidenceRing({ value }) {
  const pct = Math.round(value * 100)
  const color = pct >= 60 ? 'var(--good)' : pct >= 30 ? 'var(--warn)' : 'var(--bad)'
  return (
    <div
      className="ring"
      style={{ background: `conic-gradient(${color} ${pct * 3.6}deg, rgba(255,255,255,0.08) 0deg)` }}
    >
      <div className="ring-hole">
        <span className="ring-pct">{pct}%</span>
        <span className="ring-label">confiance</span>
      </div>
    </div>
  )
}

function DialogueResult({ result }) {
  if (!result.matched) {
    return (
      <div className="card nomatch">
        <span className="badge no">Aucun film trouvé</span>
        <p>{result.reason}</p>
        {result.transcript && (
          <blockquote className="quote">« {result.transcript} »</blockquote>
        )}
      </div>
    )
  }
  const byAI = result.method === 'llm'
  return (
    <div className="card match">
      <div className="dialogue-head">
        <span className="badge ok">Film identifié</span>
        <span className="method">
          {byAI ? '✨ par IA' : '💬 par réplique'}
          {typeof result.confidence === 'number' &&
            ` · ${Math.round(result.confidence * 100)}%`}
        </span>
      </div>
      <div className="movie">
        {result.poster_url && (
          <img className="poster" src={result.poster_url} alt={`Affiche de ${result.title}`} />
        )}
        <div className="movie-body">
          <h2>
            {result.title}
            {result.year && <span className="year"> ({result.year})</span>}
          </h2>
          {result.overview && <p className="overview">{result.overview}</p>}
          {!result.tmdb_used && (
            <p className="note">
              Astuce : ajoute une clé TMDB pour l'affiche et le synopsis.
            </p>
          )}
        </div>
      </div>
      {result.transcript && (
        <blockquote className="quote">« {result.transcript} »</blockquote>
      )}
      {result.candidates?.length > 1 && (
        <div className="others">
          <span>Autres pistes :</span>
          {result.candidates.slice(1).map((c, i) => (
            <span key={i} className="chip">
              {c.title}
              {c.year ? ` (${c.year})` : ''}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

function VisualResult({ result }) {
  if (!result.matched && !result.title) {
    return (
      <div className="card nomatch">
        <span className="badge no">Aucune correspondance</span>
        <p>{result.reason || "Ce film n'est pas dans la collection de référence."}</p>
      </div>
    )
  }
  return (
    <div className="card match">
      <div className="match-head">
        <span className="badge ok">Film identifié</span>
        <ConfidenceRing value={result.confidence} />
      </div>
      <h2>{result.title}</h2>
      <dl className="facts">
        <div>
          <dt>Position dans le film</dt>
          <dd>{formatTime(result.timestamp_seconds)}</dd>
        </div>
        <div>
          <dt>Images cohérentes</dt>
          <dd>{result.coherent_frames}</dd>
        </div>
      </dl>
    </div>
  )
}

function App() {
  const [mode, setMode] = useState('dialogue')
  const [file, setFile] = useState(null)
  const [url, setUrl] = useState('')
  const [status, setStatus] = useState('idle') // idle | loading | done | error
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [backend, setBackend] = useState('checking') // checking | online | offline
  const inputRef = useRef(null)

  useEffect(() => {
    let cancelled = false
    fetch(`${API}/health`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(() => !cancelled && setBackend('online'))
      .catch(() => !cancelled && setBackend('offline'))
    return () => {
      cancelled = true
    }
  }, [])

  function pick(selected) {
    if (!selected) return
    setFile(selected)
    setResult(null)
    setError('')
    setStatus('idle')
  }

  function onDrop(event) {
    event.preventDefault()
    setDragging(false)
    pick(event.dataTransfer.files?.[0])
  }

  async function recognize() {
    const hasUrl = url.trim().length > 0
    if (!file && !hasUrl) return
    setStatus('loading')
    setError('')
    setResult(null)
    try {
      let response
      if (hasUrl) {
        response = await fetch(`${API}/recognize/url`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: url.trim() }),
        })
      } else {
        const form = new FormData()
        form.append('file', file)
        response = await fetch(MODES[mode].endpoint, { method: 'POST', body: form })
      }
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || `Erreur ${response.status}`)
      setResult(data)
      setStatus('done')
    } catch (err) {
      setError(
        err.message === 'Failed to fetch'
          ? "Impossible de joindre l'API. Le backend est-il démarré ?"
          : err.message,
      )
      setStatus('error')
    }
  }

  function reset() {
    setFile(null)
    setUrl('')
    setResult(null)
    setError('')
    setStatus('idle')
    if (inputRef.current) inputRef.current.value = ''
  }

  return (
    <main className="page">
      <header className="topbar">
        <div className="logo">
          <span className="logo-mark" aria-hidden="true" />
          <span>Shazam<strong>Movie</strong></span>
        </div>
        <span className={`pill ${backend}`}>
          {backend === 'online' && 'API connectée'}
          {backend === 'offline' && 'API hors ligne'}
          {backend === 'checking' && 'Connexion…'}
        </span>
      </header>

      <section className="hero">
        <h1>Quel est ce film&nbsp;?</h1>
        <p className="lead">{MODES[mode].hint}</p>
      </section>

      <div className="switch" role="tablist">
        {Object.entries(MODES).map(([key, m]) => (
          <button
            key={key}
            role="tab"
            aria-selected={mode === key}
            className={mode === key ? 'active' : ''}
            onClick={() => {
              setMode(key)
              setResult(null)
              setError('')
              setStatus('idle')
            }}
          >
            {m.label}
          </button>
        ))}
      </div>

      <label
        className={`dropzone ${dragging ? 'drag' : ''} ${file ? 'filled' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <input
          ref={inputRef}
          type="file"
          accept="video/*,audio/*"
          hidden
          onChange={(e) => pick(e.target.files?.[0])}
        />
        <svg className="drop-icon" viewBox="0 0 24 24" aria-hidden="true">
          <path
            d="M12 16V4m0 0l-4 4m4-4l4 4M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <div className="file-info">
          <strong>{file ? file.name : 'Glisse un extrait vidéo ici'}</strong>
          <span>
            {file
              ? `${(file.size / 1_048_576).toFixed(1)} Mo — clique sur « Reconnaître »`
              : 'ou clique pour choisir un fichier (.mp4, .mkv, .mov…)'}
          </span>
        </div>
      </label>

      {mode === 'dialogue' && (
        <div className="url-input">
          <span className="or">— ou colle un lien —</span>
          <input
            type="url"
            placeholder="https://www.tiktok.com/… (TikTok, YouTube, Insta…)"
            value={url}
            onChange={(e) => {
              setUrl(e.target.value)
              setResult(null)
              setError('')
            }}
          />
        </div>
      )}

      <div className="actions">
        <button
          className="primary"
          onClick={recognize}
          disabled={(!file && !url.trim()) || status === 'loading'}
        >
          {status === 'loading' ? 'Analyse en cours…' : 'Reconnaître le film'}
        </button>
        {(file || url.trim()) && status !== 'loading' && (
          <button className="ghost" onClick={reset}>
            Réinitialiser
          </button>
        )}
      </div>

      {status === 'loading' && (
        <div className="loading">
          <div className="scanner" aria-label="Analyse">
            <span />
            <span />
            <span />
          </div>
          <p>{url.trim() ? 'Téléchargement du lien puis transcription…' : MODES[mode].loading}</p>
        </div>
      )}

      {status === 'error' && <div className="card error">{error}</div>}

      {status === 'done' && result && (
        mode === 'dialogue' ? (
          <DialogueResult result={result} />
        ) : (
          <VisualResult result={result} />
        )
      )}

      <footer className="foot">Transcription locale · FastAPI + React · MVP</footer>
    </main>
  )
}

export default App
