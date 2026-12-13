// A read-only selection must never replace an unsaved editor draft.
let inspected=null;
const query=$('mapQuery'), matches=$('mapMatches'), inspector=$('mapInspector');
function placeSheet(panel,target){
  previewNeighbors(null);
  const rect=(target?.querySelector(':scope > rect')||target)?.getBoundingClientRect();
  panel.dataset.side=rect&&(rect.left+rect.right)>innerWidth?'left':'right';
}
function sheetGrip(panel,name,minimum,maximum){
  const handle=textElement('span','','sheet-grip');
  handle.tabIndex=0;
  handle.setAttribute('role','separator');
  handle.setAttribute('aria-label',name);
  handle.setAttribute('aria-orientation','vertical');
  handle.setAttribute('aria-valuemin',minimum);
  handle.setAttribute('aria-valuemax',maximum);
  const onLeft=()=>panel.dataset.side==='left';
  const apply=width=>{
    panel.style.setProperty('--sheet-width',Math.max(minimum,Math.min(width,maximum))+'px');
  };
  handle.onkeydown=e=>{
    if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
    e.preventDefault();
    e.stopPropagation();
    apply(e.key==='Home'?minimum:e.key==='End'?maximum:panel.offsetWidth+((e.key==='ArrowRight')===onLeft()?20:-20));
  };
  handle.onpointerdown=e=>{
    if(e.button!==0)return;
    handle.setPointerCapture(e.pointerId);
  };
  handle.onpointermove=e=>{
    if(handle.hasPointerCapture(e.pointerId))apply((onLeft()?e.clientX:innerWidth-e.clientX)-16);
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
});
sheetGrip($('toolDialog'),'Ширина инструкции',560,900);
sheetObserver.observe($('toolDialog'));
sheetObserver.observe(inspector);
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
  if(!center){
    previousCamera=null;
    if(cameraFrame){stopCamera();transform()}
  }
  placeSheet(inspector,center?null:(type==='element'?viewNodes:viewEdges).get(id));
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
  if(!inspected)restoreSearchCamera();
  updateFlow();
}
// A single, non-interactive tooltip for both pointer and keyboard navigation.
const nodeHint=textElement('div','');
nodeHint.id='nodeHint';
nodeHint.setAttribute('role','tooltip');
nodeHint.hidden=true;
document.body.append(nodeHint);
let previewNode=null,hintTimer;
function refreshNodeHint(){
  if(!previewNode||nodeHint.hidden)return;
  if(!previewNode.isConnected||diagramSession!==sessionIdentity()||previewNode.closest('.is-hidden')){
    previewNeighbors(null);
    return;
  }
  const id=previewNode.dataset.id,obj=byId.get(id);
  let status='';
  if(id==='A2'&&qwenAnchor()&&qData.state==='running'&&qData.current?.id){
    status='Делегировано Qwen · '+duration(qData.current.seconds);
  }else if(obj&&modeFor(obj)!=='none'){
    const [,label]=lampStates[stateFor(obj)]||lampStates.unknown;
    status=(modeFor(obj)==='manual'?'Ручная отметка · ':'')+label;
  }else if(!obj&&qwenAnchor()){
    status=qStates[qData.state]||qStates.unknown;
    const gpu=qData.gpu;
    if(id==='Q2'&&gpu?.total_mib>0&&Number.isFinite(gpu.used_mib))
      status+=' · VRAM '+(gpu.used_mib/1024).toFixed(1)+' / '+(gpu.total_mib/1024).toFixed(1)+' ГиБ';
  }
  if(nodeHint.lastChild.textContent!==status)nodeHint.lastChild.textContent=status;
}
function showNodeHint(node,counts){
  if(previewNode!==node||!node.isConnected||document.hidden||mapMotion.moving||diagramSession!==sessionIdentity())return;
  const id=node.dataset.id,obj=byId.get(id);
  const heading=textElement('strong',obj?.title||node.getAttribute('aria-label').slice(id.length+1));
  heading.prepend(textElement('b',id));
  const description=obj?(obj.description||obj.lines?.[0]||''):id==='Q1'?'Передача задания локальной модели':'Выполнение задания на сервере';
  const links=textElement('small','');
  links.append(textElement('span','Входящих '+counts.in),textElement('span','Исходящих '+counts.out));
  if(counts.none)links.append(textElement('span','Прочих '+counts.none));
  nodeHint.style.setProperty('--tone',node.style.getPropertyValue('--tone'));
  nodeHint.replaceChildren(heading);
  if(description)nodeHint.append(textElement('p',description.slice(0,220)));
  nodeHint.append(links,textElement('div','','hint-state'));
  nodeHint.hidden=false;
  refreshNodeHint();
  if(nodeHint.hidden)return;
  const r=node.querySelector(':scope > rect').getBoundingClientRect(),w=nodeHint.offsetWidth,h=nodeHint.offsetHeight;
  const x=(r.left+r.right-w)/2,y=(r.top+r.bottom-h)/2;
  // Prefer a free gutter. If there is no empty spot, cover as little as
  // possible of the other cards and always leave the current one readable.
  const positions=[[r.right+14,y],[r.left-14-w,y],[x,r.bottom+14],[x,r.top-14-h],
    [r.left-14-w,r.top-14-h],[r.right+14,r.top-14-h],[r.left-14-w,r.bottom+14],[r.right+14,r.bottom+14]];
  const cards=[...$('stage').querySelectorAll('.node:not(.is-hidden,.in-shell)>rect:first-of-type')]
    .map(el=>el.getBoundingClientRect());
  let best=Infinity;
  for(const [left,top] of positions){
    const cx=Math.max(14,Math.min(innerWidth-w-14,left)),cy=Math.max(76,Math.min(innerHeight-h-90,top));
    if(cx+w>r.left&&cx<r.right&&cy+h>r.top&&cy<r.bottom)continue;
    let covered=0;
    for(const b of cards)covered+=Math.max(0,Math.min(cx+w,b.right)-Math.max(cx,b.left))*
      Math.max(0,Math.min(cy+h,b.bottom)-Math.max(cy,b.top));
    if(covered>=best)continue;
    best=covered;
    nodeHint.style.left=Math.round(cx)+'px';
    nodeHint.style.top=Math.round(cy)+'px';
    if(!best)break;
  }
  if(Number.isFinite(best))node.setAttribute('aria-describedby',nodeHint.id);
  else nodeHint.hidden=true;
}
function previewNeighbors(node){
  if(node===previewNode)return;
  clearTimeout(hintTimer);
  if(previewNode)previewNode.removeAttribute('aria-describedby');
  nodeHint.hidden=true;
  nodeHint.replaceChildren();
  previewNode=node;
  const stage=$('stage');
  for(const g of stage?.querySelectorAll('.nearby')||[]){
    g.classList.remove('nearby');
    g.removeAttribute('data-way');
  }
  stage?.classList.toggle('spotlight',Boolean(node));
  if(!node||!stage)return;
  const id=node.dataset.id,counts={in:0,out:0,none:0};
  node.classList.add('nearby');
  for(const edge of displayGraph().relations){
    if(edge.from!==id&&edge.to!==id)continue;
    const dir=edge.direction==='none'||edge.direction==='both'?edge.direction:
      (edge.from===id)!==(edge.direction==='reverse')?'out':'in';
    if(dir==='both'){counts.in++;counts.out++}else counts[dir]++;
    const line=viewEdges.get(edge.id);
    line.classList.add('nearby');
    line.dataset.way=dir;
    for(const key of [edge.from,edge.to]){
      viewNodes.get(key)?.classList.add('nearby');
      viewNodes.get(byId.get(key)?.parent)?.classList.add('nearby');
    }
  }
  if(['A2','Q1','Q2'].includes(id)&&qwenAnchor()){
    if(id!=='Q2')counts.out++;
    if(id!=='A2')counts.in++;
    for(const key of ['A2','Q1','Q2'])stage.querySelector('.node[data-id="'+key+'"]')?.classList.add('nearby');
  }
  hintTimer=setTimeout(()=>showNodeHint(node,counts),250);
}
function beginPreview(event){
  if(inspected||!desktopMedia.matches||!cleanView()||pan||mapMotion.moving||event.pointerType==='touch')return;
  const node=event.target.closest('.node');
  previewNeighbors(event.target.closest('.status-light,.fold,.structure-button,.inner-view')?null:node);
}
for(const event of ['pointerover','focusin'])$('diagram').addEventListener(event,beginPreview);
for(const event of ['pointerleave','pointerdown','focusout','maprender'])
  $('diagram').addEventListener(event,()=>previewNeighbors(null));
for(const event of ['resize','blur','storage'])window.addEventListener(event,()=>previewNeighbors(null));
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
        group.focus({preventScroll:true});
        group.dispatchEvent(new MouseEvent('click'));
      };
      if(group.dataset.id.toLowerCase()===term)matches.prepend(button);else matches.append(button);
    }
  }
  if(!matches.childElementCount)matches.textContent='Совпадений нет';
}
$('qwenPanel').addEventListener('close',()=>{
  if(!inspected)restoreSearchCamera();
});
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
