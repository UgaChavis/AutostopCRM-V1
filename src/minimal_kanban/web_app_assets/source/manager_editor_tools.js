// Desktop-only editor hints. Icons supplement the native button labels.
const editorSymbols={
  module:'M3 4H21V20H3Z M8 12H16 M12 8V16',
  item:'M12 4H3V20H21V14 M15 4H21V10H15Z M8 9V14H13',
  compact:'M3 7H21V17H3Z M9 12H15 M12 9V15',
  relation:'M2 3H8V9H2Z M16 15H22V21H16Z M8 6H12V18H16',
  multiMap:'M4 8V4H8 M16 4H20V8 M20 16V20H16 M8 20H4V16 M8 8H16V16H8Z',
  fit:'M3 9V4H9 M15 4H21V9 M21 15V20H15 M9 20H3V15 M8 9H16V15H8Z'
};
for(const button of document.querySelectorAll('.toolbar [data-create],#multiMap,#fit')){
  const icon=S('svg',{class:'editor-symbol',width:18,height:18,viewBox:'0 0 24 24','aria-hidden':true});
  icon.append(S('path',{d:editorSymbols[button.dataset.create||button.id],'stroke-width':1.7}));
  button.title ||= button.textContent;
  button.prepend(icon);
}
function syncEditorGrid(){
  const canvas=$('viewport');
  if(document.body.classList.contains('clean'))return;
  const show=desktopMedia.matches&&$('snapMap').checked;
  canvas.classList.toggle('snap-grid',show);
  if(!show)return;
  // The dot occupies the centre of the tile. Thin out the grid when zoomed out.
  const step=10*scale*Math.max(1,Math.ceil(1/scale));
  canvas.style.setProperty('--snap-step',step+'px');
  canvas.style.setProperty('--snap-origin',(offsetX-step/2)+'px '+(offsetY-step/2)+'px');
}
$('snapMap').addEventListener('change',syncEditorGrid);

// Property navigation remains scrollable so keyboard focus and validation reach every field.
const panelScroll=$('panel').querySelector('.panel-scroll');
let editorSections=[];
function highlightSection(index){
  [...$('propertyTabs').children].forEach((button,i)=>{
    if(i===index)button.setAttribute('aria-current','location');else button.removeAttribute('aria-current');
  });
}
function configureSections(){
  $('propertyTabs').hidden=!selection;
  $('propertyTabs').replaceChildren();
  $('canonicalInstruction').open=false;
  $('canonicalText').replaceChildren();
  $('relatedList').replaceChildren();
  editorSections=[];
  if(!selection)return;
  const element=selection.type==='element';
  const labels=element?['Основное','Инструкции','Оформление','Связи','Состояние','Геометрия']:['Основное','Описание','Геометрия','Подпись'];
  editorSections=Array.from($(element?'nodeFields':'edgeFields').querySelectorAll('h3'));
  editorSections.forEach((section,index)=>{
    const tab=textElement('button',labels[index]);
    tab.type='button';
    tab.onclick=()=>{
      panelScroll.scrollTop+=section.getBoundingClientRect().top-panelScroll.getBoundingClientRect().top-10;
      if(element&&index===1)$('canonicalInstruction').open=true;
      highlightSection(index);
    };
    $('propertyTabs').append(tab);
  });
  highlightSection(0);
  if(!element)return;
  const id=selection.id;
  for(const edge of diagram.relations.filter(edge=>edge.from===id||edge.to===id)){
    const button=textElement('button',[edge.id,edge.from+' / '+edge.to,edge.label].filter(Boolean).join(' · '));
    button.type='button';
    button.onclick=()=>{if(select('relation',edge.id,edge))focusItem('relation',edge)};
    $('relatedList').append(button);
  }
  if(!$('relatedList').children.length)$('relatedList').textContent='У модуля нет связей.';
}
panelScroll.addEventListener('scroll',()=>{
  const top=panelScroll.getBoundingClientRect().top+18;
  const index=editorSections.findLastIndex(section=>section.getBoundingClientRect().top<=top);
  highlightSection(Math.max(0,index));
});
$('canonicalInstruction').addEventListener('toggle',async()=>{
  const id=selection?.id,intent=editorIntent,session=sessionIdentity();
  if(!$('canonicalInstruction').open||selection?.type!=='element')return;
  const valid=()=>intent===editorIntent&&session===sessionIdentity()&&$('canonicalInstruction').open;
  const output=$('canonicalText');
  if(draft||!moduleDocumentRef(id)){output.textContent='Для этой карточки нет инструкции в каталоге.';return}
  output.textContent='Загрузка…';
  try{
    const bundle=await catalogBundle();
    if(valid())output.textContent=bundle.project_instructions?.[id]||bundle.modules.find(item=>item.element_id===id)?.instruction_text||'В каталоге нет инструкции для этой карточки.';
  }catch(error){if(valid())output.textContent='Не удалось прочитать инструкцию. Закройте раздел и откройте его снова.'}
});
for(const [name,path] of Object.entries(icons)){
  const button=textElement('button','');
  button.title=name;
  button.type='button';
  button.dataset.icon=name;
  button.setAttribute('aria-label','Иконка '+name);
  const svg=S('svg',{viewBox:'0 0 28 28',width:23,height:23});
  svg.append(S('path',{d:path,stroke:'currentColor','stroke-width':1.8,fill:'none'}));
  button.append(svg);
  button.onclick=()=>{E.icon.value=name;E.icon.dispatchEvent(new Event('input',{bubbles:true}))};
  $('editorIcons').append(button);
}

