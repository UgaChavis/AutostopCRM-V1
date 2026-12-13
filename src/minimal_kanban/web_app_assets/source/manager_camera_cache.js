// An in-memory copy of the current SVG lets a large desktop pan and zoom without
// repeatedly rasterizing text. The original SVG remains the input and focus target.
const cameraPreview=(()=>{
  const layer=$('cameraLayer'),canvas=document.createElement('canvas');
  canvas.id='dragPreview';
  canvas.setAttribute('aria-hidden','true');
  canvas.hidden=true;
  layer.append(canvas);
  let epoch=0,timer,ready=false,source=null;
  function clear(){
    epoch++;
    clearTimeout(timer);
    ready=false;
    canvas.hidden=true;
    layer.classList.remove('previewing');
    if(source){URL.revokeObjectURL(source);source=null}
  }
  function schedule(){
    clear();
    if(!panoramicMedia.matches||!cleanView()||!viewBounds||document.hidden||diagramSession!==sessionIdentity()){
      canvas.width=canvas.height=0;
      return;
    }
    const ticket=epoch;
    timer=setTimeout(()=>capture(ticket),120);
  }
  function capture(ticket){
    if(ticket!==epoch||!viewBounds||!$('stage')||document.hidden)return;
    const {x,y,width,height}=viewBounds;
    // Bound memory even for custom diagrams with a very large coordinate space.
    const ratio=Math.min(1.3,5200/width,3200/height,Math.sqrt(7400000/(width*height)));
    if(!(ratio>=.65))return;
    const w=Math.ceil(width*ratio),h=Math.ceil(height*ratio);
    const svg=S('svg',{width:w,height:h,viewBox:[x,y,width,height].join(' '),preserveAspectRatio:'none'});
    const style=S('style');
    style.textContent=[...document.querySelectorAll('head style')].map(el=>el.textContent).join('\n')
      .replaceAll('body.clean','.clean')+'\n*{transition:none!important;animation:none!important}';
    const wrap=S('g',{class:wideGraph?'clean panoramic':'clean',style:'font:14px "Segoe UI",Arial,sans-serif'});
    const graph=S('g',{id:'diagram',class:$('diagram').getAttribute('class')||'','data-detail':level()});
    const stage=$('stage').cloneNode(true);
    stage.removeAttribute('transform');
    stage.classList.remove('spotlight');
    stage.querySelectorAll('.flow-neighbor,.nearby').forEach(n=>n.classList.remove('flow-neighbor','nearby'));
    graph.append($('diagram').querySelector('defs').cloneNode(true),stage);
    wrap.append(graph);svg.append(style,wrap);
    const blob=new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml;charset=utf-8'});
    const img=new Image();
    source=URL.createObjectURL(blob);
    img.onload=()=>{
      if(ticket!==epoch)return;
      URL.revokeObjectURL(source);source=null;
      if(diagramSession!==sessionIdentity())return;
      canvas.width=w;canvas.height=h;
      const ctx=canvas.getContext('2d');
      if(!ctx)return;
      // Bake the same grid into the moving layer so the browser never has
      // to resample a full-screen radial gradient during a gesture.
      if($('viewport').classList.contains('grid-plane')){
        const step=32*2**Math.round(Math.log2(1/scale));
        ctx.fillStyle='#5d8bb648';
        for(let i=Math.ceil(x/step)*step;i<x+width;i+=step)
          for(let j=Math.ceil(y/step)*step;j<y+height;j+=step)
            ctx.fillRect((i-x)*ratio-1,(j-y)*ratio-1,2,2);
      }
      ctx.drawImage(img,0,0,w,h);
      ready=true;
    };
    img.onerror=()=>{if(ticket===epoch)clear()};
    img.src=source;
  }
  function show(base){
    if(!ready||!viewBounds||diagramSession!==sessionIdentity())return;
    if(!canvas.hidden)return;
    const {x,y,width,height}=viewBounds;
    Object.assign(canvas.style,{left:(base.x+x*base.k)+'px',top:(base.y+y*base.k)+'px',
      width:width*base.k+'px',height:height*base.k+'px'});
    canvas.hidden=false;
    layer.classList.add('previewing');
  }
  function hide(){
    if(!canvas.hidden){canvas.hidden=true;layer.classList.remove('previewing')}
  }
  window.addEventListener('storage',e=>{if(!e.key||e.key==='kanban-operator-session')clear()});
  document.addEventListener('visibilitychange',schedule);
  return {schedule,show,hide};
})();
