import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowUpRight, ArrowRight, Check, ChevronDown, ChevronRight, CircleCheck, ExternalLink, Heart, ImagePlus, Info, LoaderCircle, Search, ShieldCheck, SlidersHorizontal, X } from 'lucide-react';
import './style.css';
import './photo.css';
import './crop.css';
import CropDialog from './CropDialog.jsx';
import { STORES as FALLBACK_STORES } from '../shared/stores.js';

const inspirations = [
  { label: 'Le quotidien, en mieux', tag: 'CASUAL', image: 'https://images.unsplash.com/photo-1483985988355-763728e1935b?auto=format&fit=crop&w=800&q=85' },
  { label: 'L’art de faire simple', tag: 'MINIMALISTE', image: 'https://images.unsplash.com/photo-1485230895905-ec40ba36b9bc?auto=format&fit=crop&w=800&q=85' },
  { label: 'Un peu d’air frais', tag: 'WEEK-END', image: 'https://images.unsplash.com/photo-1475180098004-ca77a66827be?auto=format&fit=crop&w=800&q=85' },
];
const money = value => new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR' }).format(value);
const states = { queued: 'En attente', searching: 'Recherche en cours', done: 'Consulté', empty: 'Aucun résultat', blocked: 'Accès bloqué', robots: 'Collecte suspendue', unavailable: 'Indisponible', dynamic: 'Catalogue dynamique', skipped:'Non consulté' };

async function api(path, options) {
  const response = await fetch(path, options);
  if (!(response.headers.get('content-type') || '').includes('application/json')) throw new Error('Le serveur ne répond pas. Vérifiez qu’il est démarré avec npm run dev.');
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || 'Une erreur est survenue.');
  return body;
}

async function preparePhoto(file) {
  const bitmap=await createImageBitmap(file);
  try {
    const ratio=Math.min(1,896/Math.max(bitmap.width,bitmap.height));
    const canvas=document.createElement('canvas');
    canvas.width=Math.max(1,Math.round(bitmap.width*ratio));
    canvas.height=Math.max(1,Math.round(bitmap.height*ratio));
    const context=canvas.getContext('2d');
    context.fillStyle='#ffffff';context.fillRect(0,0,canvas.width,canvas.height);
    context.drawImage(bitmap,0,0,canvas.width,canvas.height);
    return canvas.toDataURL('image/jpeg',0.9);
  } finally { bitmap.close(); }
}

