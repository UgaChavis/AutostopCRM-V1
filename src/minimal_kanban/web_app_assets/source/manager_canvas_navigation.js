function fit(animate=false) {
  if(wideGraph&&cleanView())return wideFit(animate===true);
  if (!diagram) return;
  const box = $('viewport').getBoundingClientRect(), points = [];
  for (const node of displayGraph().elements) points.push({x:node.x,y:node.y},{x:node.x+node.width,y:node.y+node.height});
  for (const edge of displayGraph().relations) {
    for (const [a,b] of routeSegments(edge.path)) points.push(a,b);
    points.push({x:edge.label_x-70,y:edge.label_y-18},{x:edge.label_x+70,y:edge.label_y+18});
  }
  if (!points.length) points.push({x:0,y:0},{x:displayGraph().canvas.width,y:displayGraph().canvas.height});
  let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
  for (const point of points) {
    minX=Math.min(minX,point.x); minY=Math.min(minY,point.y);
    maxX=Math.max(maxX,point.x); maxY=Math.max(maxY,point.y);
  }
  minX=Math.max(0,minX-36); minY=Math.max(0,minY-36);
  maxX=Math.min(displayGraph().canvas.width,maxX+36); maxY=Math.min(displayGraph().canvas.height,maxY+36);
  const branch = qwenAnchor();
  if (branch) {
    minY = Math.min(minY, branch.y - 24);
    maxX = Math.max(maxX, branch.x + qCard.width * 2 + qCard.gap + 16);
  }
  const width=Math.max(1,maxX-minX),height=Math.max(1,maxY-minY),clean=document.body.classList.contains('clean');
  const top=clean?Math.max(0,$('modeToggle').getBoundingClientRect().bottom-box.top+8):0;
  const bottom=clean?Math.max(0,box.bottom-$('mapNavigation').getBoundingClientRect().top+8,box.bottom-$('mapTools').getBoundingClientRect().top+8):0;
  const availableHeight=Math.max(1,box.height-top-bottom);
  scale=Math.min(Math.max(1,box.width-42)/width,Math.max(1,availableHeight-42)/height,2.2);
  offsetX=(box.width-width*scale)/2-minX*scale;
  offsetY=top+(availableHeight-height*scale)/2-minY*scale;
  transform();
}

function updateCanvasNavigation() {
  const busy = !diagram || Boolean(gesture || pan);
  const label = `${Math.round(scale * 100)}%`;
  if ($('mapScale').textContent !== label) $('mapScale').textContent = label;
  $('mapZoomOut').toggleAttribute('disabled',busy||scale<=.12);
  $('mapZoomIn').toggleAttribute('disabled',busy||scale>=4);
  $('mapFit').toggleAttribute('disabled',busy);
}

function zoomCanvas(factor, x, y, continuous=false) {
  if (!diagram || gesture || pan) return;
  if (factor <= 1 && scale <= .12) return;
  stopCamera();
  previousCamera=null;
  x ??= $('viewport').clientWidth/2;
  y ??= $('viewport').clientHeight/2;
  const next = Math.min(4, Math.max(.12, scale * factor));
  offsetX = x - (x - offsetX) * next / scale;
  offsetY = y - (y - offsetY) * next / scale;
  scale = next;
  transform(continuous);
}

function showCanvasLoadError(error) {
  const auth = [401, 403].includes(error.status);
  $('canvasLoadMessage').textContent = auth
    ? 'Войдите в CRM, затем откройте конструктор.'
    : `Не удалось загрузить схему. ${error.message || 'Повторите загрузку.'}`;
  $('canvasLoadRetry').hidden = auth;
  $('canvasLogin').hidden = !auth;
  $('canvasLoadError').hidden = false;
}

function clearCanvasLoadError() {
  $('canvasLoadError').hidden = true;
  $('canvasLoadRetry').disabled = false;
}

$('canvasLoadRetry').addEventListener('click', async () => {
  $('canvasLoadRetry').disabled = true;
  try { await load(!diagram); } finally { $('canvasLoadRetry').disabled = false; }
});

function finishPan(event, suppressClick = false) {
  if (!pan || pan.id !== event.pointerId) return;
  const active = pan;
  pan = null;
  cancelAnimationFrame(active.frame);
  if(active.moved){transform();rememberView()}
  $('diagram').classList.remove('dragging');
  updateCanvasNavigation();
  if (suppressClick && active.moved) {
    ignoreNextClick = true;
    setTimeout(() => { ignoreNextClick = false; }, 100);
  }
  if ($('diagram').hasPointerCapture(active.id)) $('diagram').releasePointerCapture(active.id);
}

