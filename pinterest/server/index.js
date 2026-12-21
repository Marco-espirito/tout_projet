import express from 'express';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { existsSync } from 'node:fs';
import { STORES, searchOutfit } from './scraper.js';
import { analyzePhoto, validatePhoto, visionStatus, startLocalVision } from './vision.js';

export const app = express();
app.disable('x-powered-by');
app.use((req, res, next) => {
  // API is local. Reject cross-site browser calls, including requests to vision.
  const origin = req.get('origin');
  if (origin && !/^http:\/\/(127\.0\.0\.1|localhost):(3001|5173)$/.test(origin)) return res.status(403).json({ error: 'Origine refusée.' });
  res.set('X-Content-Type-Options', 'nosniff');
  next();
});
app.use(express.json({ limit: '12mb' }));
const jobs = new Map();
let activeVision = false;

app.get('/api/health', (_req, res) => res.json({ ok: true, app:'ensemble', version:'2.0-photo' }));
app.get('/api/stores', (_req, res) => res.json(STORES.map(({ method, ...store }) => store)));
app.get('/api/vision', async (_req,res)=>res.json(await visionStatus()));
app.post('/api/photo-search', (req, res) => {
  const { image, stores } = req.body || {};
  if (!Array.isArray(stores) || !stores.length || stores.some(id => !STORES.some(s => s.id === id))) return res.status(400).json({ error: 'Sélectionnez au moins une boutique valide.' });
  try { validatePhoto(image); } catch(error) { return res.status(400).json({error:error.message}); }
  if (activeVision) return res.status(429).json({error:'Une photo est déjà en cours d’analyse. Patientez.'});
  if ([...jobs.values()].filter(j => ['running','analyzing'].includes(j.status)).length >= 2) return res.status(429).json({ error: 'Deux recherches sont déjà en cours. Patientez avant de réessayer.' });
  const id = randomUUID();
  const job = { id, status: 'analyzing', created: Date.now(), pieces: [], sources: [...new Set(stores)].map(id => ({ id, status: 'queued', name: STORES.find(s => s.id === id).name, message: 'Après reconnaissance de la photo…', count: 0, urls: [] })) };
  jobs.set(id, job);
  activeVision = true;
  (async () => {
    try {
      try { const detected = await analyzePhoto(image,{details:true}); job.pieces = detected.pieces; job.department = detected.department; } finally { activeVision = false; }
      job.status = 'running';
      job.result = await searchOutfit(job.pieces, [...new Set(stores)], source => { job.sources = job.sources.map(s => s.id === source.id ? source : s); },{department:job.department,photo:true});
      job.status = 'done';
    } catch(error) {
      job.status = 'error'; job.error = error.message || 'La recherche photo a échoué. Réessayez.';
      if(!job.pieces.length) job.sources=job.sources.map(s=>({...s,status:'skipped',message:'Analyse photo incomplète : cette boutique n’a pas été consultée.'}));
    }
  })();
  res.status(202).json({ id, status: job.status, sources: job.sources });
});
app.get('/api/search/:id', (req, res) => {
  const job = jobs.get(req.params.id);
  if (!job) return res.status(404).json({ error: 'Recherche expirée ou introuvable.' });
  res.set('Cache-Control', 'no-store').json(job);
});
setInterval(() => { for (const [id, job] of jobs) if (!['running','analyzing'].includes(job.status) && Date.now() - job.created > 3600000) jobs.delete(id); }, 60000).unref();
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
if (existsSync(path.join(root, 'dist/index.html'))) {
  app.use(express.static(path.join(root, 'dist')));
  app.get('/{*splat}', (req, res, next) => req.path.startsWith('/api/') ? next() : res.sendFile(path.join(root, 'dist/index.html')));
}
app.use((err, _req, res, _next) => res.status(err.status || 500).json({ error: err.type === 'entity.too.large' ? 'Photo trop volumineuse.' : 'Requête invalide.' }));
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  startLocalVision();
  app.listen(Number(process.env.PORT || 3001), '127.0.0.1', () => console.log('Ensemble : http://127.0.0.1:3001'));
}
