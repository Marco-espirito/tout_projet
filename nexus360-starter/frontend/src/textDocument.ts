export const MAX_DOCUMENT_BYTES=48000;
type TextFile=Pick<File,'name'|'size'|'arrayBuffer'>;

export async function readTextDocument(file:TextFile,signal:AbortSignal):Promise<{filename:string;content:string}> {
  if(signal.aborted)throw new DOMException('Aborted','AbortError');
  if(!file.name||file.name.length>120||file.name!==file.name.trim()||file.name.startsWith('.')||
    /[\\/:<>"|?*\x00-\x1f\x7f]/.test(file.name)||! /\.(txt|md)$/i.test(file.name))
    throw new Error('Choisissez un fichier .txt ou .md avec un nom simple.');
  if(file.size<1||file.size>MAX_DOCUMENT_BYTES)throw new Error('Le fichier doit contenir au maximum 48 000 octets.');
  const bytes=await file.arrayBuffer();
  if(signal.aborted)throw new DOMException('Aborted','AbortError');
  if(bytes.byteLength>MAX_DOCUMENT_BYTES)throw new Error('Le fichier dépasse la limite.');
  let text:string;
  try{text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);}catch{throw new Error('Le document doit être encodé en UTF-8.');}
  text=text.replace(/\r\n?/g,'\n').trim();
  if(!text||Array.from(text).length>12000||/[\x00-\x08\x0b-\x1f\x7f]/.test(text))
    throw new Error('Le document doit être du texte simple, non vide, de 12 000 caractères maximum.');
  return {filename:file.name,content:text};
}
