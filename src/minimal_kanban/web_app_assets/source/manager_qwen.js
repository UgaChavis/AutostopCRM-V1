// Runtime nodes follow Codex, outside the saved diagram and its edit history.
const qStates = {
  ready:'Свободна', running:'В работе', busy:'Модель занята', offline:'Нет связи с моделью',
  disabled:'Отключена', cooldown:'Пауза после сбоя', unknown:'Нет свежих данных',
  completed:'Завершён', timeout:'Тайм-аут', model_unavailable:'Модель недоступна',
  transport:'Сбой связи', context:'Лимит контекста', failed:'Ошибка', empty:'Нет ответа', sandbox:'Ограничение среды'
};
let qData = {state:'unknown'}, qPending = null, qExpiry;
const qBranchJobs=new WeakMap();
const qClock=new Intl.DateTimeFormat('ru-RU',{timeZone:'Asia/Krasnoyarsk',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'});
const qCard={width:384,height:136,gap:128};
function qwenAnchor(){
  if(!diagram?.can_edit || !diagramSession || diagramSession!==sessionIdentity() ||
     !document.body.classList.contains('clean')) return null;
  const agent=displayGraph().elements.find(n=>n.id==='A2');
  if(!agent || diagram.elements.some(n=>['Q1','Q2'].includes(n.id))) return null;
  return {x:agent.x+agent.width/2-qCard.width/2,y:wideGraph?24:Math.min(...diagram.elements.map(n=>n.y))-185,top:agent.y};
}
function duration(seconds){
  const s=Math.floor(seconds);
  return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
}
function drawQwen(){
  const anchor=qwenAnchor(), stage=$('stage');
  if(!anchor || !stage){
    $('qBranch')?.remove();
    $('qwenPanel').close();
    refreshMonitor();
    updateFlow();
    return;
  }
  const {x,y,top}=anchor;
  const {width,height,gap}=qCard,center=width/2,mid=height/2,next=width+gap;
  let branch=$('qBranch');
  if(!branch){
    branch=S('g',{id:'qBranch',transform:'translate('+x+' '+y+')'});
    for(const d of ['M'+center+' '+height+' V'+(top-y),'M'+width+' '+mid+' H'+next]){
      branch.append(S('path',{class:'conduit',d}),S('path',{class:'q-flow',d,stroke:'#78d5b1','stroke-width':3,fill:'none'}));
    }
    for(const [id,title,left] of [['Q1','Делегирование',0],['Q2','Qwen · локальная модель',next]]){
      const g=S('g',{class:'node','data-id':id,role:'button',tabindex:0,'aria-label':id+' '+title,transform:'translate('+left+' 0)'});
      g.style.setProperty('--tone','#65e6ae');
      g.append(S('rect',{width,height,rx:16,fill:'#1e343d',stroke:'#78d5b1','stroke-width':2}),
        S('text',{x:78,y:31,class:"q-code",fill:'#78d5b1','font-size':17},id),
        S('text',{x:78,y:60,fill:'#eef4f7','font-size':21,'font-weight':700},title),
        S('text',{id:id+'Info',x:18,y:103,fill:'#cadde4','font-size':16}),
        S('circle',{cx:359,cy:26,r:7}));
      if(!desktopMedia.matches)g.append(S('title',{},id+' · '+title));
      cardDepth(g,width,height);
      const mark=moduleMark({id},'#65e6ae',46,16,15);
      mark.append(S('circle',{class:'signal-echo',cx:23,cy:23,r:23,fill:'none',opacity:0,'stroke-width':2}));
      g.append(mark);
      g.addEventListener('click',e=>{
        e.stopPropagation();
        if(!pan?.moved && qwenAnchor()){
          placeSheet($('qwenPanel'),g);
          $('qwenPanel').showModal();
          drawQwen();
        }
      });
      branch.append(g);
    }
    for(const [cx,cy] of [[center,height],[center,top-y],[width,mid],[next,mid]]){
      branch.append(S('circle',{class:cy===top-y?'q-port hub-port':'q-port',cx,cy,r:5,'pointer-events':'none'}));
    }
    stage.append(branch);
  }
  const {state,current,gpu,completed,errors,history,at}=qData;
  const label=qStates[state] || qStates.unknown;
  const running=state==='running'&&current?.id;
  const changed=branch.dataset.state!==state||qBranchJobs.get(branch)!==running;
  if(changed){
    branch.dataset.state=state;
    qBranchJobs.set(branch,running);
    branch.classList.toggle('running',Boolean(running));
    const tone=({running:'#6fe4bb',ready:'#6fe4bb',offline:'#ff958e',unknown:'#a6b5be'})[state]||'#edbd73';
    $('Q2Info').parentElement.toggleAttribute('data-busy',state==='busy');
    for(const lamp of branch.querySelectorAll('.node>circle')){
      if(lamp.getAttribute('fill')===tone)continue;
      if(lamp.hasAttribute('fill'))mapTween(lamp,[{opacity:.35},{opacity:1}],{duration:480});
      lamp.setAttribute('fill',tone);
    }
    mapMotion.sync();
  }
  if(!wideGraph){
    const task=current?'Запуск '+current.id+' · '+duration(current.seconds):'qwen-worker · одно задание за раз';
    const status=label+(gpu?' · GPU '+gpu.util_pct+'%':'');
    if($('Q1Info').textContent!==task)$('Q1Info').textContent=task;
    if($('Q2Info').textContent!==status)$('Q2Info').textContent=status;
  }
  refreshMonitor();
  if(changed)updateFlow();
  if(!$('qwenPanel').open)return;
  const metrics=$('qMetrics');
  // Reuse the dialog rows so a poll cannot move focus, scroll or reset the
  // open history. Only a change of row structure rebuilds the small panel.
  const validMemory=gpu?.total_mib>0&&Number.isFinite(gpu.used_mib);
  const validLoad=Number.isFinite(gpu?.util_pct);
  const rows=[['Состояние',label]];
  if(current)rows.push(['Запуск '+current.id,duration(current.seconds)]);
  rows.push(['Загрузка GPU',validLoad?gpu.util_pct+'%':'—',validLoad?gpu.util_pct/100:null],
    ['Видеопамять',validMemory?(gpu.used_mib/1024).toFixed(1)+' из '+(gpu.total_mib/1024).toFixed(1)+' ГиБ':'—',
      validMemory?gpu.used_mib/gpu.total_mib:null]);
  if(at)rows.push(['Сегодня · Красноярск','Завершено '+completed+' · Ошибок '+errors]);
  const layout=rows.map(row=>Number.isFinite(row[2])?'m':'v').join('');
  if(!metrics.firstChild||metrics.dataset.layout!==layout){
    metrics.replaceChildren();
    metrics.dataset.layout=layout;
    for(const kind of layout){
      const row=textElement('div','','metric');
      row.append(textElement('span',''),textElement('strong',''));
      metrics.append(row);
      if(kind==='m')metrics.append(document.createElement('meter'));
    }
  }
  let i=0;
  for(const [name,value,ratio] of rows){
    const row=metrics.children[i++];
    patchText(row.firstChild,name);
    patchText(row.lastChild,value);
    if(Number.isFinite(ratio)){
      const meter=metrics.children[i++];
      if(meter.value!==ratio)meter.value=ratio;
      if(meter.getAttribute('aria-label')!==name)meter.setAttribute('aria-label',name);
    }
  }
  const stamp=t=>qClock.format(t*1000);
  patchText($('qStamp'),at?'Обновлено '+stamp(at)+' · Красноярск. Показаны исходы запусков, приёмку проводит Codex.':'Ожидаем данные мониторинга');
  patchText($('qLog'),history?.map(h=>stamp(h.time)+'  ·  '+h.id+'  ·  '+duration(h.seconds)+'  ·  '+(qStates[h.status]||'Ошибка')).join('\n')||'Нет записей');
}
async function refreshQwen(){
  if(qPending || document.hidden || !qwenAnchor()) return;
  const token=diagramSession,controller=qPending=new AbortController(),started=performance.now();
  const timer=setTimeout(()=>controller.abort(),3500);
  let next;
  try{
    next=await api('/api/manager_structure/qwen',undefined,controller.signal);
  }catch{}finally{
    clearTimeout(timer);
    if(qPending===controller){
      qPending=null;
      clearTimeout(qExpiry);
      const ttl=(next?.fresh_for_ms??10000)-(performance.now()-started);
      const fresh=ttl>0&&token===sessionIdentity()&&!document.hidden&&qwenAnchor()&&next?.state;
      qData=fresh?next:{state:'unknown'};
      if(fresh&&next.state!=='unknown')lastQwen=Date.now();
      mapActivity.qwen(qData);
      if(fresh)qExpiry=setTimeout(()=>{qData={state:'unknown'};mapActivity.qwen(qData);drawQwen()},ttl);
      drawQwen();
    }
  }
}
function clearQwen(){
  qPending?.abort();qPending=null;
  clearTimeout(qExpiry);
  qData={state:'unknown'};
  mapActivity.qwen(qData);
  $('qwenPanel').close();
  $('qMetrics').replaceChildren();
  $('qLog').textContent=$('qStamp').textContent='';
  drawQwen();
}
window.addEventListener('storage',e=>{if(!e.key || e.key==='kanban-operator-session')resetTelemetry()});
document.addEventListener('visibilitychange',()=>{if(document.hidden) clearQwen();else refreshQwen()});
setInterval(refreshQwen,2000);
