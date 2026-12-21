import {searchOutfit} from '../server/scraper.js';
import {writeFile} from 'node:fs/promises';
const result=await searchOutfit(['polo rose','pantalon blanc','mocassins blancs'],['shein','hm','zara','forlife','patine'],source=>console.log(source.id,source.status,source.count,source.message),{department:'homme'});
await writeFile('.runtime/retail-test.json',JSON.stringify(result,null,2));
console.log(JSON.stringify({items:result.items.map(i=>({piece:i.query,count:i.offers.length,best:i.best?{name:i.best.name,price:i.best.price,store:i.best.store}:null})),sources:result.sources.map(s=>({id:s.id,status:s.status,count:s.count})),subtotal:result.subtotal},null,2));
