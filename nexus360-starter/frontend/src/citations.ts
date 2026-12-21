export type Provenance = {
  format:string; url?:string; consulted:string; ocr:boolean; part:number;
  parts:number; original:string; sha256:string
};
type Source = {label:string;excerpt:string};
export function checkCitations(answer:string, sources:Source[]) {
  const findings:string[] = [];
  for (const match of answer.matchAll(/\[(S\d+)\]/g)) {
    const source = sources.find(item=>item.label===match[1]);
    const before = answer.slice(Math.max(0,match.index-400),match.index);
    const quote = before.match(/[«“"]([^»”"\n]{1,350})[»”"]\s*$/)?.[1].trim();
    const status = !source ? 'référence inconnue'
      : !quote ? 'affirmation à comparer au passage'
      : source.excerpt.includes(quote) ? 'citation littérale retrouvée'
      : 'citation absente du passage';
    const sentence = before.split(/[!?\n]|\.\s+|\[S\d+\]/).at(-1) ?? '';
    const numbers = (value:string)=>value.match(/\d+(?:[.,]\d+)?/g) ?? [];
    const present = new Set(numbers(source?.excerpt ?? ''));
    const missing = [...new Set(numbers(sentence).filter(number=>!present.has(number)))];
    const warning = source && missing.length ? ' · Chiffres absents du passage : '+missing.join(', ') : '';
    findings.push(match[0]+' · '+status+warning);
    if (findings.length===30) break;
  }
  return findings;
}
