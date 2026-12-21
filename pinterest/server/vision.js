import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const runtime = fileURLToPath(new URL('../.runtime/', import.meta.url));
const model = () => process.env.OLLAMA_MODEL || 'qwen3-vl:2b-instruct';
const garmentLabels={polo:'polo',tshirt:'t-shirt',shirt:'chemise',sweater:'pull',cardigan:'gilet',jacket:'veste',coat:'manteau',blazer:'blazer',dress:'robe',skirt:'jupe',jeans:'jean',trousers:'pantalon',shorts:'short',suit:'costume',jumpsuit:'combinaison',sneakers:'baskets',loafers:'mocassins',boots:'bottes',sandals:'sandales',heels:'escarpins',shoes:'chaussures',socks:'chaussettes',hat:'chapeau',bag:'sac',belt:'ceinture',scarf:'écharpe'};
const colorLabels={pink:'rose',white:'blanc',black:'noir',blue:'bleu',grey:'gris',beige:'beige',brown:'marron',green:'vert',red:'rouge',yellow:'jaune',purple:'violet',orange:'orange',cream:'écru',burgundy:'bordeaux',gold:'doré',silver:'argenté',multicolour:'multicolore',unknown:''};
function garmentLabel(item){
  const type=garmentLabels[item?.type];if(!type||!Object.hasOwn(colorLabels,item.color))return null;
  let color=colorLabels[item.color];
  const plural=['sneakers','loafers','boots','sandals','heels','shoes','socks'].includes(item.type);
  const feminine=['shirt','jacket','dress','skirt','jumpsuit','sneakers','boots','sandals','shoes','socks','belt','scarf'].includes(item.type);
  if(feminine)color=({blanc:'blanche',noir:'noire',bleu:'bleue',gris:'grise',vert:'verte',violet:'violette',écru:'écrue',doré:'dorée',argenté:'argentée'})[color]||color;
  if(plural&&color&&!['marron','orange','bordeaux'].includes(color)&&!color.endsWith('s'))color+='s';
  return [type,color].filter(Boolean).join(' ');
}

export async function visionStatus() {
  try {
    const response = await fetch('http://127.0.0.1:11434/api/tags', {signal:AbortSignal.timeout(2000)});
    if (!response.ok) throw new Error('Unavailable');
    const data = await response.json();
    const ready = data.models?.some(m => m.name === model() || m.model === model());
    let message=ready ? 'Reconnaissance photo prête.' : 'Téléchargement du modèle photo nécessaire ou en cours.';
    if(!ready){
      try{const progress=JSON.parse(await readFile(path.join(runtime,'vision-install.json'),'utf8'));
        if(progress.model===model() && Date.now()-progress.updatedAt<120000) message=progress.status.startsWith('pulling')&&progress.progress!==null?`Téléchargement du modèle photo : ${progress.progress} %`:'Préparation du modèle photo…';
      }catch{}
    }
    return {ready:!!ready,message,model:model()};
  } catch {
    const installing = existsSync(path.join(runtime, 'ollama-windows-amd64.zip'));
    return {ready:false,message:installing ? 'Installation du moteur photo en cours…' : 'Moteur photo non démarré. Lancez l’installation locale.',model:model()};
  }
}

export async function startLocalVision() {
  const binary = path.join(runtime, 'ollama', 'ollama.exe');
  if (!existsSync(binary)) return;
  try { await fetch('http://127.0.0.1:11434/api/tags', {signal:AbortSignal.timeout(1000)}); return; } catch {}
  const child = spawn(binary, ['serve'], {detached:true,windowsHide:true,stdio:'ignore',env:{...process.env,OLLAMA_HOST:'127.0.0.1:11434',OLLAMA_MODELS:path.join(runtime,'models'),OLLAMA_NO_CLOUD:'1'}});
  child.on('error',()=>{}); child.unref();
}

