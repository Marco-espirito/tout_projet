import{writeFile,mkdir}from'node:fs/promises';
const name=process.argv[2]||'qwen3-vl:2b-instruct';
const runtime=new URL('../.runtime/',import.meta.url);
await mkdir(runtime,{recursive:true});
const response=await fetch('http://127.0.0.1:11434/api/pull',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model:name,stream:true})});
if(!response.ok)throw new Error(`Ollama HTTP ${response.status}`);
const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='',lastLog=0,lastStatus='';
for(;;){
 const{done,value}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});
 const lines=buffer.split('\n');buffer=lines.pop();
 for(const line of lines){if(!line.trim())continue;const event=JSON.parse(line);if(event.error)throw new Error(event.error);
  const progress=event.total?Math.floor((event.completed||0)/event.total*100):null;
  if(Date.now()-lastLog>10000||event.status!==lastStatus){
   console.log(`${event.status}${progress===null?'':` ${progress}%`}`);lastLog=Date.now();lastStatus=event.status;
   await writeFile(new URL('vision-install.json',runtime),JSON.stringify({model:name,status:event.status,progress,updatedAt:Date.now()}));
  }
 }
}
console.log(`Modele pret : ${name}`);
