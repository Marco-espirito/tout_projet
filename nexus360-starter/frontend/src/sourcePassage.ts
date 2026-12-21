export type PassageLocation={excerpt_start?:number|null;excerpt_end?:number|null;
  excerpt_total_chars?:number|null;excerpt_version?:string|null};

export function passageLabel(source:PassageLocation):string {
  const {excerpt_start:start,excerpt_end:end,excerpt_total_chars:total}=source;
  if(source.excerpt_version!=='lexical-window-v1'||typeof start!=='number'||typeof end!=='number'||typeof total!=='number'||
    !Number.isInteger(start)||!Number.isInteger(end)||!Number.isInteger(total)||start<0||end<=start||total<end)
    return 'Extrait historique · position non enregistrée';
  return `Passage : caractères ${(start+1).toLocaleString('fr-FR')} à ${end.toLocaleString('fr-FR')} sur ${total.toLocaleString('fr-FR')}`;
}
