// Small SVG readouts belong to the panoramic projection only. Keep changes local
// to the existing nodes so polling cannot clear a selection or interrupt edits.
const signalTheme=document.createElement('style');
signalTheme.textContent=`
.panoramic #diagram .signals {pointer-events:none;font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}
.panoramic #diagram[data-detail=overview] .signals,
.panoramic #diagram .adaptive.only-id .signals,
.panoramic #diagram .adaptive .hub-orbit,
.panoramic #diagram .node:has(>.signals)>.sub {display:none}
.panoramic #diagram .node[data-signal=active] {--signal:#69f6cf}
.panoramic #diagram .node[data-signal=warning] {--signal:#ffce7a}
.panoramic #diagram .node[data-signal=error] {--signal:#ff999e}
.panoramic #diagram .node[data-signal=missing] {--signal:#90a9bd}
.panoramic #diagram .node[data-signal]:not(.inspected):not(:hover)>rect:first-of-type {
  stroke:var(--signal);stroke-opacity:1;stroke-width:2}
.panoramic #diagram .node[data-signal=active]>.body {fill:#123f44}
.panoramic #diagram .edge.muted .wire {opacity:.61}
`;
document.head.append(signalTheme);

function paintSignals(){
  if(!wideGraph||!cleanView()||!diagramSession||diagramSession!==sessionIdentity())return;
  const teal='#8af5dc',blue='#90ceff',gray='#c3d6e7';
  function overlay(node,state){
    if(state)node.dataset.signal=state;
    else delete node.dataset.signal;
    let panel=node.querySelector('.signals');
    if(!panel){
      panel=S('g',{class:'signals'});
      node.append(panel);
    }
    return panel;
  }
  function line(panel,key,x,y,value,color){
    let el=panel.querySelector('.'+key);
    if(!el){
      el=S('text',{class:key,x,y});
      panel.append(el);
    }
    el.style.fill=color;
    if(el.textContent===value)return;
    if(el.textContent)mapTween(el,[{opacity:.55},{opacity:1}],{duration:250});
    el.textContent=value;
  }
  function meter(panel,key,y,ratio,tint){
    const x=82;
    let bar=panel.querySelector('.'+key);
    if(!bar){
      bar=S('rect',{class:key,x,y,height:6,rx:3});
      const rail=S('rect',{x,y,width:158,height:6,rx:3});
      rail.style.fill='#375966';
      const divisions=S('path',{d:Array.from({length:9},(_,i)=>'M'+(x+15.8*(i+1))+' '+y+'v6').join(''),
        stroke:'#071b2a','stroke-opacity':.65,'stroke-width':1.2});
      panel.append(rail,bar,divisions);
    }
    bar.style.fill=tint;
    bar.setAttribute('width',158*Math.min(1,Math.max(0,ratio)));
  }
  const g=viewNodes.get('G1');
  if(g&&modeFor(byId.get('G1'))==='automation'){
    const {running,enabled,errors}=mapActivity.summary;
    const status=({green:'Работает',yellow:'Применение',red:'Ошибка',off:'Отключено'})[automationState];
    const state=!status?'missing':automationState==='red'||errors>0?'error':
      automationState==='yellow'?'warning':running>0?'active':'';
    g.toggleAttribute('data-off',automationState==='off');
    const panel=overlay(g,state);
    if(!g.querySelector('.job-wave')){
      g.append(S('rect',{class:'job-wave',width:336,height:128,rx:14,fill:'none',opacity:0,'stroke-width':2}));
    }
    const counts=errors>0?'Ошибок '+errors:running>0?'В работе '+running:
      enabled!=null?'Включено '+enabled:'';
    line(panel,'controller',18,107,status?[status,counts].filter(Boolean).join('   ·   '):'Нет свежих данных',
      state?'var(--signal)':gray);
  }
  const hub=viewNodes.get('A2');
  if(!hub)return;
  const q=$('qBranch');
  if(!q||!diagram.can_edit){
    hub.querySelector('.signals')?.remove();
    delete hub.dataset.signal;
    return;
  }
  const {state,current,gpu}=qData;
  const running=state==='running'&&current;
  const tone=state==='unknown'?'missing':state==='offline'?'error':
    running?'active':['busy','cooldown','disabled'].includes(state)?'warning':'';
  const panel=overlay(hub,running?'active':'');
  const elapsed=running&&Number.isFinite(current.seconds)?duration(current.seconds):'';
  line(panel,'agent-task',20,147,running?'Делегировано Qwen   '+elapsed:'CLI / приложение · контекст · решения',running?teal:gray);

  const worker=overlay($('Q1Info').parentElement,tone);
  line(worker,'worker-state',118,30,running?'Выполняется':state==='ready'?'Готов к заданию':qStates[state]||qStates.unknown,
    tone?'var(--signal)':teal);
  $('Q1Info').textContent=running?'Прошло   ·   '+elapsed:'Передача задания';
  const model=overlay($('Q2Info').parentElement,tone);
  const valid=Number.isFinite(gpu?.used_mib)&&gpu.total_mib>0&&Number.isFinite(gpu.total_mib);
  const memory=valid?(gpu.used_mib/1024).toFixed(1)+' ГиБ':'—';
  const load=Number.isFinite(gpu?.util_pct)?gpu.util_pct:null;
  const caption=$('Q2Info');
  caption.setAttribute('x',118);
  caption.setAttribute('y',30);
  caption.style.fontSize='14px';
  caption.textContent=qStates[state]||qStates.unknown;
  line(model,'gpu-caption',18,93,'GPU',gray);
  line(model,'memory-caption',18,119,'VRAM',gray);
  line(model,'util',256,93,load==null?'—':load+'%',teal);
  line(model,'memory',256,119,memory,blue);
  meter(model,'gpu-load',85,(load??0)/100,load>=85?'#eabb63':teal);
  meter(model,'gpu-memory',111,valid?gpu.used_mib/gpu.total_mib:0,blue);
  const title=caption.parentElement.querySelector('title');
  title.textContent='Qwen · локальная модель — '+(valid?'VRAM '+gpu.used_mib+' / '+gpu.total_mib+' МиБ':'Нет данных VRAM');
}

