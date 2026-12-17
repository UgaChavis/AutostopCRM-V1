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
const monitorClock=new Intl.DateTimeFormat('ru-RU',{timeZone:'Asia/Krasnoyarsk',timeStyle:'medium'});
function patchText(element,value){
  if(element.textContent!==value)element.textContent=value;
}
function refreshMonitor(){
  if(!diagram||!document.body.classList.contains('clean'))return;
  updateSummary();
  refreshNodeHint();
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
    const stamp=at?' · '+monitorClock.format(at*1000)+' Красноярск':'';
    sources.push({id:'Q2',targets:['Q1','Q2'],title:'Q1 / Q2 · Qwen',state:tone,stamp,label:qStates[state]});
  }
  const count=sources.length;
  for(const node of diagram.elements){
    if(modeFor(node)!=='manual')continue;
    const {id,title}=node;
    sources.push({id,targets:[id],title:id+' · '+title,state:stateFor(node),manual:true});
  }
  // A clock tick is not a state transition. Keep the rows, filters, selected
  // group and keyboard focus intact while only updating their time labels.
  const snapshot=JSON.stringify(sources.map(({stamp,...source})=>source));
  if(snapshot===monitorSnapshot){
    for(const source of sources){
      if(source.stamp==null)continue;
      const label=source.label||(lampStates[source.state]||lampStates.unknown)[1];
      patchText(monitorRows.get(source.id).button.lastChild,label+source.stamp);
    }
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
    patchText(row.button.firstChild,title);
    patchText(row.button.lastChild,(label||status)+stamp);
  }
  for(const [id,row] of monitorRows){
    if(!sources.some(source=>source.id===id)){row.button.remove();monitorRows.delete(id)}
  }
  $('monitorManualLabel').hidden=!groups.manual;
  const issues=(groups.red||0)+(groups.yellow||0);
  $('monitorCount').textContent=issues?String(issues):'';
  monitor.querySelector('summary').title='Источников · '+count+' · Ошибки '+(groups.red||0)+' · Предупреждения '+(groups.yellow||0)+' · Нет данных '+(groups.unknown||0);
  const tone=groups.red?'red':groups.yellow?'yellow':groups.unknown||!count?'unknown':'green';
  monitor.style.setProperty('--tone',lampStates[tone][0]);
  for(const button of $('monitorTotals').children){
    const value=groups[button.dataset.group]||0;
    patchText(button.lastChild,String(value));
    button.disabled=!value;
  }
  if(!groups[monitorGroup])monitorGroup='';
  monitorHighlight();
}
document.addEventListener('pointerdown',event=>{
  if(desktopMedia.matches&&monitor.open&&!monitor.contains(event.target))monitor.open=false;
});
$('diagram').addEventListener('maprender',refreshMonitor);

// Consume the existing two polls, without keeping job payloads in the DOM.
let lastAutomation=0,lastQwen=0,offlineKey='';
const offline=$('monitorOffline'),offlineList=offline.lastElementChild;
offline.firstElementChild.onclick=()=>{
  offlineList.hidden=!offlineList.hidden;
  offline.firstElementChild.setAttribute('aria-expanded',String(!offlineList.hidden));
};
function listUnmonitored(){
  const nodes=diagram.elements.filter(n=>modeFor(n)==='none');
  const key=JSON.stringify(nodes.map(n=>[n.id,n.title]));
  if(key===offlineKey)return;
  offlineKey=key;
  offline.hidden=!nodes.length;
  offline.firstElementChild.textContent='Без телеметрии · '+nodes.length;
  offlineList.replaceChildren(...nodes.map(n=>{
    const button=textElement('button',n.id);
    button.title=n.title;
    button.setAttribute('aria-label',n.id+' · '+n.title);
    button.onclick=()=>visitMonitorTarget(n.id);
    return button;
  }));
}
function resetTelemetry(){
  clearNetwork();
  automationRequest?.abort();
  automationRequest=null;
  lastAutomation=lastQwen=0;
  mapActivity.reset();
  setAutomation('unknown');
  clearQwen();
  $('sourceStrip').hidden=true;
  monitor.open=false;
}
for(const id of ['sourceQwen','sourceGPU','sourceErrors'])$(id).onclick=()=>visitMonitorTarget('Q2');
$('sourceStamp').onclick=()=>{monitor.open=true};
$('sourceJobs').onclick=()=>{
  const targets=diagram.elements.filter(n=>modeFor(n)==='automation');
  const id=targets.find(n=>n.id==='G1')?.id||targets[0]?.id;
  if(id)visitMonitorTarget(id);
  else monitor.open=true;
};
function updateSummary(){
  if(!desktopMedia.matches)return;
  const owner=Boolean(qwenAnchor());
  const current=diagramSession===sessionIdentity();
  $('sourceStrip').toggleAttribute('hidden',!current);
  if(!current)return;
  const stat=(id,value,tone='',visible=true)=>{
    const button=$(id),label=button.lastElementChild;
    button.toggleAttribute('hidden',!visible);
    const text=String(value??'—');
    if(label.textContent!==text)label.textContent=text;
    const next=value==null?'none':tone;
    if(button.dataset.tone!==next)button.dataset.tone=next;
  };
  const {state,gpu,errors,current:job}=qData;
  const known=owner&&state!=='unknown';
  const label=state==='running'&&job?'Задание '+duration(job.seconds):qStates[state];
  stat('sourceQwen',known?label:null,['running','ready'].includes(state)?'good':state==='offline'?'bad':'warn',owner);
  stat('sourceGPU',known&&Number.isFinite(gpu?.util_pct)?gpu.util_pct+'%':null,'',owner);
  stat('sourceErrors',known?errors:null,'',owner);
  const jobs=mapActivity.summary;
  const running=jobs.running>0;
  const color={green:'good',yellow:'warn',red:'bad',off:'warn'}[automationState];
  const text=running&&automationState==='green'?'В работе · '+jobs.running:
    ({green:'Включены',yellow:'Применение',red:'Ошибка',off:'Отключены'})[automationState];
  stat('sourceJobs',text,color);
  const stamp=Math.max(lastAutomation,owner?lastQwen:0);
  stat('sourceStamp',stamp?monitorClock.format(stamp):null);
  const details=[['Включено',jobs.enabled],['Выполняется',jobs.running],['Таймеров',jobs.timers],
    ['Ошибок',jobs.errors],['Последний запуск',jobs.last],['Следующий запуск',jobs.next]];
  const info=automationState==='unknown'?'':details.filter(([,v])=>v!=null&&v!=='').map(([k,v])=>k+' '+v).join(' · ');
  const summary=info?'Автоматизации · '+info:'';
  if($('monitorDetail').textContent!==summary)$('monitorDetail').textContent=summary;
  paintSignals();
}
$('diagram').addEventListener('maprender',()=>{mapActivity.sync();if(cleanView())listUnmonitored()});
desktopMedia.addEventListener('change',()=>{mapActivity.sync();refreshMonitor()});
