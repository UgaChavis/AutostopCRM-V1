// A read-only selection must never replace an unsaved editor draft.
let inspected=null;
const query=$('mapQuery'), matches=$('mapMatches'), inspector=$('mapInspector');
// Desktop sheets reserve camera space without changing the saved diagram.
function desktopInset(){
  if(!desktopMedia.matches||!cleanView())return 0;
  const dialog=$('toolDialog');
  if(dialog.open)return dialog.classList.contains('expanded')?0:dialog.offsetWidth+32;
  return inspector.hidden?0:inspector.offsetWidth+32;
}
let sheetInset=0;
function refreshSheet(){
  const next=desktopInset();
  if(sheetInset===next)return;
  sheetInset=next;
  document.body.style.setProperty('--sheet-inset',next+'px');
  desktopPanelChanged();
}
function sheetGrip(panel,name,minimum,maximum){
  const handle=textElement('span','','sheet-grip');
  handle.tabIndex=0;
  handle.setAttribute('role','separator');
  handle.setAttribute('aria-label',name);
  handle.setAttribute('aria-orientation','vertical');
  handle.setAttribute('aria-valuemin',minimum);
  handle.setAttribute('aria-valuemax',maximum);
  const apply=width=>{
    panel.style.setProperty('--sheet-width',Math.max(minimum,Math.min(width,maximum))+'px');
  };
  handle.onkeydown=e=>{
    if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
    e.preventDefault();
    e.stopPropagation();
    apply(e.key==='Home'?minimum:e.key==='End'?maximum:panel.offsetWidth+(e.key==='ArrowLeft'?20:-20));
  };
  handle.onpointerdown=e=>{
    if(e.button!==0)return;
    handle.setPointerCapture(e.pointerId);
  };
  handle.onpointermove=e=>{
    if(handle.hasPointerCapture(e.pointerId))apply(innerWidth-16-e.clientX);
  };
  handle.ondblclick=()=>panel.style.removeProperty('--sheet-width');
  if(panel===inspector)panel.prepend(handle);
  else $('closeToolDialog').after(handle);
  return handle;
}
const sheetObserver=new ResizeObserver(entries=>{
  for(const {target} of entries){
    const grip=target.querySelector('.sheet-grip');
    if(grip&&grip.offsetWidth)grip.setAttribute('aria-valuenow',target.offsetWidth);
  }
  refreshSheet();
});
sheetGrip($('toolDialog'),'Ширина инструкции',560,900);
sheetObserver.observe($('toolDialog'));
sheetObserver.observe(inspector);
desktopMedia.addEventListener('change',refreshSheet);
function setLegend(open){
  $('legendToggle').setAttribute('aria-expanded',String(open));
  $('mapLegend').hidden=!open;
}
function clearInspector(){
  inspected=null;expandedTrail=false;
  setLegend(false);
  query.value='';
  matches.hidden=true;
  matches.replaceChildren();
  refreshInspector();
}
function mapObjects(type){
  return type==='element'?diagram.elements:diagram.relations;
}
function itemButton(type,obj){
  const button=textElement('button',obj.id+' · '+(obj.title||obj.label||obj.from+' → '+obj.to),'result');
  button.addEventListener('click',()=>inspectItem(type,obj.id,true));
  return button;
}
function inspectItem(type,id,center=false){
  const obj=mapObjects(type).find(item=>item.id===id);
  if(!obj)return;
  setLegend(false);
  matches.hidden=true;
  query.value='';
  if(!inspected||inspected.id!==id)expandedTrail=false;
  inspected={type,id};
  visit(type,id);
  for(const key of type==='element'?[id]:[obj.from,obj.to]){
    const parent=byId.get(key)?.parent;
    if(parent)foldChoices.set(parent,false);
  }
  $('viewGroup').value=$('viewStatus').value='';
  if(type==='relation')$('viewLinks').checked=true;
  syncView(true);
  refreshInspector();
  if(center){
    focusItem(type,displayGraph()[type==='element'?'elements':'relations'].find(item=>item.id===id)||obj);rememberView();
    if(cleanView()&&innerWidth<650){offsetY-=innerHeight*.17;transform()}
    inspector.querySelector('button').focus({preventScroll:true});
  }
  if(type==='element')mapMotion.select();
}
function refreshInspector(){
  drawInspector();
  cameraPreview.schedule();
  refreshSheet();
  updateFlow();
}
// A hover preview never changes the inspector, camera or keyboard selection.
let previewNode=null;
function previewNeighbors(node){
  if(node===previewNode)return;
  previewNode=node;
  const stage=$('stage');
  stage?.querySelectorAll('.nearby').forEach(g=>g.classList.remove('nearby'));
  stage?.classList.toggle('spotlight',Boolean(node));
  if(!node||!stage)return;
  const id=node.dataset.id;
  node.classList.add('nearby');
  for(const edge of displayGraph().relations){
    if(edge.from!==id&&edge.to!==id)continue;
    viewEdges.get(edge.id)?.classList.add('nearby');
    for(const key of [edge.from,edge.to]){
      viewNodes.get(key)?.classList.add('nearby');
      viewNodes.get(byId.get(key)?.parent)?.classList.add('nearby');
    }
  }
  // The model branch is one relay. Keep the entire path legible from either end.
  if(['A2','Q1','Q2'].includes(id))for(const key of ['A2','Q1','Q2']){
    stage.querySelector('.node[data-id="'+key+'"]')?.classList.add('nearby');
  }
}
$('diagram').addEventListener('pointerover',event=>{
  if(!inspected&&desktopMedia.matches&&cleanView()&&!pan)
    previewNeighbors(event.target.closest('.node'));
});
for(const event of ['pointerleave','pointerdown','maprender'])
  $('diagram').addEventListener(event,()=>previewNeighbors(null));
