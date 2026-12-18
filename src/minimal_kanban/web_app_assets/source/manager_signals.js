// Small SVG readouts belong to the panoramic projection only. Keep changes local
// to the existing nodes so polling cannot clear a selection or interrupt edits.
const signalTheme=document.createElement('style');
signalTheme.textContent=`
.panoramic #diagram .signals {pointer-events:none;font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}
.panoramic #diagram .signals text {fill:var(--readout)}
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
@media(prefers-reduced-motion:no-preference){
  body.clean.map-limited #diagram .node[data-signal=active] .module-mark{filter:none}
}
`;
document.head.append(signalTheme);

function paintSignals(){
  if(!wideGraph||!cleanView()||!diagramSession||diagramSession!==sessionIdentity())return;
  const gray='#c3d6e7';
  function attr(node,key,value){
    if(node.getAttribute(key)!==String(value))node.setAttribute(key,value);
  }
  function overlay(node,state){
    if(state)attr(node,'data-signal',state);
    else if(node.hasAttribute('data-signal'))node.removeAttribute('data-signal');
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
    if(el.style.getPropertyValue('--readout')!==color)el.style.setProperty('--readout',color);
    if(el.textContent===value)return;
    if(el.textContent)mapTween(el,[{opacity:.55},{opacity:1}],{duration:250});
    el.textContent=value;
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
}

function activitySignal(kind){
  if(!desktopMedia.matches||!cleanView()||document.hidden||motionOff()||
    $('flowMode').value!=='live'||!diagramSession||diagramSession!==sessionIdentity())return;
  const tint=({success:'#6fffa2',error:'#ff858d',warning:'#ffce7a',start:'#7edaff',finish:'#b4d7eb'})[kind];
  if(!tint)return;
  const node=viewNodes.get('G1');
  if(!node||node.closest('.is-hidden'))return;
  mapTween(node.querySelector('rect'),[{stroke:tint,strokeWidth:4},{}],{duration:600,easing:'ease-out'});
  mapTween(node.querySelector('.module-mark .glyph'),[{stroke:'#fff',strokeWidth:3.25},{}],
    {duration:500,easing:'ease-out'});
  mapTween(node.querySelector('.job-wave'),[{stroke:tint,opacity:.9,transform:'scale(1)'},
    {stroke:tint,opacity:0,transform:'scale(1.1,1.28)'}],{duration:540,easing:'ease-out'});
}