function App() {
  const [stores, setStores] = useState(FALLBACK_STORES);
  const [selected, setSelected] = useState(FALLBACK_STORES.map(s => s.id));
  const [photo, setPhoto] = useState(null);
  const [originalPhoto, setOriginalPhoto] = useState(null);
  const [cropRect,setCropRect]=useState({x:0,y:0,w:1,h:1});
  const [cropStart,setCropStart]=useState(null);
  const [photoLoading, setPhotoLoading] = useState(false);
  const [budget, setBudget] = useState('');
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState(null);
  const [saved, setSaved] = useState(() => { try { const data = JSON.parse(localStorage.getItem('ensemble-favorites') || '[]'); return Array.isArray(data) ? data : []; } catch { return []; } });
  const [activePiece, setActivePiece] = useState(0);
  const [sort, setSort] = useState('price');
  const [vision, setVision] = useState(null);
  const [apiReady, setApiReady] = useState(true);
  const fileInput = useRef(null);
  const resultsRef = useRef(null);
  const searchRef = useRef(null);
  const dialogRef = useRef(null);
  const cropImageRef=useRef(null);
  const requestGeneration = useRef(0);

  useEffect(() => { api('/api/stores').then(setStores).catch(() => setApiReady(false)); }, []);
  useEffect(() => {
    let mounted = true;
    const check = () => api('/api/vision').then(data => { if (mounted) setVision(data); }).catch(() => {});
    check(); const interval = setInterval(check, 5000);
    return () => { mounted = false; clearInterval(interval); };
  }, []);
  useEffect(() => { try { localStorage.setItem('ensemble-favorites', JSON.stringify(saved)); } catch { /* private browser / quota */ } }, [saved]);
  useEffect(() => {
    if (!dialog) return;
    const previous = document.activeElement;
    const el = dialogRef.current;
    el?.showModal();
    return () => { el?.close(); previous?.focus?.(); };
  }, [dialog]);
  useEffect(() => () => { requestGeneration.current++; }, []);

  function toggleFavorite(offer) {
    setSaved(prev => prev.some(p => p.url === offer.url) ? prev.filter(p => p.url !== offer.url) : [...prev, offer]);
  }

  async function upload(file) {
    if (!file) return;
    setError('');
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 8 * 1024 * 1024) return setError('Choisissez une image JPEG, PNG ou WebP de moins de 8 Mo.');
    setPhotoLoading(true);
    try {
      const image = await preparePhoto(file);
      const original=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file);});
      setOriginalPhoto(original);
      setPhoto(image);
      setJob(null);
    } catch (e) { setError(e.message || 'Impossible de lire la photo.'); }
    finally { setPhotoLoading(false); if (fileInput.current) fileInput.current.value = ''; }
  }

  function cropPoint(event) {
    const box=cropImageRef.current.getBoundingClientRect();
    return {x:Math.max(0,Math.min(1,(event.clientX-box.left)/box.width)),y:Math.max(0,Math.min(1,(event.clientY-box.top)/box.height))};
  }
  function updateCrop(point,start=cropStart){
    if(!start)return;
    setCropRect({x:Math.min(start.x,point.x),y:Math.min(start.y,point.y),w:Math.abs(start.x-point.x),h:Math.abs(start.y-point.y)});
  }
  function selectCrop(event){
    if(!event.detail)return;
    const point=cropPoint(event);
    if(cropStart){updateCrop(point);setCropStart(null);}
    else{setCropStart(point);setCropRect({x:point.x,y:point.y,w:0,h:0});}
  }
  function applyCrop(){
    const image=cropImageRef.current;
    if(!image||cropRect.w<.02||cropRect.h<.02)return;
    const sw=image.naturalWidth*cropRect.w,sh=image.naturalHeight*cropRect.h;
    const ratio=Math.min(1,896/Math.max(sw,sh));
    const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(sw*ratio));canvas.height=Math.max(1,Math.round(sh*ratio));
    const context=canvas.getContext('2d');context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);
    context.drawImage(image,image.naturalWidth*cropRect.x,image.naturalHeight*cropRect.y,sw,sh,0,0,canvas.width,canvas.height);
    setPhoto(canvas.toDataURL('image/jpeg',.92));setJob(null);setError('');setDialog(null);
  }

  async function search(event) {
    event?.preventDefault(); setError('');
    if (!photo) return setError('Ajoutez une photo de la tenue pour trouver ses articles.');
    if (!selected.length) return setError('Sélectionnez au moins une boutique.');
    const generation = ++requestGeneration.current;
    setBusy(true); setActivePiece(0);
    setJob({ status: 'analyzing', sources: stores.filter(s => selected.includes(s.id)).map(s => ({ ...s, status: 'queued', count: 0, urls: [] })) });
    setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80);
    try {
      let data = await api('/api/photo-search', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image: photo, stores: selected }) });
      while (generation === requestGeneration.current) {
        data = await api(`/api/search/${data.id}`);
        setJob(data);
        if (data.status === 'done') break;
        if (data.status === 'error') throw new Error(data.error);
        await new Promise(resolve => setTimeout(resolve, 1000));
      }
    } catch (e) { setError(e.message); setJob(prev => prev ? { ...prev, status: 'error' } : null); }
    finally { if (generation === requestGeneration.current) setBusy(false); }
  }

  function useInspiration() {
    setError('');
    searchRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    fileInput.current?.click();
  }

  function ProductCard({ offer, best = false }) {
    const favorite = saved.some(p => p.url === offer.url);
    return <article className="product-card">
      <div className="product-picture">
        {offer.image ? <img src={offer.image} alt={offer.name} loading="lazy" onError={e => { e.currentTarget.style.display = 'none'; }} /> : <span className="image-placeholder">e.</span>}
        {best && <span className="best-tag"><Check size={13} /> Prix le plus bas trouvé</span>}
        <button className={`favorite-button ${favorite ? 'selected' : ''}`} onClick={() => toggleFavorite(offer)} aria-label={favorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}><Heart size={18} fill={favorite ? 'currentColor' : 'none'} /></button>
      </div>
      <div className="product-details"><span className="eyebrow">{offer.store}</span><h3>{offer.name}</h3>
        <div className="product-bottom"><strong>{money(offer.price)}</strong><a href={offer.url} target="_blank" rel="noreferrer">Voir l’article <ArrowUpRight size={17} /></a></div>
        <p className="stock-note">{offer.availability === 'in_stock' ? 'En stock lors du relevé · taille à vérifier' : offer.availability === 'preorder' ? 'Précommande · délai à vérifier' : 'Disponibilité et tailles à vérifier'}</p>
      </div>
    </article>;
  }

  const result = job?.result;
  const activeOffers = result?.items[activePiece]?.offers || [];
  const visibleOffers = [...activeOffers].filter(o => !budget || o.price <= Number(budget)).sort((a, b) => sort === 'store' ? a.store.localeCompare(b.store) : a.price - b.price);

  return <>
    <header className="header"><a className="brand" href="#" aria-label="Ensemble, accueil">ensemble<span>.</span></a>
      <nav aria-label="Navigation principale"><a className="active" href="#recherche">Trouver ma tenue</a><a href="#inspiration">L’inspiration</a><button onClick={() => setDialog('how')}>Comment ça marche</button></nav>
      <button className="saved-button" onClick={() => setDialog('saved')}><Heart size={17} /><span>Mes trouvailles</span><b>{saved.length.toString().padStart(2, '0')}</b></button>
    </header>
    <main>
      <section className="hero" id="recherche">
        <div className="hero-left"><div className="kicker"><span></span> LE STYLE VOUS APPARTIENT. LE BON PRIX AUSSI.</div>
          <h1>Le bon look.<br /><em>Le juste prix.</em><span className="hero-star">✳</span></h1>
          <p className="hero-description">Une photo suffit. Retrouvez les articles de votre tenue<br className="desktop-break" /> ou leurs alternatives chez SHEIN, H&M, Zara et d’autres boutiques.</p>
          <form className="search-box" onSubmit={search} ref={searchRef}>
            <div className="photo-form-heading"><ImagePlus size={18} /><strong>Votre tenue en photo</strong><span>1 photo → plusieurs pièces</span></div>
            <div className="photo-area" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); if (!photoLoading && !busy) upload(e.dataTransfer.files[0]); }}>
              {photo && <img src={photo} alt="Votre tenue à analyser" />}
              <button type="button" disabled={photoLoading || busy} onClick={() => fileInput.current?.click()}>{photoLoading ? <LoaderCircle className="spin" size={22} /> : <ImagePlus size={28} />}<span>{photoLoading ? 'Chargement de la photo…' : photo ? 'Changer de photo' : 'Déposez la photo de votre look'}<small>ou cliquez pour choisir · JPG, PNG, WebP · 8 Mo max</small></span></button>
              <input hidden ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp" onChange={e => upload(e.target.files[0])} />
              {photo && <button type="button" className="crop-open" disabled={busy} onClick={()=>{setCropRect({x:0,y:0,w:1,h:1});setCropStart(null);setDialog('crop');}}>Recadrer sur la tenue <ArrowUpRight size={14}/></button>}
              <p>Nous détectons les vêtements et leurs couleurs automatiquement.</p>
            </div>
            <div className={`vision-state ${vision?.ready ? 'ready' : ''}`}><span></span>{vision?.ready ? 'Reconnaissance photo prête · analyse sur cet ordinateur' : vision?.message || 'Vérification du moteur photo…'}{!vision?.ready && <button type="button" onClick={() => setDialog('vision')}>Détails</button>}</div>
            <div className="search-options"><label><span>Budget par pièce</span><div><input type="number" min="1" max="10000" step="1" value={budget} onChange={e => setBudget(e.target.value)} placeholder="Sans limite" aria-label="Budget maximum par vêtement en euros" />€</div></label><span className="option-separator"></span><button type="button" onClick={() => setDialog('stores')}><SlidersHorizontal size={16} /><span>{selected.length} boutiques sélectionnées</span><ChevronDown size={14} /></button></div>
            <button className="primary search-submit" type="submit" disabled={busy || photoLoading || !photo || !vision?.ready}>{busy ? <><LoaderCircle size={18} className="spin" /> {job?.status === 'analyzing' ? 'Reconnaissance des vêtements…' : 'Recherche des meilleures offres…'}</> : <>Trouver les articles de la photo <ArrowRight size={18} /></>}</button>
            {!apiReady && <p className="error" role="alert">Serveur inaccessible. Lancez « npm run dev » dans le dossier du projet.</p>}
            {error && <p className="error" role="alert">{error}</p>}
          </form>
          <div className="search-assurance"><ShieldCheck size={15} /><span>Des sources transparentes. Des prix vraiment relevés.</span></div>
        </div>
        <div className="hero-art"><img className="hero-photo" src="https://images.unsplash.com/photo-1483985988355-763728e1935b?auto=format&fit=crop&w=1100&q=90" alt="Inspiration mode : une tenue pour flâner en ville" fetchPriority="high" />
          <div className="art-top"><span>LE CARNET DE STYLE</span><span>N° 001 — À VOTRE IMAGE</span></div>
          <div className="photo-sticker"><div className="sticker-symbol"><Search size={20} /></div><div>Un coup de cœur ?<small>On cherche les pièces.</small></div><ArrowUpRight size={18} /></div>
          <div className="art-bottom"><p>Votre inspiration.<br /><em>Notre point de départ.</em></p><span>Explorez. Comparez. Composez.</span></div>
          <span className="image-credit">Photo d’inspiration · les articles peuvent différer</span>
        </div>
      </section>

      <section className="sources-strip" aria-label="Boutiques disponibles"><div className="sources-caption"><span className="eyebrow">VOTRE RECHERCHE, EN TOUTE CLARTÉ</span><p>Les boutiques à explorer</p></div><div className="store-wordmarks">{stores.map(s => <a key={s.id} href={s.origin} target="_blank" rel="noreferrer" className={`wordmark wordmark-${s.id}`}>{s.name}</a>)}</div><button className="round-button" onClick={() => setDialog('stores')} aria-label="Choisir les boutiques"><ArrowUpRight size={20} /></button></section>

      {job && <section className="results-section" ref={resultsRef} id="resultats">
        <div className="section-heading"><div><span className="eyebrow">01 / LES SOURCES D’ABORD</span><h2>Dans les coulisses de la recherche<span>.</span></h2></div><span className="live-label"><span className={busy ? 'pulse' : ''}></span>{busy ? 'Recherche en direct' : 'Recherche terminée'}</span></div>
        <p className="section-description">{job.status === 'analyzing' ? 'Ces boutiques seront consultées après reconnaissance de la tenue.' : 'Le journal indique les boutiques consultées, leurs résultats et les éventuels refus d’accès.'}</p>
        {job.status === 'error' && <p className="error" role="alert">{error || 'La recherche a été interrompue. Relancez-la depuis le formulaire.'}</p>}
        <div className="source-grid" aria-live="polite">{job.sources.map(source => {
          const store = stores.find(s => s.id === source.id);
          return <article className="source-card" key={source.id}><div className="source-heading"><span className="store-avatar" style={{ background: store?.color }}>{store?.initials}</span><div><strong>{source.name}</strong><small>{store && new URL(store.origin).hostname}</small></div>{source.status === 'searching' ? <LoaderCircle size={17} className="spin" /> : source.status === 'done' ? <CircleCheck size={18} className="green" /> : <Info size={17} />}</div><span className={`source-status status-${source.status}`}>{states[source.status]}</span><p>{source.message || 'En attente de consultation…'}</p>{source.urls?.length > 0 && <details><summary>{source.urls.length} page(s) tentée(s) <ChevronDown size={13} /></summary>{source.urls.map((url, i) => <a href={url} target="_blank" rel="noreferrer" key={`${url}-${i}`}>{new URL(url).pathname.split('/').pop() || 'Page de recherche'} <ExternalLink size={12} /></a>)}</details>}</article>;
        })}</div>
        {busy && <div className="searching-note"><LoaderCircle className="spin" size={19} /><div><strong>{job.status === 'analyzing' ? 'On reconnaît les pièces de votre photo.' : 'On regarde les étiquettes pour vous.'}</strong><p>{job.status === 'analyzing' ? 'Le moteur local identifie les vêtements et leurs couleurs. La première analyse peut prendre quelques minutes.' : 'Lecture des catalogues puis vérification des prix. Les offres apparaissent après le journal des boutiques.'}</p></div></div>}
        {job.pieces?.length > 0 && <div className="detected-pieces"><span className="eyebrow">DÉTECTÉ SUR VOTRE PHOTO</span><div>{job.pieces.map((piece,i)=><span key={i}><Check size={13}/>{piece}</span>)}</div></div>}
        {result && job.sources.some(s=>s.searchLinks?.length && s.status!=='done') && <details className="manual-searches"><summary>Continuer directement dans les boutiques inaccessibles</summary><p>Ces liens ouvrent une recherche avec les pièces détectées. Ils ne constituent pas des offres ni des prix récupérés.</p>{job.sources.filter(s=>s.searchLinks?.length && s.status!=='done').map(s=><div key={s.id}><strong>{s.name}</strong>{s.searchLinks.map(link=><a href={link.url} target="_blank" rel="noreferrer" key={link.url}>{link.query}<ArrowUpRight size={13}/></a>)}</div>)}</details>}
        {result && <>
          <div className="section-heading result-heading"><div><span className="eyebrow">02 / VOS PIÈCES, VOS OPTIONS</span><h2>À vous de composer<span>.</span></h2></div><span className="update-date">Relevé le {new Date(result.checkedAt).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}</span></div>
          <div className="result-layout"><aside className="outfit-summary"><span className="eyebrow">VOTRE TENUE</span><h3>Pièce par pièce.</h3>{result.items.map((item, i) => <button key={i} className={`piece-button ${activePiece === i ? 'selected' : ''}`} onClick={() => setActivePiece(i)}><span className="piece-number">0{i + 1}</span><span>{item.query}<small>{item.offers.length} offre(s) trouvée(s)</small></span><ChevronRight size={16} /></button>)}<div className="subtotal"><span>{result.complete ? 'Total minimum trouvé' : 'Sous-total des pièces trouvées'}</span><strong>{money(result.subtotal)}</strong><small>{result.items.filter(i => i.best).length}/{result.items.length} pièces · hors livraison<br />Avant filtre de budget</small></div></aside>
            <div className="offers-area"><div className="offers-toolbar"><span><b>{visibleOffers.length}</b> offre(s) {budget && `à ${money(Number(budget))} maximum`}</span><label>Trier par <select value={sort} onChange={e => setSort(e.target.value)}><option value="price">Prix croissant</option><option value="store">Boutique</option></select></label></div>
              {visibleOffers.length ? <div className="products-grid">{visibleOffers.map(offer => <ProductCard key={offer.url} offer={offer} best={offer.url === result.items[activePiece].best?.url} />)}</div> : <div className="empty-results"><Search size={30} strokeWidth={1.2} /><h3>{activeOffers.length ? 'Aucune offre dans ce budget.' : 'Cette pièce se fait désirer.'}</h3><p>{activeOffers.length ? 'Augmentez votre budget par pièce pour voir les offres collectées.' : 'Aucun prix correspondant n’a pu être relevé pour cette pièce. Essayez d’autres boutiques ou une photo plus nette.'}</p><button className="text-button" onClick={() => { searchRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }}>Revenir à ma photo <ArrowRight size={16} /></button></div>}
            </div></div><p className="result-disclaimer"><Info size={16} />{result.note}</p>
        </>}
      </section>}

      <section className="inspiration-section" id="inspiration"><div className="section-heading"><div><span className="eyebrow">UNE PHOTO, UN POINT DE DÉPART</span><h2>Votre style commence par une image<span>.</span></h2></div><span className="collection-label">LE VESTIAIRE DU QUOTIDIEN <span>↘</span></span></div><div className="inspiration-grid">{inspirations.map((item, index) => <button className="inspiration-card" key={item.label} onClick={useInspiration}><div className="inspiration-image"><img src={item.image} alt={`Inspiration ${item.tag.toLowerCase()}`} loading="lazy" /><span className="inspiration-tag">{item.tag}</span><span className="inspiration-arrow"><ArrowUpRight size={23} /></span></div><div className="inspiration-title"><h3>{item.label}</h3><span>0{index + 1}</span></div><p>Importer ma propre photo <ArrowRight size={13} /></p></button>)}</div><p className="inspiration-note">Les photos illustrent des styles. Importez votre image pour rechercher les articles identiques ou similaires disponibles.</p></section>
      <section className="promise"><div className="promise-mark">e.</div><div><span className="eyebrow">MOINS DE RECHERCHES. PLUS DE STYLE.</span><h2>Les belles trouvailles<br />commencent <em>ensemble.</em></h2></div><button className="round-button" onClick={() => setDialog('how')} aria-label="Découvrir le fonctionnement"><ArrowUpRight size={25} /></button></section>
    </main>
    <footer><a href="#" className="brand">ensemble<span>.</span></a><p>Votre style, au meilleur prix trouvé.</p><span>Fait pour les looks. Et les budgets.</span><button onClick={() => setDialog('about')}>À propos & confidentialité <ArrowUpRight size={13} /></button></footer>

    {dialog && <dialog ref={dialogRef} className={`dialog ${dialog === 'saved' ? 'saved-dialog' : dialog === 'crop' ? 'crop-dialog' : ''}`} onCancel={() => setDialog(null)} onClick={e => { if (e.target === e.currentTarget) setDialog(null); }} aria-labelledby="dialog-title"><div className="dialog-content"><button className="dialog-close round-button" aria-label="Fermer" onClick={() => setDialog(null)}><X size={20} /></button>
      {dialog==='crop' && <CropDialog originalPhoto={originalPhoto} imageRef={cropImageRef} rect={cropRect} start={cropStart} setRect={setCropRect} setStart={setCropStart} selectCrop={selectCrop} updateCrop={updateCrop} cropPoint={cropPoint} applyCrop={applyCrop}/>}
      {dialog === 'stores' && <><span className="eyebrow">VOTRE TERRAIN DE RECHERCHE</span><h2 id="dialog-title">Les boutiques.</h2><p>Choisissez les sites à interroger. Leur disponibilité est vérifiée pendant chaque recherche.</p><div className="store-choices">{stores.map(s => <label key={s.id}><span className="store-avatar" style={{ background: s.color }}>{s.initials}</span><span><strong>{s.name}</strong><small>{new URL(s.origin).hostname}</small></span><input type="checkbox" checked={selected.includes(s.id)} disabled={busy} onChange={() => setSelected(prev => prev.includes(s.id) ? prev.filter(id => id !== s.id) : [...prev, s.id])} /></label>)}</div><div className="dialog-info"><Info size={18} />Le scraping dépend des accès autorisés, des protections des boutiques et des fiches publiées. Une boutique peut ne retourner aucune offre.</div><button className="primary" onClick={() => setDialog(null)}>Valider mes boutiques <Check size={17} /></button></>}
      {dialog === 'how' && <><span className="eyebrow">COMMENT ÇA MARCHE</span><h2 id="dialog-title">De la photo au panier.</h2><ol className="how-steps"><li><b>01</b><div><h3>Importez une photo.</h3><p>Une photo de tenue ou une capture d’écran suffit. Le moteur local identifie automatiquement les pièces et leurs couleurs.</p></div></li><li><b>02</b><div><h3>Regardez où l’on cherche.</h3><p>Les boutiques sélectionnées sont consultées côté serveur. Le journal indique les pages tentées et les éventuels blocages.</p></div></li><li><b>03</b><div><h3>Comparez les pièces similaires.</h3><p>Les offres récupérées sont triées par prix. L’identification exacte d’une marque ou d’un modèle n’est pas garantie ; le minimum concerne les offres trouvées, hors livraison.</p></div></li></ol><button className="primary" onClick={() => { setDialog(null); searchRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }}>Importer ma photo <ArrowRight size={17} /></button></>}
      {dialog === 'vision' && <><span className="eyebrow">RECONNAISSANCE SUR VOTRE ORDINATEUR</span><h2 id="dialog-title">Le moteur photo.</h2><p>{vision?.message || 'Vérification en cours…'}</p><p>L’installation locale télécharge Ollama et un modèle de vision. Une fois prête, la reconnaissance fonctionne sans clé API. Si le téléchargement a été interrompu, lancez <code>powershell -File scripts/setup-vision.ps1</code> dans le dossier du projet pour le reprendre.</p><p>Votre photo reste sur cet ordinateur et n’est pas enregistrée par l’application.</p><button className="primary" onClick={()=>setDialog(null)}>Compris <Check size={17}/></button></>}
      {dialog === 'about' && <><span className="eyebrow">UNE RECHERCHE TRANSPARENTE</span><h2 id="dialog-title">À propos d’Ensemble.</h2><p>Ensemble est un comparateur local de vêtements similaires. Il n’identifie pas avec certitude une référence à partir d’une photo et ne couvre pas toutes les boutiques du Web.</p><p>Les photos sont transmises au serveur local puis à Ollama sur le même ordinateur. Elles ne sont pas enregistrées par l’application. Les favoris restent dans le stockage de votre navigateur ; les recherches restent au plus une heure dans la mémoire du serveur.</p><p>Les pièces détectées automatiquement servent à filtrer les catalogues. Les liens et images des boutiques sont chargés depuis leurs sites ; les visuels d’inspiration sont hébergés par Unsplash. Ces services reçoivent les requêtes nécessaires à leur affichage.</p><p>Prix en euros, hors frais de port. Vérifiez la taille, la couleur et le prix final chez le marchand avant d’acheter.</p></>}
      {dialog === 'saved' && <><span className="eyebrow">LES PIÈCES QUI RESTENT EN TÊTE</span><h2 id="dialog-title">Mes trouvailles<span>.</span></h2>{saved.length ? <><p>{saved.length} article(s) enregistré(s) sur ce navigateur. Les prix correspondent au dernier relevé.</p><div className="products-grid">{saved.map(offer => <ProductCard key={offer.url} offer={offer} />)}</div></> : <div className="empty-results"><Heart size={33} strokeWidth={1.2} /><h3>Le début d’une belle collection.</h3><p>Appuyez sur le cœur d’un article trouvé pour le garder ici.</p><button className="text-button" onClick={() => setDialog(null)}>Trouver ma première pièce <ArrowRight size={16} /></button></div>}</>}
    </div></dialog>}
  </>;
}

createRoot(document.getElementById('root')).render(<App />);
