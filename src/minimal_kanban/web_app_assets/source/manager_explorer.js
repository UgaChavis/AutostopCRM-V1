// A read-only selection must never replace an unsaved editor draft.
let inspected=null;
const query=$('mapQuery'), matches=$('mapMatches'), inspector=$('mapInspector');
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
    focusItem(type,obj);rememberView();
    if(cleanView()&&innerWidth<650){offsetY-=innerHeight*.17;transform()}
    inspector.querySelector('button').focus({preventScroll:true});
  }
}
function refreshInspector(){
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
  if(!node)traceInternal(obj);
  const dismiss=textElement('button','×','dismiss');
  dismiss.setAttribute('aria-label','Снять выделение');
  dismiss.onclick=clearInspector;
  inspector.append(dismiss,textElement('strong',id+' · '+(obj.title||obj.label||'Связь')));
  if(!node){
    const direction={reverse:'←',both:'↔',none:'—',forward:'→'}[obj.direction]||'→';
    inspector.append(textElement('p',[obj.from,direction,obj.to].join(' ')));
    if(obj.protocol)inspector.append(textElement('strong',obj.protocol));
  }
  if(obj.description)inspector.append(textElement('p',obj.description));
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
      for(const edge of edges){
        const button=itemButton('relation',edge);
        button.textContent=edge.id+' · '+edge.from+' '+directionSign(edge)+' '+edge.to+' · '+(edge.label||edge.protocol||'Связь');
        inspector.append(button);
      }
    }
  }else{
    if(byId.get(obj.from)?.parent===byId.get(obj.to)?.parent&&byId.get(obj.from)?.parent){
      const group=textElement('button','Внутренние связи','section-link');
      group.onclick=()=>showGroup(byId.get(obj.from).parent);
      inspector.append(group);
    }
    for(const endpoint of diagram.elements.filter(item=>neighbors.has(item.id)))
      inspector.append(itemButton('element',endpoint));
  }
  inspector.hidden=false;
  inspector.scrollTop=0;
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
