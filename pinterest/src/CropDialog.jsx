import React from 'react';
import {Check} from 'lucide-react';
export default function CropDialog({originalPhoto,imageRef,rect,start,setRect,setStart,selectCrop,updateCrop,cropPoint,applyCrop}) {
  return <><span className="eyebrow">GARDEZ L’ESSENTIEL DANS L’IMAGE</span><h2 id="dialog-title">Recadrer la tenue.</h2><p>Cliquez sur deux coins opposés autour de la tenue. Gardez les chaussures dans le cadre si elles sont visibles.</p>
    <button type="button" className="crop-canvas" aria-label="Sélectionner la zone de la tenue" onClick={selectCrop} onMouseMove={event=>{if(start)updateCrop(cropPoint(event));}} onKeyDown={event=>{
      if(!event.key.startsWith('Arrow'))return;event.preventDefault();setStart(null);
      setRect(r=>{const d=.01;const next={...r};if(event.shiftKey){if(event.key==='ArrowRight')next.w=Math.min(1-r.x,r.w+d);if(event.key==='ArrowLeft')next.w=Math.max(.03,r.w-d);if(event.key==='ArrowDown')next.h=Math.min(1-r.y,r.h+d);if(event.key==='ArrowUp')next.h=Math.max(.03,r.h-d);}else{if(event.key==='ArrowRight')next.x=Math.min(1-r.w,r.x+d);if(event.key==='ArrowLeft')next.x=Math.max(0,r.x-d);if(event.key==='ArrowDown')next.y=Math.min(1-r.h,r.y+d);if(event.key==='ArrowUp')next.y=Math.max(0,r.y-d);}return next;});
    }}><img ref={imageRef} src={originalPhoto} alt="Photo originale à recadrer" draggable="false"/><span className="crop-selection" style={{left:`${rect.x*100}%`,top:`${rect.y*100}%`,width:`${rect.w*100}%`,height:`${rect.h*100}%`}}/></button>
    <p className="crop-instructions">{start?'Choisissez maintenant le coin opposé.':'Deux clics pour sélectionner la zone. Clavier : flèches pour déplacer, Maj + flèches pour redimensionner.'}</p>
    <div className="crop-actions"><button type="button" className="text-button" onClick={()=>{setRect({x:0,y:0,w:1,h:1});setStart(null);}}>Tout sélectionner</button><button type="button" className="primary" disabled={rect.w<.02||rect.h<.02||!!start} onClick={applyCrop}>Utiliser ce cadrage <Check size={17}/></button></div>
  </>;
}
