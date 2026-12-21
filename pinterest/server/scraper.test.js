import test from 'node:test';
import assert from 'node:assert/strict';
import { matches, parsePrice, parseProducts, parseSchemaJson, safeUrl, parseHmListing, hmColorUrl,compactPhotoQuery } from './scraper.js';
import { app } from './index.js';
import { analyzePhoto } from './vision.js';

test('parse des prix euros sans transformer une fourchette en prix', () => {
  assert.equal(parsePrice('1 299,90 €'), 1299.9);
  assert.equal(parsePrice('49.95'), 49.95);
  for (const invalid of ['49–99 €', 'à partir de 30 €', '', '-5', '0', null, {}]) assert.equal(parsePrice(invalid), null);
});
test('la recherche photo conserve le type et la couleur sans exiger les mots accessoires du modèle',()=>{
  assert.equal(compactPhotoQuery('polo à manches courtes rose clair'),'polo rose');
  assert.equal(compactPhotoQuery('pantalon ajusté en coton blanc'),'pantalon blanc');
  assert.equal(compactPhotoQuery('t-shirt côtelé noir'),'t-shirt noir');
  assert.equal(compactPhotoQuery('chemise grise'),'chemise gris');
  assert.equal(compactPhotoQuery('combinaison argentée'),'combinaison argentée');
});
test('correspondance de tous les termes et normalisation couleurs / accents', () => {
  assert.ok(matches('chemise blanche', 'chemises en lin blanc'));
  assert.ok(matches('t-shirt noir', 't shirt noire coton'));
  assert.ok(!matches('chemise blanche', 'chemise bleu'));
  assert.ok(!matches('jean', 'jeannette robe'));
  assert.ok(!matches('chemise', 'ensemble pyjama chemise pantalon'));
  assert.ok(matches('chemise blanche', 'chemise superblanc'));
  assert.ok(!matches('jean bleu', 'Boxer bleu en coton Redoutable Bleu Jean'));
  assert.ok(!matches('jean bleu', 'Chemise en jean bleu'));
  assert.ok(matches('veste en jean', 'Veste courte en jean'));
  assert.ok(matches('jean bleu', 'Le jean stretch Donna Bleu medium'));
  assert.ok(matches('chemise rose','Polo Relaxed Fit rose clair'));
  assert.ok(matches('chaussures blanches','Baskets en toile blanc'));
  assert.ok(matches('chaussures blanches','Mocassins blancs'));
  assert.ok(!matches('polo rose','Chemise en lin rose'));
  assert.ok(!matches('chaussures blanches','Chaussettes blanches'));
  assert.ok(!matches('', 'chemise'));
});
test('lit les descriptions JSON de marchands contenant des retours de ligne bruts', () => {
  assert.deepEqual(parseSchemaJson('{"description":"Ligne 1\nLigne 2", "name":"Une \\"chemise\\""}'), { description: 'Ligne 1\nLigne 2', name: 'Une "chemise"' });
});
test('ne conserve que les offres EUR à prix concret, sans rupture', () => {
  const products = [
    { '@type': 'Product', name: 'Chemise blanche', image: '//shop.example/photo.jpg', offers: [
      { price: '59.90', priceCurrency: 'EUR', availability: 'https://schema.org/InStock', url: '/products/chemise?variant=1' },
      { price: '49.90', priceCurrency: 'EUR', availability: 'https://schema.org/InStock', url: '/products/chemise?variant=2' },
      { price: '10', priceCurrency: 'EUR', availability: 'https://schema.org/OutOfStock', url: '/products/chemise?variant=3' },
      { price: '5', priceCurrency: 'USD', url: '/products/chemise?variant=4' },
    ] },
    { '@type': 'Product', name: 'Fourchette', offers: { '@type': 'AggregateOffer', lowPrice: 12, priceCurrency: 'EUR' } },
  ];
  const html = `<script type="application/ld+json">${JSON.stringify({ '@graph': products })}</script>`;
  const found = parseProducts(html, 'https://shop.example/products/chemise', { id: 'test', name: 'Test' });
  assert.equal(found.length, 1);
  assert.equal(found[0].price, 49.9);
  assert.equal(found[0].availability, 'in_stock');
  assert.equal(found[0].url, 'https://shop.example/products/chemise?variant=2');
});
test('refuse les liens dangereux ou hors boutique', () => {
  assert.equal(safeUrl('javascript:alert(1)', 'https://shop.example'), null);
  assert.equal(safeUrl('http://127.0.0.1', 'https://shop.example'), null);
  assert.equal(safeUrl('https://other.example', 'https://shop.example', true), null);
  assert.equal(safeUrl('/products/chemise', 'https://shop.example', true), 'https://shop.example/products/chemise');
});
test('les métadonnées ne réintroduisent pas une offre en rupture', () => {
  const html = `<h1>Chemise</h1><meta property="product:price:amount" content="40"><meta property="product:price:currency" content="EUR"><script type="application/ld+json">{"@type":"Product","name":"Chemise","offers":{"price":40,"priceCurrency":"EUR","availability":"https://schema.org/OutOfStock"}}</script>`;
  assert.deepEqual(parseProducts(html, 'https://shop.example/products/chemise', { id: 'test', name: 'Test' }), []);
});
test('API : santé, validation des paramètres et origine', async () => {
  const server = app.listen(0, '127.0.0.1');
  await new Promise(resolve => server.once('listening', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    assert.equal((await fetch(`${base}/api/health`)).status, 200);
    const send = body => fetch(`${base}/api/photo-search`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    assert.equal((await send({ pieces: ['polo rose'], stores: ['hm'] })).status, 400);
    assert.equal((await send({ image: 'invalid', stores: ['http://localhost'] })).status, 400);
    assert.equal((await send({ image: 'invalid', stores: [] })).status, 400);
    assert.equal((await fetch(`${base}/api/search`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pieces:['polo rose'],stores:['hm']})})).status,404);
    assert.equal((await fetch(`${base}/api/stores`, { headers: { Origin: 'https://evil.example' } })).status, 403);
    assert.equal((await fetch(`${base}/api/search/missing`)).status, 404);
  } finally { server.closeAllConnections(); await new Promise(resolve => server.close(resolve)); }
});
test('photo : refuse un faux fichier ou un format inattendu avant tout appel au modèle', async () => {
  await assert.rejects(analyzePhoto('data:image/svg+xml;base64,PHN2Zz4='), /JPEG/);
  await assert.rejects(analyzePhoto('data:image/png;base64,aGVsbG8='), /valide/);
});
test('photo : envoie une image au service local et traite son JSON, puis explique son absence', async () => {
  const original = globalThis.fetch;
  const image = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j5wAAAABJRU5ErkJggg==';
  try {
    globalThis.fetch = async (url, options) => {
      assert.equal(url, 'http://127.0.0.1:11434/api/chat');
      const body = JSON.parse(options.body);
      assert.equal(body.messages[0].images[0], image.split(',')[1]);
      assert.equal(body.stream, false);
      assert.equal(body.think, false);
      assert.equal(body.format.type, 'object');
      return new Response(JSON.stringify({ message: { content: JSON.stringify({ pieces: [' chemise blanche ', 'jean bleu'] }) } }), { headers: { 'Content-Type': 'application/json' } });
    };
    assert.deepEqual(await analyzePhoto(image), ['chemise blanche', 'jean bleu']);
    globalThis.fetch=async()=>new Response(JSON.stringify({message:{content:JSON.stringify({items:[{type:'shirt',color:'grey'},{type:'shoes',color:'white'}],department:'women'})}}));
    assert.deepEqual(await analyzePhoto(image,{details:true}),{pieces:['chemise grise','chaussures blanches'],department:'femme'});
    globalThis.fetch = async () => new Response(JSON.stringify({message:{content:''},done_reason:'length'}));
    await assert.rejects(analyzePhoto(image), /n’a pas terminé/);
    globalThis.fetch = async () => new Response(JSON.stringify({message:{content:'{"pieces":[],"department":"mixte"}'}}),{headers:{'Content-Type':'application/json'}});
    await assert.rejects(analyzePhoto(image), /Aucun vêtement/);
    globalThis.fetch = async () => { throw new Error('connection refused'); };
    await assert.rejects(analyzePhoto(image), error => error.status === 503 && error.message.includes('moteur photo'));
  } finally { globalThis.fetch = original; }
});
test('parcours photo complet : détection puis collecte et comparaison sans saisie de texte', async () => {
  const original=globalThis.fetch;
  const image='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j5wAAAABJRU5ErkJggg==';
  const data={props:{pageProps:{plpProps:{productListingSectionProps:{productListingData:{hits:[{locale:'fr_fr',title:'Polo coton',pdpUrl:'/fr_fr/productpage.234.html',priceSymbol:'€',prices:[{priceType:'whitePrice',price:24.99}],productColor:{colorName:'Rose'},swatches:[{colorName:'Rose clair',colorLink:'/fr_fr/productpage.235.html'}],sizes:[{stock:2}]}]}}}}}};
  const html=`<a href="/fr_fr/homme/catalogue-par-produit/polos.html">Polos</a><script id="__NEXT_DATA__" type="application/json">${JSON.stringify(data)}</script>`;
  const requests=[];
  const server=app.listen(0,'127.0.0.1');
  await new Promise(resolve=>server.once('listening',resolve));
  const base=`http://127.0.0.1:${server.address().port}`;
  globalThis.fetch=async(url,options)=>{
    requests.push(String(url));
    if(String(url).includes(':11434/api/chat'))return new Response(JSON.stringify({message:{content:'{"pieces":["polo rose"],"department":"homme"}'}}));
    if(String(url)==='https://www2.hm.com/robots.txt')return new Response('User-agent: *\nAllow: /');
    if(String(url)==='https://www2.hm.com/fr_fr/homme/catalogue-par-produit/polos.html')return new Response(html);
    throw new Error(`Unexpected outbound request: ${url}`);
  };
  try{
    const response=await original(`${base}/api/photo-search`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({image,stores:['hm']})});
    assert.equal(response.status,202);const {id}=await response.json();
    let job;
    for(let i=0;i<100;i++){
      job=await(await original(`${base}/api/search/${id}`)).json();
      if(['done','error'].includes(job.status))break;
      await new Promise(resolve=>setTimeout(resolve,40));
    }
    assert.equal(job.status,'done');assert.deepEqual(job.pieces,['polo rose']);
    assert.equal(job.result.items[0].best.price,24.99);assert.equal(job.result.subtotal,24.99);
    assert.equal(job.result.sources[0].status,'done');assert.ok(requests[0].includes('/api/chat'));
    assert.ok(!requests.some(u=>u.includes('productpage.235.html')),'pas de requête de variante inutile lorsque le catalogue fournit déjà une offre correspondant à la couleur');
  }finally{globalThis.fetch=original;server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
});
test('H&M : distingue couleur affichée, variantes à vérifier et prix membre', () => {
  const hits = [
    {locale:'fr_fr',title:'Polo en coton',pdpUrl:'/fr_fr/productpage.123.html',priceSymbol:'€',prices:[{priceType:'whitePrice',price:24.99},{priceType:'yellowPrice',price:12.99}],productColor:{colorName:'Rose'},swatches:[{colorName:'Blanc',colorLink:'/fr_fr/productpage.124.html'}],sizes:[{stock:2}],imageProductSrc:'https://image.hm.com/test.jpg'},
    {locale:'fr_fr',title:'Polo épuisé',pdpUrl:'/fr_fr/productpage.125.html',priceSymbol:'€',prices:[{priceType:'whitePrice',price:9}],productColor:{colorName:'Rose'},sizes:[{stock:0}]},
  ];
  const data = {props:{pageProps:{plpProps:{productListingSectionProps:{productListingData:{hits,facets:[{id:'colorWithNames',values:[{id:'rose_ffc0cb'}]}]}}}}}};
  const html = `<script id="__NEXT_DATA__" type="application/json">${JSON.stringify(data)}</script>`;
  const result=parseHmListing(html,'https://www2.hm.com/fr_fr/homme/catalogue-par-produit/polos.html',{id:'hm',name:'H&M'});
  assert.equal(result.offers.length,1); assert.equal(result.offers[0].price,24.99);
  assert.equal(result.offers[0].name,'Polo en coton — Rose'); assert.equal(result.candidates.length,1);
  assert.equal(result.candidates[0].url,'https://www2.hm.com/fr_fr/productpage.124.html');
  assert.equal(hmColorUrl(html,'https://www2.hm.com/fr_fr/homme/catalogue-par-produit/polos.html','polo rose'),'https://www2.hm.com/fr_fr/homme/catalogue-par-produit/polos.html?colorWithNames=rose_ffc0cb');
  assert.equal(hmColorUrl(html,'https://www2.hm.com/fr_fr/homme/catalogue-par-produit/polos.html','polo vert'),null);
});
