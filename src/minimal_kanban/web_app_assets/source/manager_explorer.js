// A read-only selection must never replace an unsaved editor draft.
let inspected=null;
const query=$('mapQuery'), matches=$('mapMatches'), inspector=$('mapInspector');
function setLegend(open){
  $('legendToggle').setAttribute('aria-expanded',String(open));
  $('mapLegend').hidden=!open;
}
function clearInspector(){
  inspected=null;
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
  inspected={type,id};
  refreshInspector();
  if(center){
    focusItem(type,obj);
    inspector.querySelector('button').focus({preventScroll:true});
  }
}
function refreshInspector(){
  const stage=$('stage');
  stage?.querySelectorAll('.inspected,.related').forEach(g=>g.classList.remove('inspected','related'));
  inspector.replaceChildren();
  inspector.hidden=true;
  if(!matches.hidden)searchMap();
  if(!inspected||!stage)return;
  const {type,id}=inspected, node=type==='element';
  const obj=mapObjects(type).find(item=>item.id===id);
  if(!obj){inspected=null;return}
  const edges=node?diagram.relations.filter(edge=>edge.from===id||edge.to===id):[obj];
  const neighbors=new Set(edges.flatMap(edge=>[edge.from,edge.to]));
  for(const g of stage.querySelectorAll('[data-type]')){
    const key=g.dataset.id;
    if(key===id&&g.dataset.type===type)g.classList.add('inspected');
    else if(g.dataset.type==='element'?neighbors.has(key):edges.some(edge=>edge.id===key))g.classList.add('related');
  }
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
    for(const edge of edges)inspector.append(itemButton('relation',edge));
  }else{
    for(const endpoint of diagram.elements.filter(item=>neighbors.has(item.id)))
      inspector.append(itemButton('element',endpoint));
  }
  inspector.hidden=false;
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
  if(event.key==='Escape'&&document.body.classList.contains('clean')&&!document.querySelector('dialog[open]'))clearInspector();
});
