import { load } from 'cheerio';
import robotsParser from 'robots-parser';
import { setTimeout as pause } from 'node:timers/promises';
import { STORES, storeSearchUrl } from '../shared/stores.js';

export { STORES };
const AGENT = 'EnsembleBot/1.0';
const cache = new Map();
const policies = new Map();
const locks = new Map();

export class ScrapeError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export const normalize = value => String(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  .replace(/t[ -]?shirts?/g, 'tshirt').replace(/superblanc/g, 'blanc').replace(/blanches?/g, 'blanc').replace(/noires?/g, 'noir')
  .replace(/bleues?/g, 'bleu').replace(/vertes?/g, 'vert').replace(/baskets?|sneakers?/g, 'basket')
  .replace(/grises?/g,'gris').replace(/violettes?/g,'violet').replace(/ecrues?/g,'ecru').replace(/dorees?/g,'dore').replace(/argentees?/g,'argente')
  .replace(/[^a-z0-9]+/g, ' ').trim();

export function tokens(value) {
  return normalize(value).split(' ').filter(x => x.length > 2 && !['avec', 'pour', 'une', 'des', 'les', 'dans', 'sans', 'look', 'tenue'].includes(x))
    .map(x => x.endsWith('s') && x.length > 4 ? x.slice(0, -1) : x);
}

const garmentTypes = new Map([
  ...['jean', 'pantalon', 'chino'].map(t => [t, 'pantalon']),
  ...['chemise', 'chemisette', 'blouse', 'polo'].map(t => [t, 'chemise']),
  ...['basket', 'chaussure', 'bottine', 'botte', 'mocassin', 'sandale', 'escarpin'].map(t => [t, 'chaussure']),
  ...['slip', 'boxer', 'calecon', 'culotte', 'soutien'].map(t => [t, 'sous-vetement']),
  ...['pull', 'gilet', 'cardigan'].map(t => [t, 'pull']),
  ...['veste', 'blazer'].map(t => [t, 'veste']),
  ...['tshirt', 'sweat', 'robe', 'jupe', 'short', 'manteau', 'chaussette', 'pyjama', 'sac'].map(t => [t, t]),
]);

const clothingColors=new Set(['blanc','noir','bleu','rose','beige','gris','marron','vert','rouge','ecru','jaune','violet','mauve','orange','bordeaux','creme','ivoire','kaki','dore','argente','multicolore']);
export function compactPhotoQuery(piece){
  const words=tokens(piece);
  const garment=words.find(t=>garmentTypes.has(t));
  if(!garment)return piece;
  const color=words.find(t=>clothingColors.has(t));
  return [garment==='tshirt'?'t-shirt':garment,color].filter(Boolean).join(' ');
}

export function matches(query, text) {
  const haystack = tokens(text);
  const wanted = tokens(query);
  if (haystack.includes('pyjama') && !wanted.includes('pyjama')) return false;
  // The first garment type in the product title prevents "boxer bleu jean"
  // from becoming a cheap match for "jean bleu".
  const expectedType = wanted.map(t => garmentTypes.get(t)).find(Boolean);
  const actualType = haystack.map(t => garmentTypes.get(t)).find(Boolean);
  if (expectedType && actualType && expectedType !== actualType) return false;
  return wanted.length > 0 && wanted.every(t => haystack.includes(t) || (['chemise','chaussure','pantalon'].includes(t) && garmentTypes.get(t)===actualType));
}

export function parsePrice(raw) {
  if (typeof raw === 'number') return Number.isFinite(raw) && raw > 0 ? raw : null;
  if (typeof raw !== 'string') return null;
  const cleaned = raw.replace(/[\s\u00a0\u202f]/g, '').replace(/€/g, '').replace(/EUR/gi, '');
  if (!/^\d+(?:[.,]\d{1,2})?$/.test(cleaned)) return null;
  const price = Number(cleaned.replace(',', '.'));
  return Number.isFinite(price) && price > 0 ? price : null;
}

export function safeUrl(raw, base, sameHost = false) {
  if (typeof raw !== 'string' || !raw.trim()) return null;
  try {
    const url = new URL(raw, base);
    if (url.protocol !== 'https:') return null;
    if (sameHost && url.hostname !== new URL(base).hostname) return null;
    return url.href;
  } catch { return null; }
}

// Some merchant themes emit literal line breaks inside their JSON description.
// Escape control characters in strings only, without executing storefront scripts.
export function parseSchemaJson(text) {
  let inside = false, escaped = false, clean = '';
  for (const char of text) {
    if (inside && char.charCodeAt(0) < 32) {
      clean += `\\u${char.charCodeAt(0).toString(16).padStart(4, '0')}`;
      escaped = false;
      continue;
    }
    clean += char;
    if (char === '"' && !escaped) inside = !inside;
    if (char === '\\' && !escaped) escaped = true; else escaped = false;
  }
  return JSON.parse(clean);
}

export function parseProducts(html, pageUrl, store) {
  const $ = load(html);
  const found = [];
  let hasStructuredProduct = false;
  const add = product => {
    if (!product || typeof product !== 'object') return;
    const types = [].concat(product['@type'] || []);
    if (types.includes('Product')) {
      hasStructuredProduct = true;
      const offers = [].concat(product.offers || []).flatMap(o => o.offers ? [].concat(o.offers) : [o]);
      for (const offer of offers) {
        const price = parsePrice(offer.price ?? offer.priceSpecification?.price);
        const currency = offer.priceCurrency || offer.priceSpecification?.priceCurrency;
        const availability = String(offer.availability || '');
        // Aggregate lowPrice is not an actual purchasable offer and is deliberately excluded.
        if (!price || currency !== 'EUR' || /OutOfStock|Discontinued|SoldOut/i.test(availability)) continue;
        const url = safeUrl(offer.url || product.url || pageUrl, pageUrl, true);
        const image = [].concat(product.image || [])[0];
        if (url && typeof product.name === 'string') found.push({
          name: product.name.trim(), price, currency: 'EUR', url,
          image: safeUrl(typeof image === 'object' ? image?.url : image || '', pageUrl),
          storeId: store.id, store: store.name, checkedAt: new Date().toISOString(),
          availability: /pr[eé]commande/i.test(product.name) || /PreOrder/i.test(availability) ? 'preorder' : /InStock/i.test(availability) ? 'in_stock' : 'unknown',
        });
      }
    }
    // Only schema containers; avoid walking large unrelated storefront state.
    for (const key of ['@graph', 'itemListElement', 'item', 'mainEntity', 'hasVariant']) {
      if (product[key]) [].concat(product[key]).forEach(add);
    }
  };
  $('script[type="application/ld+json"]').each((_, el) => {
    try { [].concat(parseSchemaJson($(el).text())).forEach(add); } catch { /* isolated malformed script */ }
  });
  if (!found.length && !hasStructuredProduct) {
    const price = parsePrice($('meta[property="product:price:amount"]').attr('content'));
    const currency = $('meta[property="product:price:currency"]').attr('content');
    if (price && currency === 'EUR' && $('h1').first().text().trim()) found.push({
      name: $('h1').first().text().trim(), price, currency, url: pageUrl,
      image: safeUrl($('meta[property="og:image"]').attr('content') || '', pageUrl),
      storeId: store.id, store: store.name, checkedAt: new Date().toISOString(), availability: 'unknown',
    });
  }
  const unique = new Map();
  for (const offer of found) {
    const url = new URL(offer.url);
    url.search = ''; url.hash = '';
    // One minimum observed per product, with original variant URL kept for purchase.
    const prior = unique.get(url.href);
    if (!prior || offer.price < prior.price) unique.set(url.href, offer);
  }
  return [...unique.values()];
}

export function parseHmListing(html, pageUrl, store) {
  const $ = load(html);
  let hits;
  try { hits = JSON.parse($('#__NEXT_DATA__').text()).props.pageProps.plpProps.productListingSectionProps.productListingData.hits; } catch { return {offers:[],candidates:[]}; }
  const offers = [], candidates = [];
  for (const hit of hits || []) {
    if (hit.isComingSoon || hit.isPlpVideo || hit.locale !== 'fr_fr' || hit.priceSymbol !== '€') continue;
    const current = hit.productColor?.colorName;
    const url = safeUrl(hit.pdpUrl, pageUrl, true);
    const displayed = hit.prices?.find(p=>p.priceType==='redPrice') || hit.prices?.find(p=>p.priceType==='whitePrice');
    const price = parsePrice(displayed?.price);
    if (url && price && typeof hit.title === 'string' && current) {
      const sizes = hit.sizes || [];
      if (!sizes.length || sizes.some(s=>Number(s.stock)>0)) offers.push({name:`${hit.title} — ${current}`,price,currency:'EUR',url,image:safeUrl(hit.imageProductSrc || hit.imageModelSrc,pageUrl),storeId:store.id,store:store.name,checkedAt:new Date().toISOString(),availability:sizes.length?'in_stock':'unknown'});
    }
    for (const swatch of hit.swatches || []) {
      const link = safeUrl(swatch.colorLink, pageUrl, true);
      if (link && swatch.colorName && hit.title) candidates.push({name:`${hit.title} — ${swatch.colorName}`,url:link,color:swatch.colorName});
    }
  }
  return {offers,candidates};
}

export function hmColorUrl(html, pageUrl, query) {
  try {
    const $=load(html);
    const data=JSON.parse($('#__NEXT_DATA__').text()).props.pageProps.plpProps.productListingSectionProps.productListingData;
    const color=data.facets?.find(f=>f.id==='colorWithNames')?.values?.find(v=>tokens(query).includes(normalize(v.id.split('_')[0])));
    if(!color) return null;
    const url=new URL(pageUrl);url.searchParams.set('colorWithNames',color.id);return url.href;
  } catch {return null;}
}

function garmentQuery(piece) {
  return tokens(piece).find(t=>garmentTypes.has(t)) || tokens(piece)[0] || '';
}

function productLinks(html, pageUrl, store, query) {
  const $ = load(html);
  const pattern = store.id === 'shein' ? /-p-\d+\.html/ : /-p\d+\.html/;
  const links = $('a[href]').map((_,el)=>({url:safeUrl($(el).attr('href'),pageUrl,true),name:$(el).attr('aria-label') || $(el).text() || $(el).find('img').attr('alt') || ''})).get();
  return [...new Map(links.filter(l=>l.url&&pattern.test(l.url)&&matches(garmentQuery(query),l.name)).map(l=>[l.url,l])).values()].slice(0,3);
}

async function request(url, maxBytes = 5_000_000, authorizeRedirect = null, redirects = 0) {
  const response = await fetch(url, { headers: { Accept: 'text/html,application/xml,text/plain' }, redirect: 'manual', signal: AbortSignal.timeout(15000) });
  if ([301, 302, 303, 307, 308].includes(response.status)) {
    const target = safeUrl(response.headers.get('location'), url, true);
    if (!target || target === url) throw new ScrapeError('unavailable', 'Redirection non prise en charge.');
    if (/captcha|challenge|verify|login|auth\/|geetest/i.test(new URL(target).pathname)) throw new ScrapeError('blocked','La boutique demande une vérification humaine ou une connexion.');
    if (redirects<3 && authorizeRedirect?.(target)) {
      await pause(1000);
      return request(target,maxBytes,authorizeRedirect,redirects+1);
    }
    throw new ScrapeError('unavailable', 'La boutique a changé son adresse ; connecteur à actualiser.');
  }
  if ([401, 403, 429].includes(response.status)) throw new ScrapeError('blocked', `Accès automatisé refusé (HTTP ${response.status}).`);
  if (!response.ok) throw new ScrapeError('unavailable', `La boutique répond HTTP ${response.status}.`);
  let size = 0; const chunks = [];
  for await (const chunk of response.body) {
    size += chunk.length;
    if (size > maxBytes) throw new ScrapeError('unavailable', 'Page trop volumineuse.');
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString('utf8');
}

async function policy(store) {
  const cached = policies.get(store.id);
  if (cached && Date.now() - cached.at < 3600000) return cached.rules;
  let text;
  try { text = await request(`${store.origin}/robots.txt`, 150000); }
  catch { throw new ScrapeError('robots', 'Règles robots.txt inaccessibles : collecte suspendue.'); }
  // Some Shopify templates concatenate the first directive to User-agent.
  text = text.replace(/(User-agent:[^\r\n]*?)(Disallow:|Allow:|Crawl-delay:)/gi, '$1\n$2');
  const rules = robotsParser(`${store.origin}/robots.txt`, text);
  policies.set(store.id, { at: Date.now(), rules });
  return rules;
}

async function allowedFetch(store, url, rules) {
  if (!safeUrl(url, store.origin, true)) throw new ScrapeError('unavailable', 'Adresse hors de la boutique.');
  if (rules.isAllowed(url, AGENT) === false) throw new ScrapeError('robots', 'Collecte exclue par robots.txt.');
  const wait = Math.max(1000, Number(rules.getCrawlDelay(AGENT) || 0) * 1000);
  if (wait > 10000) throw new ScrapeError('robots', 'Délai de collecte trop long pour cette recherche.');
  await pause(wait);
  return request(url,5_000_000,target=>rules.isAllowed(target,AGENT)!==false);
}

async function catalog(store, rules) {
  const hit = cache.get(store.id);
  if (hit && Date.now() - hit.at < 15 * 60000) return hit.urls;
  const root = load(await allowedFetch(store, `${store.origin}/sitemap.xml`, rules), { xmlMode: true });
  let urls = root('url > loc').map((_, e) => root(e).text()).get();
  const children = root('sitemap > loc').map((_, e) => root(e).text()).get().filter(u => /sitemap_products/i.test(u)).slice(0, 4);
  for (const child of children) {
    const xml = load(await allowedFetch(store, child, rules), { xmlMode: true });
    urls.push(...xml('url > loc').map((_, e) => xml(e).text()).get());
  }
  urls = [...new Set(urls)].filter(u => safeUrl(u, store.origin, true) && new URL(u).pathname.startsWith('/products/'));
  cache.set(store.id, { at: Date.now(), urls });
  return urls;
}

async function scrapeStore(store, pieces, onProgress, options = {}) {
  const state = { id: store.id, name: store.name, status: 'searching', count: 0, pages: 0, message: 'Lecture des règles de collecte…', urls: [], searchLinks:pieces.map(query=>({query,url:storeSearchUrl(store,query)})).filter(l=>l.url), checkedAt: new Date().toISOString() };
  const update = patch => { Object.assign(state, patch); onProgress({ ...state, urls: [...state.urls] }); };
  update({});
  const products = pieces.map(() => []);
  let dynamic = false;
  try {
    const rules = await policy(store);
    if (store.method === 'search') {
      for (let i = 0; i < pieces.length; i++) {
        const url = storeSearchUrl(store, pieces[i]);
        update({ message: `Recherche : ${pieces[i]}`, urls: [...state.urls, url] });
        const html = await allowedFetch(store, url, rules);
        products[i] = parseProducts(html, url, store).filter(p => matches(pieces[i], p.name));
        const candidates = productLinks(html,url,store,pieces[i]);
        if (!products[i].length && !candidates.length) dynamic = true;
        for (const candidate of candidates) {
          update({urls:[...state.urls,candidate.url]});
          const detail = await allowedFetch(store,candidate.url,rules);
          products[i].push(...parseProducts(detail,candidate.url,store).filter(p=>matches(pieces[i],p.name)));
        }
        update({ pages: state.pages + 1 });
      }
    } else if (store.method === 'hm') {
      const seed = `${store.origin}/fr_fr/homme/catalogue-par-produit/polos.html`;
      update({message:'Lecture des rayons publics H&M…',urls:[seed]});
      const seedHtml = await allowedFetch(store,seed,rules);
      const pages = new Map([[seed,seedHtml]]);
      const $ = load(seedHtml);
      const categories = [...new Set($('a[href]').map((_,el)=>safeUrl($(el).attr('href'),store.origin,true)).get().filter(u=>u && !new URL(u).search && !new URL(u).hash && /\/fr_fr\/(homme|femme)\/(catalogue-par-produit|chaussures)\//.test(u)))];
      for (let i=0;i<pieces.length;i++) {
        const type = garmentQuery(pieces[i]);
        const relevant = categories.filter(u=>(!['homme','femme'].includes(options.department)||u.includes(`/fr_fr/${options.department}/`)) && matches(type,decodeURIComponent(new URL(u).pathname)) && (type!=='chaussure'||u.includes('/tout-afficher.html'))).sort((a,b)=>new URL(a).pathname.length-new URL(b).pathname.length).slice(0,2);
        for (let url of relevant) {
          update({message:`Recherche H&M : ${pieces[i]}`,urls:[...new Set([...state.urls,url])]});
          if(!pages.has(url)) pages.set(url,await allowedFetch(store,url,rules));
          const filtered=hmColorUrl(pages.get(url),url,pieces[i]);
          if(filtered && filtered!==url) {
            url=filtered;
            update({urls:[...new Set([...state.urls,url])]});
            if(!pages.has(url)) pages.set(url,await allowedFetch(store,url,rules));
          }
          const listing = parseHmListing(pages.get(url),url,store);
          products[i].push(...listing.offers.filter(p=>matches(pieces[i],p.name)));
          const known = new Set(products[i].map(p=>p.url));
          const candidates = products[i].length ? [] : [...new Map(listing.candidates.filter(p=>matches(pieces[i],p.name)&&!known.has(p.url)).map(p=>[p.url,p])).values()].slice(0,3);
          for (const candidate of candidates) {
            update({message:`Vérification H&M : ${pieces[i]}`,urls:[...new Set([...state.urls,candidate.url])]});
            const detail = await allowedFetch(store,candidate.url,rules);
            for(const offer of parseProducts(detail,candidate.url,store)) {
              const enriched={...offer,name:`${offer.name} — ${candidate.color}`};
              if(matches(pieces[i],enriched.name)) products[i].push(enriched);
            }
          }
          update({pages:state.pages+1,count:products.flat().length});
        }
        products[i] = [...new Map(products[i].map(p=>[p.url,p])).values()];
      }
    } else {
      update({ message: 'Lecture du catalogue public…' });
      const urls = await catalog(store, rules);
      for (let i = 0; i < pieces.length; i++) {
        const candidates = urls.filter(u => matches(pieces[i], decodeURIComponent(new URL(u).pathname))).slice(0, 3);
        for (const url of candidates) {
          update({ message: `Vérification : ${pieces[i]}`, urls: [...state.urls, url] });
          try {
            const html = await allowedFetch(store, url, rules);
            products[i].push(...parseProducts(html, url, store).filter(p => matches(pieces[i], `${p.name} ${decodeURIComponent(new URL(p.url).pathname)}`)));
            update({ pages: state.pages + 1, count: products.flat().length });
          } catch (error) {
            if (['blocked', 'robots'].includes(error.status)) throw error;
            state.message = error.message;
          }
        }
      }
    }
    const count = products.flat().length;
    update({ status: count ? 'done' : dynamic ? 'dynamic' : 'empty', count, message: count ? `${count} offre(s) avec prix en euros.` : dynamic ? 'Page chargée, mais aucun catalogue exploitable sans exécution de son application. Aucun prix extrait.' : 'Aucune offre correspondante dans les pages examinées.' });
  } catch (error) {
    update({ status: error.status || 'unavailable', count: products.flat().length, message: error.status ? error.message : 'Connexion impossible ou délai dépassé.' });
  }
  return { state, products };
}

// Serialize work for each domain even when multiple local searches are submitted.
async function exclusive(store, work) {
  const prior = locks.get(store.id) || Promise.resolve();
  const next = prior.catch(() => {}).then(work);
  locks.set(store.id, next);
  try { return await next; } finally { if (locks.get(store.id) === next) locks.delete(store.id); }
}

export async function searchOutfit(pieces, storeIds, onProgress = () => {}, options = {}) {
  const selected = STORES.filter(s => storeIds.includes(s.id));
  const queries=options.photo?pieces.map(compactPhotoQuery):pieces;
  const collected = await Promise.all(selected.map(store => exclusive(store, () => scrapeStore(store, queries, onProgress,options))));
  const items = pieces.map((query, index) => {
    const offers = collected.flatMap(r => r.products[index]).sort((a, b) => a.price - b.price);
    return { query, offers, best: offers[0] || null };
  });
  const found = items.filter(i => i.best);
  return {
    items, sources: collected.map(r => r.state), checkedAt: new Date().toISOString(),
    subtotal: Math.round(found.reduce((sum, i) => sum + i.best.price, 0) * 100) / 100,
    complete: found.length === pieces.length,
    note: 'Articles similaires aux pièces détectées sur votre photo. Le modèle exact n’est pas garanti. Prix minimum parmi les offres collectées, hors livraison ; taille, couleur et stock à confirmer en boutique. Exploration limitée des rayons et fiches : couverture partielle des catalogues.',
  };
}