let wheelFrame=0,wheelDelta=0,wheelX,wheelY;
$('viewport').addEventListener('wheel', event => {
  event.preventDefault();
  if (gesture || pan) return;
  // The clean map fills the viewport. Reading its transformed bounds after
  // each wheel event forces synchronous layout of all SVG labels.
  const rect=cleanView()?null:$('viewport').getBoundingClientRect();
  const x=event.clientX-(rect?.left||0),y=event.clientY-(rect?.top||0);
  if(!desktopMedia.matches||!cleanView())return zoomCanvas(Math.exp(-event.deltaY*.0015),x,y);
  wheelDelta+=event.deltaY;wheelX=x;wheelY=y;
  if(!wheelFrame)wheelFrame=requestAnimationFrame(()=>{
    wheelFrame=0;
    if(cleanView())zoomCanvas(Math.exp(-wheelDelta*.0015),wheelX,wheelY,true);
    wheelDelta=0;
  });
}, {passive: false});

$('diagram').addEventListener('pointerdown', event => {
  if (event.button !== 0 || gesture || pan || event.target.closest('[data-id],[data-action],.bundle')) return;
  stopCamera();
  pan = {id: event.pointerId, x: event.clientX, y: event.clientY, ox: offsetX, oy: offsetY, moved: false};
  updateCanvasNavigation();
  $('diagram').setPointerCapture(event.pointerId);
});
$('diagram').addEventListener('pointermove', event => {
  if (!pan || pan.id !== event.pointerId) return;
  if (!(event.buttons & 1)) { finishPan(event); return; }
  const dx = event.clientX - pan.x, dy = event.clientY - pan.y;
  if (Math.abs(dx) + Math.abs(dy) > 4) pan.moved = true;
  if (pan.moved) {
    previousCamera=null;
    offsetX = pan.ox + dx;
    offsetY = pan.oy + dy;
    if(!panoramicMedia.matches||!cleanView()){
      $('diagram').classList.toggle('dragging',true);
      transform(true);
    }else if(!pan.frame){
      const active=pan;
      active.frame=requestAnimationFrame(()=>{
        active.frame=0;
        if(pan!==active)return;
        $('diagram').classList.toggle('dragging',true);
        transform(true);
      });
    }
  }
});
$('diagram').addEventListener('pointerup', event => finishPan(event, true));
$('diagram').addEventListener('pointercancel', event => finishPan(event));
$('diagram').addEventListener('lostpointercapture', event => finishPan(event));

function cancelGesture(event) {
  if (!gesture || gesture.pointerId !== event.pointerId) return;
  const active = gesture;
  gesture = null;
  clearTimeout(active.timer);
  previewSeq++;
  diagram = active.original;
  render();
  if ($('diagram').hasPointerCapture(active.pointerId)) $('diagram').releasePointerCapture(active.pointerId);
}
$('diagram').addEventListener('pointercancel', cancelGesture);
$('diagram').addEventListener('lostpointercapture', cancelGesture);

$('mapZoomOut').addEventListener('click', () => zoomCanvas(1 / 1.25));
$('mapZoomIn').addEventListener('click', () => zoomCanvas(1.25));
$('mapFit').addEventListener('click', () => { if (!gesture && !pan) fit(true); });
$('diagram').addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || gesture || pan) return;
  if (['+', '=', '-'].includes(event.key)) {
    event.preventDefault();
    zoomCanvas(event.key === '-' ? 1 / 1.25 : 1.25);
  } else if (['0', 'Home'].includes(event.key)) {
    event.preventDefault();
    fit();
  }
});

let lastWindow={w:innerWidth,h:innerHeight};
window.addEventListener('resize', () => {
  const previous=lastWindow;
  lastWindow={w:innerWidth,h:innerHeight};
  if(diagram&&standardMap&&cleanView()){
    const wasWide=Boolean(wideGraph);
    const shouldBeWide=wantsPanorama();
    if(wasWide!==shouldBeWide)render();
    if(shouldBeWide){
      if(inspected&&previousCamera)desktopPanelChanged();
      else if(wasWide&&Math.abs(scale-wideFitScale(previous.w,previous.h))>.002){
        stopCamera();
        offsetX+=(innerWidth-previous.w)/2;offsetY+=(innerHeight-previous.h)/2;
        transform();rememberView();
      }else fit();
      if(inspected&&!previousCamera)desktopPanelChanged();
      return;
    }
  }
  if (!diagram) return;
  const obj = (selection?.type === 'element' ? diagram.elements : diagram.relations).find(item => item.id === selection?.id);
  if (obj) focusItem(selection.type, obj); else fit();
});
// Fetch the graph and hydrate both local font subsets concurrently. The first
// read waits for the fonts before measuring labels or restoring the camera.
const mapFontsReady=Promise.allSettled(['650 20px Inter','550 16px Inter','600 14px "JetBrains Mono"']
  .map(font=>document.fonts.load(font,'Агент Codex 12'))).then(()=>labelWidths.clear());
load(true).then(()=>refreshQwen());
