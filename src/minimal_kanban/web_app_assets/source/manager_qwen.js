// Runtime nodes follow Codex, outside the saved diagram and its edit history.
const qStates = {
  ready:'Свободна', running:'В работе', busy:'Модель занята', offline:'Нет связи с моделью',
  disabled:'Отключена', cooldown:'Пауза после сбоя', unknown:'Нет свежих данных',
  completed:'Завершён', timeout:'Тайм-аут', model_unavailable:'Модель недоступна',
  transport:'Сбой связи', context:'Лимит контекста', failed:'Ошибка', empty:'Нет ответа', sandbox:'Ограничение среды'
};
let qData = {state:'unknown'}, qPending = null, qExpiry;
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
      branch.append(S('path',{class:'q-flow',d,stroke:'#78d5b1','stroke-width':3,fill:'none'}));
    }
    for(const [id,title,left] of [['Q1','Делегирование',0],['Q2','Qwen · локальная модель',next]]){
      const g=S('g',{class:'node','data-id':id,role:'button',tabindex:0,'aria-label':id+' '+title,transform:'translate('+left+' 0)'});
      g.style.setProperty('--tone','#65e6ae');
      g.append(S('rect',{width,height,rx:16,fill:'#1e343d',stroke:'#78d5b1','stroke-width':2}),
        S('text',{x:78,y:31,class:"q-code",fill:'#78d5b1','font-size':17},id),
        S('text',{x:78,y:60,fill:'#eef4f7','font-size':21,'font-weight':700},title),
        S('text',{id:id+'Info',x:18,y:103,fill:'#cadde4','font-size':16}),
        S('circle',{cx:359,cy:26,r:7}));
      g.append(S('title',{},id+' · '+title));
      cardDepth(g,width,height);
      const mark=moduleMark({id},'#65e6ae',46,16,15);
      mark.append(S('circle',{class:'signal-echo',cx:23,cy:23,r:23,fill:'none',opacity:0,'stroke-width':2}));
      g.append(mark);
      g.addEventListener('click',e=>{
        e.stopPropagation();
        if(!pan?.moved && qwenAnchor()){ $('qwenPanel').showModal();drawQwen() }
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
  branch.classList.toggle('running',Boolean(state==='running'&&current));
  const tone=({running:'#6fe4bb',ready:'#6fe4bb',offline:'#ff958e',unknown:'#a6b5be'})[state]||'#edbd73';
  $('Q2Info').parentElement.toggleAttribute('data-busy',state==='busy');
  branch.querySelectorAll('.node>circle').forEach(c=>{
    if(c.hasAttribute('fill')&&c.getAttribute('fill')!==tone)mapTween(c,[{opacity:.35},{opacity:1}],{duration:480});
    c.setAttribute('fill',tone);
  });
  mapMotion.sync();
  const previousLabel=branch.dataset.reading;
  const reading=[state,current?.seconds,gpu?.util_pct,gpu?.used_mib,gpu?.total_mib].join('/');
  branch.dataset.reading=reading;
  $('Q1Info').textContent=current?'Запуск '+current.id+' · '+duration(current.seconds):'qwen-worker · одно задание за раз';
  $('Q2Info').textContent=label+(!wideGraph&&gpu?' · GPU '+gpu.util_pct+'%':'');
  if(previousLabel!==reading)cameraPreview.schedule();
  refreshMonitor();
  updateFlow();
  if(!$('qwenPanel').open)return;
  const metrics=$('qMetrics');
  metrics.replaceChildren();
  function metric(name,value,ratio){
    const row=textElement('div','','metric');
    row.append(textElement('span',name),textElement('strong',value));
    metrics.append(row);
    if(Number.isFinite(ratio)){
      const meter=document.createElement('meter');
      meter.value=ratio;
      meter.setAttribute('aria-label',name);
      metrics.append(meter);
    }
  }
  metric('Состояние',label);
  if(current) metric('Запуск '+current.id,duration(current.seconds));
  metric('Загрузка GPU',gpu?gpu.util_pct+'%':'—',gpu?gpu.util_pct/100:null);
  metric('Видеопамять',gpu?(gpu.used_mib/1024).toFixed(1)+' из '+(gpu.total_mib/1024).toFixed(1)+' ГиБ':'—',gpu?gpu.used_mib/gpu.total_mib:null);
  if(at) metric('Сегодня · Красноярск','Завершено '+completed+' · Ошибок '+errors);
  const stamp=t=>new Date(t*1000).toLocaleString('ru-RU',{timeZone:'Asia/Krasnoyarsk',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'});
  $('qStamp').textContent=at?'Обновлено '+stamp(at)+' · Красноярск. Показаны исходы запусков, приёмку проводит Codex.':'Ожидаем данные мониторинга';
  $('qLog').textContent=history?.map(h=>stamp(h.time)+'  ·  '+h.id+'  ·  '+duration(h.seconds)+'  ·  '+(qStates[h.status]||'Ошибка')).join('\n')||'Нет записей';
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