export function validatePhoto(dataUrl) {
  if (typeof dataUrl !== 'string' || dataUrl.length > 11_200_000) throw new Error('Photo trop volumineuse (8 Mo maximum).');
  const match = dataUrl.match(/^data:image\/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$/);
  if (!match) throw new Error('Utilisez une photo JPEG, PNG ou WebP.');
  const buffer = Buffer.from(match[2], 'base64');
  const valid = match[1] === 'jpeg' ? buffer[0] === 255 && buffer[1] === 216 && buffer[2] === 255
    : match[1] === 'png' ? buffer.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))
    : buffer.subarray(0, 4).toString() === 'RIFF' && buffer.subarray(8, 12).toString() === 'WEBP';
  if (!valid || buffer.length > 8 * 1024 * 1024) throw new Error('Le fichier ne correspond pas à une image valide de moins de 8 Mo.');
  return match[2];
}

export async function analyzePhoto(dataUrl, {details = false} = {}) {
  const image = validatePhoto(dataUrl);
  let response;
  try {
    response = await fetch('http://127.0.0.1:11434/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: AbortSignal.timeout(300000),
      body: JSON.stringify({
        model: model(), stream: false, think: false, options: { temperature: 0, num_predict: 512, num_ctx: 4096 },
        format: {type:'object',properties:{items:{type:'array',minItems:0,maxItems:6,items:{type:'object',properties:{type:{type:'string',enum:Object.keys(garmentLabels)},color:{type:'string',enum:Object.keys(colorLabels)}},required:['type','color']}},department:{type:'string',enum:['men','women','unisex']}},required:['items','department']},
        messages: [{ role: 'user', images: [image], content: 'Identify the visible garments and shoes in the main outfit. For EACH item, select its garment TYPE and its dominant COLOR from the JSON schema. Color is required: use what you see, not a default. A polo has a collar and a short button opening at the neck; a shirt has buttons down its whole front. Ignore mirror duplicates. If this is a screenshot, focus on the uploaded outfit photograph and ignore interface text and decorative photos. Do not guess brands or invisible items. Select the commercial clothing department according to garment cut: men, women or unisex. Return at most 6 items. If no garment is visible, return an empty items array. Return JSON only.' }],
      }),
    });
  } catch (cause) {
    const error = new Error(cause.name === 'TimeoutError' ? 'L’analyse locale a dépassé cinq minutes. Essayez une photo recadrée sur la tenue et fermez les applications lourdes.' : 'Le moteur photo ne répond pas encore. Attendez la fin de l’installation locale ou relancez scripts/setup-vision.ps1, puis réessayez avec votre photo.');
    error.status = 503; throw error;
  }
  if (!response.ok) {
    const details = await response.json().catch(()=>({}));
    const error = new Error(/memory|allocation|RAM/i.test(details.error || '') ? 'La mémoire disponible est insuffisante pour analyser la photo. Fermez les applications lourdes puis réessayez.' : /not found/i.test(details.error || '') ? 'Le modèle photo n’est pas disponible. Relancez l’installation locale du modèle.' : 'Le moteur local n’a pas pu analyser cette photo. Essayez une image plus nette, recadrée sur la tenue.');
    error.status = 503; throw error;
  }
  const data = await response.json();
  if(!data.message?.content?.trim()) throw new Error('Le moteur photo n’a pas terminé sa réponse. Réessayez avec une image centrée sur la tenue.');
  let parsed;
  try { parsed = JSON.parse(data.message?.content || '{}'); } catch { throw new Error('La photo n’a pas pu être interprétée. Réessayez avec une photo plus nette.'); }
  const labels=Array.isArray(parsed.items)?parsed.items.map(garmentLabel).filter(Boolean):parsed.pieces;
  if (!Array.isArray(labels)) throw new Error('Le moteur photo a renvoyé une réponse incomplète. Réessayez.');
  const pieces = [...new Set(labels.filter(p => typeof p === 'string' && p.trim().length >= 3).slice(0, 6).map(p => p.trim().slice(0, 100)))];
  if (!pieces.length) throw new Error('Aucun vêtement détecté. Essayez une autre photo.');
  const department=({men:'homme',women:'femme',unisex:'mixte',homme:'homme',femme:'femme'})[parsed.department]||'mixte';
  return details ? {pieces,department} : pieces;
}