// Only a pulse that reached its destination lights up the receiving icon.
function receiveSignal(target,tint){
  const mark=$(target+'Info')?.parentElement.querySelector('.signal-echo');
  mapTween(mark,[{stroke:tint,opacity:.95,transform:'scale(.52)'},
    {stroke:tint,opacity:0,transform:'scale(1.55)'}],{duration:440,easing:'ease-out'});
}
function activitySignal(source,kind,brief){
  if(!desktopMedia.matches||!cleanView()||document.hidden||mapMotion.moving||motionOff()||
    $('flowMode').value!=='live'||!diagramSession||diagramSession!==sessionIdentity())return;
  const tint=({success:'#6fffd7',error:'#ff858d',warning:'#ffce7a',start:'#7edaff',finish:'#b4d7eb'})[kind];
  if(!tint)return;
  const qwen=source==='Q1';
  const node=qwen?$('Q1Info')?.parentElement:viewNodes.get('G1');
  if(!node||node.closest('.is-hidden'))return;
  mapTween(node.querySelector('rect'),[{stroke:tint,strokeWidth:4},{}],{duration:600,easing:'ease-out'});
  if(!qwen){
    mapTween(node.querySelector('.job-wave'),[{stroke:tint,opacity:.9,transform:'scale(1)'},
      {stroke:tint,opacity:0,transform:'scale(1.1,1.28)'}],{duration:540,easing:'ease-out'});
    return;
  }
  if(kind==='warning')return;
  if(kind!=='start')return updateFlow.reply(tint,brief);
  mapTween($('qBranch')?.querySelector('.hub-port'),[{stroke:tint,strokeWidth:9},{}],{duration:360});
  mapTween(viewNodes.get('A2')?.querySelector('.hub-wave'),
    [{stroke:tint,opacity:1,transform:'scale(.2)'},{stroke:tint,opacity:0,transform:'scale(1)'}],
    {duration:500,easing:'ease-out'});
}