// Keep only the portable structure. Sessions, commissioning marks and receipts never enter undo.
function portableMap(graph){
  const {schema_version,canvas,elements,relations}=graph;
  return structuredClone({schema_version,canvas,elements,relations});
}
let mapHistory=[],mapFuture=[],recordedVersion=null,historySession='',historyGeneration=0,copiedMap=null;
const selectedNodes=new Set();
let batchPreview=null,batchSequence=0,batchHint='',batchPending=false;
function resetMapTools(){
  historyGeneration++;mapHistory=[];mapFuture=[];recordedVersion=null;copiedMap=null;
  selectedNodes.clear();
  $('editMenu').hidden=true;
  $('multiMap').setAttribute('aria-pressed','false');
  invalidateBatch();
}
function rememberMapChange(attempt){
  const revision=attempt.receipt.version;
  if(diagram.version!==revision||revision!==attempt.body.expected_version+1||attempt.historyGeneration!==historyGeneration){
    resetMapTools();return;
  }
  if(attempt.historyAction==='undo')mapFuture.push(mapHistory.pop());
  else if(attempt.historyAction==='redo')mapHistory.push(mapFuture.pop());
  else{
    mapHistory.push({before:attempt.before,after:portableMap(diagram)});
    if(mapHistory.length>50)mapHistory.shift();
    mapFuture=[];
  }
  recordedVersion=revision;
  selectedNodes.clear();
  invalidateBatch();
}
function canBatch(){
  return editorAllowed()&&!editorMutationBusy()&&!editorHasDraft()&&!gesture&&!pan&&!document.body.classList.contains('clean');
}
function refreshMapTools(){
  const token=sessionIdentity();
  if(token!==historySession||!editorAllowed()||
     (!editorMutationBusy()&&recordedVersion!==null&&diagram?.version!==recordedVersion)){
    resetMapTools();
    historySession=token;
  }
  if(diagram&&recordedVersion===null&&editorAllowed())recordedVersion=diagram.version;
  $('editActions').hidden=!editorAllowed();
  const locked=!canBatch();
  $('undoMap').disabled=locked||batchPending||!mapHistory.length;
  $('redoMap').disabled=locked||batchPending||!mapFuture.length;
  $('multiMap').disabled=locked;
  for(const button of $('editorIcons').children){
    button.disabled=E.icon.disabled;
    button.setAttribute('aria-pressed',String(button.dataset.icon===E.icon.value));
  }
  paintBatch();
}
function invalidateBatch(){
  batchPreview=null;batchSequence++;batchPending=false;batchHint='';
  $('batchOverlay')?.remove();
}
function clearBatch(){
  $('editMenu').hidden=true;
  invalidateBatch();selectedNodes.clear();$('multiMap').setAttribute('aria-pressed','false');paintBatch();
}
function paintBatch(){
  const ids=selectedNodes;
  for(const group of $('diagram').querySelectorAll('.node[data-id]'))group.classList.toggle('batch-selected',ids.has(group.dataset.id));
  const multi=$('multiMap').getAttribute('aria-pressed')==='true';
  $('groupBar').hidden=!editorAllowed()||!(ids.size||batchHint||multi);
  $('batchHint').textContent=batchHint||(ids.size?'Выбрано модулей · '+ids.size:'Выберите модули щелчком или рамкой');
  const locked=!canBatch()||batchPending;
  $('alignMap').disabled=locked||ids.size<2;
  $('duplicateMap').disabled=locked||!ids.size;
  $('applyBatch').hidden=!batchPreview;
  $('applyBatch').disabled=locked;
  $('cancelBatch').textContent=batchPreview||batchPending?'Отмена':'Снять выделение';
  if(batchPreview&&!$('batchOverlay'))showBatchOverlay(batchPreview);
}
$('diagram').addEventListener('maprender',paintBatch);
$('modeToggle').addEventListener('click',()=>{clearBatch();refreshMapTools()});
$('multiMap').onclick=()=>{
  const enabled=$('multiMap').getAttribute('aria-pressed')!=='true';
  clearBatch();$('multiMap').setAttribute('aria-pressed',String(enabled));paintBatch();
  $('diagram').focus({preventScroll:true});
};
$('cancelBatch').onclick=()=>{clearBatch();refreshMapTools()};
function showBatchOverlay(graph){
  const overlay=S('g',{id:'batchOverlay'});
  const original=new Map(diagram.elements.map(node=>[node.id,node]));
  const routes=new Map(diagram.relations.map(edge=>[edge.id,edge.path]));
  for(const edge of graph.relations){
    if(edge.path!==routes.get(edge.id))overlay.append(S('path',{d:edge.path,stroke:'#82f0c8','stroke-width':2,'stroke-dasharray':'6 4',fill:'none'}));
  }
  for(const node of graph.elements){
    if(editorEqual(original.get(node.id),node))continue;
    const {x,y,width,height}=node;
    overlay.append(S('rect',{x,y,width,height,rx:6,class:'target'}),S('text',{x:x+6,y:y+19,fill:'#fff','font-size':13},node.id));
  }
  $('stage')?.append(overlay);
}
async function previewBatch(graph,label,historyAction=null){
  if(!canBatch())return;
  invalidateBatch();
  const sequence=batchSequence,version=diagram.version,session=sessionIdentity();
  const valid=()=>sequence===batchSequence&&session===sessionIdentity()&&version===diagram.version&&editorAllowed();
  batchPending=true;batchHint='Проверяем геометрию…';refreshMapTools();
  try{
    const result=await api('/api/manager_structure/apply',{
      operation:'replace',diagram:graph,...(!historyAction&&{layout_batch:true}),
      preview:true,expected_version:version,idempotency_key:crypto.randomUUID()
    });
    if(!valid())return;
    if(!result.preview||result.version!==version||!result.diagram)throw new Error('Не удалось подтвердить версию схемы.');
    const proposed=portableMap(result.diagram);
    if(historyAction){
      if(!editorEqual(graph,proposed))throw new Error('История не совпадает с проверенной картой.');
      await mutate({operation:'replace',diagram:proposed},historyAction);
      return;
    }
    if(editorEqual(proposed,portableMap(diagram)))throw new Error('Положение не изменилось.');
    batchPreview=proposed;
    batchHint=label+' · Предпросмотр';
  }catch(error){
    if(!valid())return;
    batchHint=error.message;
    if([401,403].includes(error.status))invalidateEditorAccess();
    if(error.status===409)pollDiagram();
  }finally{
    if(sequence===batchSequence){batchPending=false;refreshMapTools()}
  }
}
$('applyBatch').onclick=async()=>{
  if(!canBatch()||!batchPreview||recordedVersion!==diagram.version)return;
  const graph=batchPreview;
  invalidateBatch();
  if(!await mutate({operation:'replace',diagram:graph})&&editorAllowed()){
    batchHint=$('message').textContent;paintBatch();
  }
};
function useHistory(redo){
  const entry=(redo?mapFuture:mapHistory).at(-1);
  if(!entry||!canBatch()||batchPending||recordedVersion!==diagram.version)return;
  previewBatch(redo?entry.after:entry.before,'История',redo?'redo':'undo');
}
$('undoMap').onclick=()=>useHistory(false);
$('redoMap').onclick=()=>useHistory(true);

