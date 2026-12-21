import { searchOutfit,STORES } from '../server/scraper.js';
const pieces = process.argv.slice(2).length ? process.argv.slice(2) : ['chemise'];
const result = await searchOutfit(pieces, STORES.map(s=>s.id), source => console.log(source.id, source.status, source.count, source.message));
console.log(JSON.stringify(result, null, 2));
