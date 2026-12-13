// Count sources, not lamps. Several nodes may share the same controller.
const monitor=$('mapMonitor'),monitorRows=new Map();
const monitorGroups={red:'Ошибки',yellow:'Предупреждения',unknown:'Нет свежих данных',green:'В норме',manual:'Ручные отметки'};
let monitorGroup='',monitorSnapshot='',filterSnapshot='';
function monitorHighlight(){
  const ids=new Set();
  for(const {group,targets} of monitorRows.values()){
    if(group===monitorGroup)for(const id of targets)ids.add(viewRoot(id));
  }
  $('diagram').querySelectorAll('.node').forEach(node=>node.classList.toggle('monitor-match',ids.has(node.dataset.id)));
  for(const button of $('monitorTotals').children)button.setAttribute('aria-pressed',String(button.dataset.group===monitorGroup));
}
for(const [key,label] of Object.entries(monitorGroups)){
  const button=textElement('button',label);
  button.dataset.group=key;
  button.append(textElement('b','0'));
  button.onclick=()=>{
    monitorGroup=monitorGroup===key?'':key;
    monitorHighlight();
  };
  $('monitorTotals').append(button);
}
monitor.addEventListener('toggle',()=>{
  if(!monitor.open){monitorGroup='';monitorHighlight()}
  else if(desktopMedia.matches)settingsOpen(false);
});
monitor.addEventListener('keydown',event=>{
  if(event.key==='Escape'){event.stopPropagation();monitor.open=false;monitor.querySelector('summary').focus()}
});
function visitMonitorTarget(id){
  monitor.open=false;
  if(id==='Q2'&&qwenAnchor())$('Q2Info')?.dispatchEvent(new MouseEvent('click',{bubbles:true}));
  else inspectItem('element',id,true);
}
function refreshMonitor(){
  if(!diagram||!document.body.classList.contains('clean'))return;
  if(inspected?.type==='element')updateSheetStatus(byId.get(inspected.id));
  const automatic=diagram.elements.filter(node=>modeFor(node)==='automation').map(node=>node.id);
  const sources=[];
  if(automatic.length){
    const id=automatic.includes('G1')?'G1':automatic[0];
    sources.push({id,targets:automatic,title:id+' · Автоматизации',state:automationState,stamp:automationStamp});
  }
  if(qwenAnchor()){
    const {state,at}=qData;
    const tone={ready:'green',running:'green',offline:'red',failed:'red',unknown:'unknown'}[state]||'yellow';
    const stamp=at?' · '+new Date(at*1000).toLocaleTimeString('ru-RU',{timeZone:'Asia/Krasnoyarsk'})+' Красноярск':'';
    sources.push({id:'Q2',targets:['Q1','Q2'],title:'Q1 / Q2 · Qwen',state:tone,stamp,label:qStates[state]});
  }
  const count=sources.length;
  for(const node of diagram.elements){
    if(modeFor(node)!=='manual')continue;
    const {id,title}=node;
    sources.push({id,targets:[id],title:id+' · '+title,state:stateFor(node),manual:true});
  }
  const snapshot=JSON.stringify(sources);
  if(snapshot===monitorSnapshot){
    if(monitorGroup)monitorHighlight();
    return;
  }
  monitorSnapshot=snapshot;
  // Timestamp changes alone do not affect the visibility of nodes.
  const filter=JSON.stringify(sources.map(({targets,state})=>[targets,state]));
  if(filterSnapshot!==filter){
    filterSnapshot=filter;
    if($('viewStatus').value&&$('stage'))syncView(true);
  }
  const groups={};
  for(const {id,title,targets,state,stamp='',label,manual} of sources){
    const group=manual?'manual':state==='off'?'yellow':state;
    groups[group]=(groups[group]||0)+1;
    if(!monitorRows.has(id)){
      const button=textElement('button','');
      button.append(textElement('strong',title),textElement('small',''));
      button.onclick=()=>visitMonitorTarget(id);
      monitorRows.set(id,{button});
    }
    const row=monitorRows.get(id);
    row.group=group;
    row.targets=targets;
    const container=$(manual?'monitorManual':'monitorLive');
    if(row.button.parentElement!==container)container.append(row.button);
    const [color,status]=lampStates[state]||lampStates.unknown;
    row.button.dataset.state=state;
    row.button.dataset.running=String(id==='Q2'&&qData.state==='running');
    row.button.style.setProperty('--tone',color);
    row.button.firstChild.textContent=title;
    row.button.lastChild.textContent=(label||status)+stamp;
  }
  for(const [id,row] of monitorRows){
    if(!sources.some(source=>source.id===id)){row.button.remove();monitorRows.delete(id)}
  }
  $('monitorManualLabel').hidden=!groups.manual;
  $('monitorCount').textContent=String(count);
  monitor.querySelector('summary').title='Источников · '+count+' · Ошибки '+(groups.red||0)+' · Предупреждения '+(groups.yellow||0)+' · Нет данных '+(groups.unknown||0);
  const tone=groups.red?'red':groups.yellow?'yellow':groups.unknown||!count?'unknown':'green';
  monitor.style.setProperty('--tone',lampStates[tone][0]);
  for(const button of $('monitorTotals').children){
    const value=groups[button.dataset.group]||0;
    button.lastChild.textContent=String(value);
    button.disabled=!value;
  }
  if(!groups[monitorGroup])monitorGroup='';
  monitorHighlight();
}
document.addEventListener('pointerdown',event=>{
  if(desktopMedia.matches&&monitor.open&&!monitor.contains(event.target))monitor.open=false;
});
$('diagram').addEventListener('maprender',refreshMonitor);