function withChildren(ids,graph=diagram){
  return graph.elements.filter(node=>ids.has(node.id)||ids.has(node.parent));
}
function selectedSet(){
  return selectedNodes.size?selectedNodes:new Set(selection?.type==='element'?[selection.id]:[]);
}
function copySelection(){
  const nodes=withChildren(selectedSet());
  if(!nodes.length)return;
  const ids=new Set(nodes.map(node=>node.id));
  copiedMap=structuredClone({
    elements:nodes,
    relations:diagram.relations.filter(edge=>ids.has(edge.from)&&ids.has(edge.to))
  });
}
function bounds(nodes){
  return {left:Math.min(...nodes.map(n=>n.x)),top:Math.min(...nodes.map(n=>n.y)),
    right:Math.max(...nodes.map(n=>n.x+n.width)),bottom:Math.max(...nodes.map(n=>n.y+n.height))};
}
function shiftedPath(path,dx,dy){
  let command='',coord=0;
  return path.replace(/[MLHVQC]|[-+]?(?:\d*\.\d+|\d+\.?\d*)/g,part=>{
    if(/[MLHVQC]/.test(part)){command=part;coord=0;return part}
    const horizontal=command==='H'||(command!=='V'&&coord++%2===0);
    return ' '+Number((Number(part)+(horizontal?dx:dy)).toFixed(5));
  });
}
function pasteSelection(point){
  if(!copiedMap||!canBatch())return;
  invalidateBatch();
  const graph=portableMap(diagram),box=bounds(copiedMap.elements);
  const ids=new Set([...graph.elements,...graph.relations].map(item=>item.id));
  let counter=1;
  function allocate(prefix){
    while(ids.has(prefix+counter))counter++;
    const id=prefix+counter++;ids.add(id);return id;
  }
  const mapping=new Map(copiedMap.elements.map(node=>[node.id,allocate('Copy')]));
  const width=box.right-box.left,height=box.bottom-box.top;
  const free=(x,y)=>x>=0&&y>=0&&x+width<=graph.canvas.width&&y+height<=graph.canvas.height&&
    graph.elements.every(n=>x>=n.x+n.width+12||x+width+12<=n.x||y>=n.y+n.height+12||y+height+12<=n.y);
  let destination=point;
  if(!destination){
    const candidates=[{x:box.right+40,y:box.top},{x:box.left,y:box.bottom+40},
      ...graph.elements.flatMap(n=>[{x:n.x+n.width+40,y:n.y},{x:n.x,y:n.y+n.height+40}])];
    destination=candidates.find(p=>free(p.x,p.y));
  }
  if(!destination){batchHint='Нет свободного места. Расширьте поле или выберите место вставки.';paintBatch();return}
  const dx=Math.round(destination.x-box.left),dy=Math.round(destination.y-box.top);
  for(const node of copiedMap.elements){
    const {indicator,indicator_mode,indicator_state,...copy}=node;
    graph.elements.push({...copy,id:mapping.get(node.id),parent:mapping.get(node.parent)||null,x:node.x+dx,y:node.y+dy});
  }
  for(const edge of copiedMap.relations){
    graph.relations.push({...edge,id:allocate('CopyLink'),from:mapping.get(edge.from),to:mapping.get(edge.to),
      path:shiftedPath(edge.path,dx,dy),label_x:edge.label_x+dx,label_y:edge.label_y+dy});
  }
  previewBatch(graph,'Копии · '+mapping.size);
}
function duplicateSelection(){copySelection();pasteSelection()}
$('duplicateMap').onclick=duplicateSelection;
function applyShifts(shifts,label){
  const graph=portableMap(diagram);
  for(const node of graph.elements){
    const shift=shifts.get(node.parent)||shifts.get(node.id);
    if(shift){node.x+=shift.x;node.y+=shift.y}
  }
  previewBatch(graph,label);
}
function translateBatch(dx,dy){
  const ids=selectedSet();
  if(ids.size&&(dx||dy))applyShifts(new Map([...ids].map(id=>[id,{x:dx,y:dy}])),'Перемещение');
}
function alignBatch(action){
  const nodes=diagram.elements.filter(n=>selectedNodes.has(n.id)&&!selectedNodes.has(n.parent));
  const box=bounds(nodes),vertical=['top','bottom','centerY','spaceY'].includes(action);
  const axis=vertical?'y':'x',size=vertical?'height':'width';
  const start=vertical?box.top:box.left,end=vertical?box.bottom:box.right;
  const spacing=action.startsWith('space'),shifts=new Map();
  if(nodes.length<(spacing?3:2)){
    invalidateBatch();batchHint=spacing?'Выберите минимум три независимых модуля.':'Нужны два независимых модуля.';paintBatch();return;
  }
  const gap=(end-start-nodes.reduce((sum,node)=>sum+node[size],0))/(nodes.length-1);
  let cursor=start;
  for(const node of nodes.sort((a,b)=>a[axis]-b[axis])){
    const target=spacing?cursor:action.startsWith('center')?(start+end-node[size])/2:
      ['top','left'].includes(action)?start:end-node[size];
    shifts.set(node.id,{x:0,y:0,[axis]:target-node[axis]});
    cursor+=gap+node[size];
  }
  applyShifts(shifts,'Выравнивание');
}
$('alignMap').onchange=event=>{alignBatch(event.target.value);event.target.value=''};
function snapped(value){return $('snapMap').checked?Math.round(value/10)*10:Math.round(value)}
function toggleSelected(id){
  invalidateBatch();
  if(selectedNodes.has(id))selectedNodes.delete(id);else selectedNodes.add(id);
  refreshMapTools();
}
let menuPoint=null,menuNode=null;
$('diagram').addEventListener('contextmenu',event=>{
  if(!canBatch())return;
  event.preventDefault();
  menuNode=event.target.closest('.node')?.dataset.id;
  menuPoint=canvasPoint(event);
  const menu=$('editMenu');
  for(const button of menu.children){
    button.hidden=button.dataset.edit==='paste'?!!menuNode||!copiedMap:!menuNode;
    if(button.dataset.edit==='select')button.textContent=selectedNodes.has(menuNode)?'Убрать из выделения':'Добавить к выделению';
  }
  if(!menuNode&&!copiedMap)return;
  menu.hidden=false;
  menu.style.left=Math.min(event.clientX,innerWidth-menu.offsetWidth-6)+'px';
  menu.style.top=Math.min(event.clientY,innerHeight-menu.offsetHeight-6)+'px';
});
document.addEventListener('pointerdown',event=>{if(!$('editMenu').contains(event.target))$('editMenu').hidden=true},true);
$('editMenu').onclick=event=>{
  $('editMenu').hidden=true;
  if(!canBatch())return;
  const action=event.target.dataset.edit;
  if(action==='paste'){pasteSelection(menuPoint);return}
  if(action==='select'){toggleSelected(menuNode);return}
  if(action==='open'){select('element',menuNode,diagram.elements.find(n=>n.id===menuNode));return}
  if(!selectedNodes.has(menuNode)){selectedNodes.clear();toggleSelected(menuNode)}
  if(action==='copy'){copySelection();batchHint='Скопировано · '+selectedNodes.size;paintBatch()}
  if(action==='duplicate')duplicateSelection();
};
document.addEventListener('keydown',event=>{
  if(!canBatch()||event.target.closest('input,textarea,select,[contenteditable],dialog')||event.altKey)return;
  if(event.key==='Escape'){$('editMenu').hidden=true;clearBatch();return}
  if(event.ctrlKey||event.metaKey){
    if(event.code==='KeyZ'){event.preventDefault();useHistory(event.shiftKey)}
    if(window.getSelection()?.toString())return;
    if(event.code==='KeyC'&&selectedSet().size){event.preventDefault();copySelection()}
    if(event.code==='KeyV'&&copiedMap){event.preventDefault();pasteSelection()}
    if(event.code==='KeyD'&&selectedSet().size){event.preventDefault();duplicateSelection()}
    return;
  }
  const steps={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
  if(!Object.hasOwn(steps,event.key)||!selectedSet().size||event.target.closest('button'))return;
  event.preventDefault();
  const [x,y]=steps[event.key],step=event.shiftKey||$('snapMap').checked?10:1;
  const first=[...selectedSet()][0],before=diagram.elements.find(n=>n.id===first),after=batchPreview?.elements.find(n=>n.id===first);
  if(before)translateBatch((after?after.x-before.x:0)+x*step,(after?after.y-before.y:0)+y*step);
});

// The captured drag reuses the canvas cancellation path. The map remains unchanged until readback.
function beginGroupGesture(event,node){
  const adding=event.shiftKey||event.ctrlKey||event.metaKey||$('multiMap').getAttribute('aria-pressed')==='true';
  if(!adding&&(!node||!selectedNodes.has(node.dataset.id)))return false;
  if(!canBatch())return false;
  event.preventDefault();
  invalidateBatch();
  const id=node?.dataset.id;
  gesture={kind:id?'group':'box',id,pointerId:event.pointerId,startX:event.clientX,startY:event.clientY,
    original:diagram,point:canvasPoint(event),adding,moved:false};
  $('diagram').focus({preventScroll:true});
  $('diagram').setPointerCapture(event.pointerId);
  if(id&&selectedNodes.has(id))gesture.nodes=withChildren(selectedNodes);
  return true;
}
function updateGroupGesture(event,dx,dy){
  const active=gesture;
  if(active.kind==='box'){
    const start=active.point,end=canvasPoint(event);
    active.box={x:Math.min(start.x,end.x),y:Math.min(start.y,end.y),width:Math.abs(start.x-end.x),height:Math.abs(start.y-end.y)};
    $('selectionBox')?.remove();
    $('stage').append(S('rect',{...active.box,id:'selectionBox',fill:'#6de8bd','fill-opacity':.15,stroke:'#95e9cc','pointer-events':'none'}));
  }else if(active.nodes){
    const anchor=active.nodes.find(n=>n.id===active.id);
    active.dx=snapped(anchor.x+dx)-anchor.x;
    active.dy=snapped(anchor.y+dy)-anchor.y;
    for(const node of active.nodes){
      viewNodes.get(node.id)?.setAttribute('transform',`translate(${node.x+active.dx} ${node.y+active.dy})`);
    }
    alignmentGuides({...anchor,x:anchor.x+active.dx,y:anchor.y+active.dy},active.nodes);
  }
}
function finishGroupGesture(active){
  if(active.kind==='box'){
    $('selectionBox')?.remove();
    if(active.box){
      const {x,y,width,height}=active.box;
      for(const n of diagram.elements){
        if(n.x>=x&&n.x+n.width<=x+width&&n.y>=y&&n.y+n.height<=y+height)selectedNodes.add(n.id);
      }
    }
    refreshMapTools();
  }else if(active.moved&&active.nodes){
    render();
    translateBatch(active.dx,active.dy);
  }else if(active.adding)toggleSelected(active.id);
  else refreshMapTools();
}
function alignmentGuides(node,excluded=[node],routed=false){
  const stage=$('stage');
  stage.querySelectorAll('.editor-guide').forEach(guide=>guide.remove());
  const excludedIds=new Set(excluded.map(item=>item.id));
  const other=diagram.elements.filter(item=>!excludedIds.has(item.id));
  if(desktopMedia.matches){
    if(!routed)dragWires(node,excluded);
    showDragMeasurements(node,other);
  }
  for(const [axis,size] of [['x','width'],['y','height']]){
    const vertical=axis==='x';
    for(const fraction of [0,.5,1]){
      const pos=node[axis]+node[size]*fraction;
      if(!other.some(n=>Math.abs(n[axis]+n[size]*fraction-pos)<2))continue;
      stage.append(S('line',{class:'editor-guide',x1:vertical?pos:0,y1:vertical?0:pos,
        x2:vertical?pos:diagram.canvas.width,y2:vertical?diagram.canvas.height:pos}));
      break;
    }
  }
}

// Wire feedback is provisional. Only the server preview determines the route
// used for saving. Geometry here never mutates the stored edge or its anchors.
function dragWires(node,excluded){
  const active=gesture,stage=$('stage');
  if(!active||!stage)return;
  if(active.stage!==stage){
    const moved=new Set(excluded.map(n=>n.id));
    active.stage=stage;
    active.initial=active.original.elements.find(n=>n.id===node.id);
    active.incident=[];
    for(const edge of active.original.relations){
      const start=moved.has(edge.from),end=moved.has(edge.to),g=viewEdges.get(edge.id);
      if(!g||(!start&&!end))continue;
      const segments=routeSegments(edge.path);
      if(!segments.length)continue;
      const points=[segments[0][0],...segments.map(pair=>pair[1])];
      g.classList.add('moving-wire');
      active.incident.push({start,end,points,path:edge.path,wire:g.querySelector('.wire')});
    }
  }
  stage.classList.toggle('measuring',active.incident.length>0);
  const base=active.initial,dx=node.x-base.x,dy=node.y-base.y;
  const movePort=p=>({x:node.x+(p.x-base.x)*node.width/base.width,
                     y:node.y+(p.y-base.y)*node.height/base.height});
  for(const {wire,path,points,start,end} of active.incident){
    if(start&&end){
      wire.setAttribute('d',shiftedPath(path,dx,dy));
      continue;
    }
    const coords=points.slice();
    const i=start?0:coords.length-1,j=start?1:i-1;
    const a=points[i],b=points[j],p=movePort(a);
    coords[i]=p;
    if(a.x===b.x||a.y===b.y){
      const elbow=a.x===b.x?{x:p.x,y:b.y}:{x:b.x,y:p.y};
      if(points.length>2)coords[j]=elbow;
      else{
        // Split a straight segment in the middle, so both terminals
        // keep their original approach while their ports are offset.
        const [first,last]=coords;
        const midX=(first.x+last.x)/2,midY=(first.y+last.y)/2;
        if(a.x===b.x)coords.splice(1,0,{x:first.x,y:midY},{x:last.x,y:midY});
        else coords.splice(1,0,{x:midX,y:first.y},{x:midX,y:last.y});
      }
    }
    wire.setAttribute('d','M'+coords.map(c=>c.x+' '+c.y).join(' L'));
  }
}
function showDragMeasurements(node,other){
  const stage=$('stage');
  $('dragMeasurements')?.remove();
  const hints=S('g',{id:'dragMeasurements','pointer-events':'none'});
  const label=(x,y,text,colour='#ffe2a0')=>{
    const chip=S('g',{transform:'translate('+x+' '+y+') scale('+(1/scale)+')'});
    const width=text.length*7.8+20;
    chip.append(S('rect',{x:-width/2,y:-12,width,height:24,rx:6,fill:'#182a39',stroke:colour,'stroke-opacity':.6}),
      S('text',{x:0,y:4,fill:colour,'font-size':12,'font-weight':600,'font-family':'monospace','text-anchor':'middle'},text));
    hints.append(chip);
  };
  const round=value=>Math.round(value*10)/10;
  for(const [axis,length,cross,span] of [['x','width','y','height'],['y','height','x','width']]){
    let nearest=null;
    for(const n of other){
      const low=Math.max(node[cross],n[cross]),high=Math.min(node[cross]+node[span],n[cross]+n[span]);
      if(high<=low)continue;
      const [left,right]=node[axis]<n[axis]?[node,n]:[n,node];
      const a=left[axis]+left[length],b=right[axis],gap=b-a;
      if(gap<=0||nearest&&nearest.gap<=gap)continue;
      nearest={a,b,gap,mid:(low+high)/2};
    }
    if(!nearest||nearest.gap*scale>460)continue;
    const {a,b,gap,mid}=nearest,vertical=axis==='y';
    const point=u=>vertical?[mid,u]:[u,mid];
    const [x1,y1]=point(a),[x2,y2]=point(b);
    hints.append(S('line',{x1,y1,x2,y2,stroke:'#ffdb86','vector-effect':'non-scaling-stroke'}));
    const [x,y]=point((a+b)/2);
    label(x,y,round(gap)+'');
  }
  const title=gesture?.kind==='resize'?round(node.width)+' × '+round(node.height):'X '+round(node.x)+'  Y '+round(node.y);
  const above=node.y*scale+offsetY>38;
  label(node.x+node.width/2,above?node.y-21/scale:node.y+node.height+21/scale,
    title+($('snapMap').checked?'  ·  Шаг 10':''),'#99f6da');
  stage.append(hints);
}
function markConnectionTarget(id,rejected=false){
  if(!desktopMedia.matches)return;
  const stage=$('stage');
  const node=viewNodes.get(id);
  const state=rejected||gesture.rejected?'link-rejected':gesture.validPreview?'link-target':'link-pending';
  if(node?.classList.contains(state))return;
  stage?.querySelectorAll('.link-target,.link-rejected,.link-pending').forEach(g=>g.classList.remove('link-target','link-rejected','link-pending'));
  $('previewPort')?.remove();
  if(!node)return;
  node.classList.add(state);
  if(state!=='link-target')return;
  // Only the accepted preview knows which side of the target receives the wire.
  const known=new Set(gesture.original.relations.map(e=>e.id));
  const edge=diagram.relations.find(e=>e.to===id&&
    (gesture.kind==='reconnect'?e.id===gesture.id:!known.has(e.id)));
  const end=routeSegments(edge?.path).at(-1)?.[1];
  if(!end)return;
  const ring=S('circle',{id:'previewPort',cx:end.x,cy:end.y,r:9/scale,fill:'none',
    stroke:'#8af8cc','stroke-width':2,'vector-effect':'non-scaling-stroke','pointer-events':'none'});
  stage.append(ring);
  if(!motionOff()&&!document.hidden)mapTween(ring,[{opacity:.25},{opacity:1}],{duration:180});
}
