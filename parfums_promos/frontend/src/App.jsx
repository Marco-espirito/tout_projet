import { useEffect, useState, useCallback } from "react";

const API = "/api";

function useMerchants() {
  const [merchants, setMerchants] = useState([]);
  useEffect(() => {
    fetch(`${API}/merchants`)
      .then((r) => r.json())
      .then(setMerchants)
      .catch(() => setMerchants([]));
  }, []);
  return merchants;
}

function CopyButton({ code }) {
  const [copied, setCopied] = useState(false);
  if (!code) return <span className="no-code">Deal sans code</span>;
  return (
    <button
      className={`code ${copied ? "copied" : ""}`}
      onClick={() => {
        navigator.clipboard?.writeText(code);
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
      title="Copier le code"
    >
      <span>{code}</span>
      <em>{copied ? "Copié ✓" : "Copier"}</em>
    </button>
  );
}

function PromoCard({ p }) {
  const until = p.valid_until ? new Date(p.valid_until).toLocaleDateString("fr-FR") : null;
  return (
    <article className="card">
      <header>
        <span className="merchant">{p.merchant_label}</span>
        {p.verified ? (
          <span className="badge verified">✓ Officiel</span>
        ) : (
          <span className="badge community">Communauté</span>
        )}
      </header>
      <h3>{p.title}</h3>
      {p.description && <p className="desc">{p.description}</p>}
      <div className="meta">
        {p.discount && <span className="discount">{p.discount}</span>}
        {until && <span className="until">Jusqu'au {until}</span>}
        <span className="source">via {p.source}</span>
      </div>
      <footer>
        <CopyButton code={p.code} />
        {p.source_url && (
          <a href={p.source_url} target="_blank" rel="noreferrer" className="visit">
            Voir l'offre ↗
          </a>
        )}
      </footer>
    </article>
  );
}

export default function App() {
  const merchants = useMerchants();
  const [items, setItems] = useState([]);
  const [merchant, setMerchant] = useState("");
  const [search, setSearch] = useState("");
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (merchant) params.set("merchant", merchant);
    if (search) params.set("search", search);
    if (verifiedOnly) params.set("verified", "true");
    fetch(`${API}/promos?${params.toString()}`)
      .then((r) => r.json())
      .then((d) => setItems(d.items || []))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [merchant, search, verifiedOnly]);

  useEffect(() => {
    load();
  }, [load]);

  const refresh = () => {
    setRefreshing(true);
    fetch(`${API}/refresh`, { method: "POST" })
      .then((r) => r.json())
      .then(() => load())
      .finally(() => setRefreshing(false));
  };

  return (
    <div className="app">
      <header className="hero">
        <h1>💸 Codes promo parfumerie</h1>
        <p>Notino · Nocibé · Primor · Sephora · Marionnaud — agrégés en un seul endroit.</p>
      </header>

      <div className="controls">
        <input
          type="search"
          placeholder="Rechercher (marque, code…)"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select value={merchant} onChange={(e) => setMerchant(e.target.value)}>
          <option value="">Tous les marchands</option>
          {merchants.map((m) => (
            <option key={m.key} value={m.key}>
              {m.label}
            </option>
          ))}
        </select>
        <label className="check">
          <input
            type="checkbox"
            checked={verifiedOnly}
            onChange={(e) => setVerifiedOnly(e.target.checked)}
          />
          Officiels uniquement
        </label>
        <button className="refresh" onClick={refresh} disabled={refreshing}>
          {refreshing ? "Collecte…" : "↻ Rafraîchir"}
        </button>
      </div>

      {loading ? (
        <p className="status">Chargement…</p>
      ) : items.length === 0 ? (
        <p className="status">Aucun code promo pour ces filtres.</p>
      ) : (
        <div className="grid">
          {items.map((p) => (
            <PromoCard key={p.id} p={p} />
          ))}
        </div>
      )}

      <footer className="foot">
        {items.length} offre(s) · données à vérifier avant achat.
      </footer>
    </div>
  );
}