function drawInspector(){
  previewNeighbors(null);
  const stage=$('stage');
  stage?.querySelectorAll('.inspected,.related,.muted').forEach(g=>g.classList.remove('inspected','related','muted','incoming','outgoing'));
  $('innerFlow')?.remove();
  inspector.replaceChildren();
  inspector.hidden=true;
  if(!matches.hidden)searchMap();
  if(!inspected||!stage)return;
  const {type,id}=inspected, node=type==='element';
  const obj=mapObjects(type).find(item=>item.id===id);
  if(!obj){inspected=null;return}
  const edges=node?diagram.relations.filter(edge=>edge.from===id||edge.to===id):[obj];
  const neighbors=new Set(edges.flatMap(edge=>[edge.from,edge.to]));
  const seen=new Set(edges.map(e=>e.id));
  if(node&&expandedTrail){
    const incoming=new Set([id]),outgoing=new Set([id]);
    for(const [frontier,reverse] of [[incoming,true],[outgoing,false]]){
      for(const key of frontier){
        for(const edge of diagram.relations){
          const backwards=(edge.direction==='reverse')!==reverse;
          const [a,b]=backwards?[edge.to,edge.from]:[edge.from,edge.to];
          if(a!==key&&(!['both','none'].includes(edge.direction)||b!==key))continue;
          frontier.add(key===a?b:a);
          if(!seen.has(edge.id)){seen.add(edge.id);edges.push(edge)}
        }
      }
    }
    for(const key of [...incoming,...outgoing])neighbors.add(key);
  }
  for(const key of [...neighbors,id]){
    const parent=byId.get(key)?.parent;
    if(parent)neighbors.add(parent);
  }
  for(const g of stage.querySelectorAll('[data-type]')){
    const key=g.dataset.id;
    if(key===id&&g.dataset.type===type)g.classList.add('inspected');
    else if(g.dataset.type==='element'?neighbors.has(key):seen.has(key)){
      g.classList.add('related');
      const edge=edges.find(e=>e.id===key);
      if(edge&&['forward','reverse'].includes(edge.direction)&&[edge.from,edge.to].includes(id)){
        g.classList.add((edge.from===id)!==(edge.direction==='reverse')?'outgoing':'incoming');
      }
    }else g.classList.add('muted');
  }
  if(!node)traceInternal(displayGraph().relations.find(edge=>edge.id===id)||obj);
  const dismiss=textElement('button','×','dismiss');
  dismiss.setAttribute('aria-label','Снять выделение');
  dismiss.onclick=clearInspector;
  inspector.append(dismiss,textElement('small',node?'Модуль':'Связь','sheet-kicker'),
    textElement('strong',id+' · '+(obj.title||obj.label||'Связь'),'sheet-heading'));
  if(!node){
    const direction={reverse:'←',both:'↔',none:'—',forward:'→'}[obj.direction]||'→';
    inspector.append(textElement('p',[obj.from,direction,obj.to].join(' '),'sheet-route'));
    if(obj.protocol)inspector.append(textElement('strong',obj.protocol));
  }
  if(obj.description)inspector.append(textElement('p',obj.description));
  if(node&&modeFor(obj)!=='none'){
    const badge=textElement('span','','sheet-status');
    inspector.append(badge);
    updateSheetStatus(obj);
  }
  if(editorAllowed()&&!editorHasDraft()&&!editorMutationBusy()){
    const edit=textElement('button','Изменить свойства','sheet-edit');
    edit.onclick=()=>{
      if(!editorAllowed()||editorHasDraft()||editorMutationBusy())return;
      $('modeToggle').click();
      requestAnimationFrame(()=>{
        if(cleanView()||!editorAllowed()||editorHasDraft()||editorMutationBusy())return;
        const jump=$('jump');
        jump.value=type+':'+id;
        if(jump.value)jump.dispatchEvent(new Event('change'));
      });
    };
    inspector.append(edit);
  }
  if(node){
    const open=textElement('button','Открыть инструкцию','result');
    open.onclick=()=>openToolDialog(obj);
    inspector.append(open);
    const parent=families.has(id)?id:obj.parent;
    if(parent){
      const button=textElement('button','Структура '+parent+' · '+families.get(parent).length+' внутри','result section-link');
      button.onclick=()=>showGroup(parent);
      inspector.append(button);
    }
    const trail=textElement('button',expandedTrail?'Только прямые связи':'Вся цепочка связей','result');
    trail.onclick=()=>{expandedTrail=!expandedTrail;refreshInspector()};
    if(edges.length){
      inspector.append(trail,textElement('p','Связи · '+edges.length,'trail'));
      const sections=new Map();
      for(const edge of edges){
        const direction=!desktopMedia.matches?'':![edge.from,edge.to].includes(id)?'Дальше по цепочке':
          edge.direction==='both'?'Двусторонние':edge.direction==='none'?'Без направления':
          (edge.from===id)!==(edge.direction==='reverse')?'Исходящие':'Входящие';
        if(!sections.has(direction))sections.set(direction,[]);
        sections.get(direction).push(edge);
      }
      for(const [section,items] of sections){
        if(section)inspector.append(textElement('small',section+' · '+items.length,'sheet-kicker'));
        for(const edge of items){
          const button=itemButton('relation',edge);
          button.textContent=edge.id+' · '+edge.from+' '+directionSign(edge)+' '+edge.to+' · '+(edge.label||edge.protocol||'Связь');
          inspector.append(button);
        }
      }
    }
  }else{
    if(byId.get(obj.from)?.parent===byId.get(obj.to)?.parent&&byId.get(obj.from)?.parent){
      const group=textElement('button','Внутренние связи','section-link');
      group.onclick=()=>showGroup(byId.get(obj.from).parent);
      inspector.append(group);
    }
    const endpoints=desktopMedia.matches?[byId.get(obj.from),byId.get(obj.to)].filter(Boolean):
      diagram.elements.filter(item=>neighbors.has(item.id));
    for(const endpoint of endpoints)inspector.append(itemButton('element',endpoint));
  }
  inspector.hidden=false;
  const grip=sheetGrip(inspector,'Ширина свойств',420,520);
  if(desktopMedia.matches)grip.setAttribute('aria-valuenow',inspector.offsetWidth);
  inspector.scrollTop=0;
}
function updateSheetStatus(node){
  const badge=inspector.querySelector('.sheet-status');
  if(!badge||!node)return;
  const [tone,label]=lampStates[stateFor(node)]||lampStates.unknown;
  const source=modeFor(node)==='automation'?'Автоматизации CRM'+automationStamp:'Ручная отметка';
  const text=label+' · '+source;
  if(badge.textContent!==text){
    badge.textContent=text;
    badge.style.setProperty('--tone',tone);
  }
}
function searchMap(){
  const term=query.value.trim().toLowerCase();
  matches.replaceChildren();
  matches.hidden=!term||!diagram;
  if(matches.hidden)return;
  for(const type of ['element','relation']){
    for(const obj of mapObjects(type)){
      if(![obj.id,obj.title,obj.label,obj.description,obj.protocol].some(v=>v?.toLowerCase().includes(term)))continue;
      const button=itemButton(type,obj);
      if(obj.id.toLowerCase()===term)matches.prepend(button);else matches.append(button);
    }
  }
  const anchor=qwenAnchor();
  if(anchor){
    for(const group of document.querySelectorAll('#qBranch .node')){
      const label=group.getAttribute('aria-label');
      if(!label.toLowerCase().includes(term))continue;
      const button=textElement('button',label,'result');
      button.onclick=()=>{
        if(!qwenAnchor())return;
        clearInspector();
        $('viewGroup').value=$('viewStatus').value='';syncView(true);
        const {width,height}=group.querySelector('rect').getBBox();
        const dx=group.transform.baseVal.getItem(0).matrix.e;
        focusItem('element',{x:anchor.x+dx,y:anchor.y,width,height});
        group.focus();
        group.dispatchEvent(new MouseEvent('click'));
      };
      if(group.dataset.id.toLowerCase()===term)matches.prepend(button);else matches.append(button);
    }
  }
  if(!matches.childElementCount)matches.textContent='Совпадений нет';
}
query.addEventListener('input',()=>{
  setLegend(false);
  inspected=null;
  matches.hidden=true;
  refreshInspector();
  searchMap();
});
query.addEventListener('keydown',event=>{
  if(event.key==='Enter'||event.key==='ArrowDown'){
    event.preventDefault();
    const first=matches.querySelector('button');
    if(event.key==='Enter')first?.click();else first?.focus();
  }
});
$('legendToggle').onclick=()=>{
  const open=$('mapLegend').hidden;
  clearInspector();
  setLegend(open);
};
$('modeToggle').addEventListener('click',clearInspector);
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&!$('viewOptions').hidden){settingsOpen(false);$('viewSettings').focus();return}
  if(event.key==='Escape'&&document.body.classList.contains('clean')&&!document.querySelector('dialog[open]'))clearInspector();
});
