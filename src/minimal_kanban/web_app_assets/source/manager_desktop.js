// Presentation coordinates for the standard infrastructure. Never pass these to mutations.
const wideCards={
  A4:[0,0,320,112], A5:[0,152,320,112], A1:[432,32,320,112],
  H2:[0,304,320,112], H1:[432,208,320,112],
  I2:[0,456,320,112], I1:[432,384,320,112],
  B3:[0,632,320,112], B1:[432,632,320,112],
  B2:[0,816,320,112], B4:[432,816,320,112], G1:[432,1000,320,112],
  A3:[840,448,288,112], D2:[840,640,320,144], D3:[840,856,320,144],
  D4:[852,708,296,64], D5:[852,924,296,64],
  A2:[1216,400,424,168], C2:[1248,680,320,112], C3:[1248,864,320,272],
  M1:[1728,224,336,112], M2:[2224,224,336,112], K1:[2720,224,320,112],
  D1:[1728,456,336,112], J1:[2224,456,336,112], F1:[2720,456,320,112],
  E1:[1648,680,1000,456], F2:[2720,792,320,232]
};
for(let i=0;i<4;i++)wideCards['C'+(i+4)]=[1260,936+i*48,296,44];
for(let i=0;i<3;i++)wideCards['F'+(i+3)]=[2732,864+i*48,296,44];
for(let i=0;i<13;i++){
  const row=i%7;
  wideCards['E'+(i+2)]=[i<7?1664:2176,776+row*40+(row>=3?32:0),456,36];
}
// Endpoints guard against assigning an old route to a repurposed relation.
// Optional last pair positions its badge on a clear stretch of wire.
const wideRoutes={
  L1:['A1','A2','M752 80 H1192 V352 H1280 V400',1040,80],
  L2:['A2','A3','M1216 512 H1128',1172,512],
  L3:['A3','B1','M840 536 H808 V600 H704 V632',752,600],
  L4:['B1','B2','M432 720 H376 V856 H320',376,784],
  L5:['B1','B3','M432 680 H320',376,680],
  L6:['B2','B4','M320 888 H432',376,888],
  L7:['B4','A2','M752 872 H792 V620 H1184 V544 H1216',792,760],
  L10:['A2','C2','M1408 568 V680',1408,628],
  L11:['C2','C3','M1408 792 V864',1408,828],
  L12:['A2','D1','M1640 512 H1728',1684,512],
  L14:['D1','E1','M1888 568 V680',1888,624],
  L15:['D1','F1','M2000 456 V400 H2880 V456',2392,400],
  L16:['D2','D3','M1000 784 V856',1000,820],
  L17:['E1','E2','M2148 680 V794 H2120'],
  L18:['E1','E4','M2156 680 V874 H2120'],
  L20:['E4','E6','M2120 874 H2148 V986 H2120'],
  L21:['E6','E5','M2120 986 H2148 V946 H2120'],
  L23:['E6','E11','M2120 986 H2148 V874 H2176'],
  L22:['E6','J1','M2120 986 H2136 V608 H2304 V568',2136,644],
  L24:['E11','J1','M2632 874 H2680 V624 H2480 V568',2584,624],
  L19:['F1','F2','M2880 568 V792',2880,680],
  L25:['D1','J1','M2064 512 H2224',2144,512],
  L26:['A2','G1','M1344 568 V624 H1200 V1056 H752',1200,824],
  L27:['C3','G1','M1248 1104 H752',1000,1104],
  L28:['G1','B1','M432 1056 H400 V736 H432',400,960],
  L29:['A2','H1','M1216 408 H1024 V264 H752',1024,344],
  L30:['H1','H2','M432 264 H376 V360 H320',376,312],
  L31:['E11','E10','M2176 864 H2160 V844 H2176'],
  L32:['E11','E10','M2176 884 H2140 V824 H2176'],
  L33:['A2','I1','M1216 472 H1176 V432 H752',904,432],
  L34:['I1','I2','M432 440 H376 V512 H320',376,480],
  L35:['A3','D2','M1000 560 V640',1000,584],
  L36:['C3','F2','M1488 1136 V1176 H2880 V1024',2152,1176],
  L37:['A1','A4','M432 72 H320',376,72],
  L38:['A1','A5','M432 104 H352 V208 H320',352,152],
  R1:['M1','M2','M2064 280 H2224',2144,280],
  R2:['M1','A2','M1728 280 H1560 V400',1560,344],
  K1R1:['M2','K1','M2560 280 H2720',2640,280]
};
const desktopMedia=matchMedia('(min-width:1280px)');
const panoramicMedia=matchMedia('(min-width:2000px) and (min-aspect-ratio:2/1)');
let wideGraph=null,standardMap=false;
function displayGraph(){return wideGraph||diagram}
function supportsWide(graph){
  if(graph.elements.length!==Object.keys(wideCards).length||graph.relations.length!==Object.keys(wideRoutes).length)return false;
  return graph.elements.every(n=>Object.hasOwn(wideCards,n.id)&&
    (n.parent||'')===({A4:'A1',A5:'A1',D4:'D2',D5:'D3',M2:'M1'}[n.id]||
       (/^E(?!1$)/.test(n.id)?'E1':/^C[4-7]$/.test(n.id)?'C3':/^F[3-5]$/.test(n.id)?'F2':'')))&&
    graph.relations.every(e=>wideRoutes[e.id]?.[0]===e.from&&wideRoutes[e.id][1]===e.to&&(e.route_mode!=='manual'||['L25','L36','L37','L38'].includes(e.id)));
}
// FNV-1a over sorted card bounds and manual paths, solely for recognizing
// shipped layouts. A personal arrangement always starts in original view.
function shippedLayout(graph){
  const rows=graph.elements.map(n=>[n.id,n.x,n.y,n.width,n.height].join(','));
  for(const e of graph.relations)if(e.route_mode==='manual')rows.push(e.id+','+e.path);
  let hash=2166136261;
  for(const c of rows.sort().join('|'))hash=Math.imul(hash^c.charCodeAt(0),16777619);
  // Current template, first portable layout, retained CRM 281.
  return [0x76e1c72e,0xf390db32,0x68a65858].includes(hash>>>0);
}
function wantsPanorama(){
  const choice=$('desktopLayout').value;
  return standardMap&&desktopMedia.matches&&cleanView()&&
    (choice==='wide'||choice==='aligned'||choice==='auto'&&panoramicMedia.matches&&shippedLayout(diagram));
}
function prepareDesktop(){
  standardMap=supportsWide(diagram);
  const setting=$('desktopLayout');
  setting.disabled=!standardMap;
  const wide=wantsPanorama();
  if(wide!==Boolean(wideGraph))previousCamera=null;
  document.body.classList.toggle('panoramic',wide);
  wideGraph=null;
  $('wideNodes').textContent=diagram.elements.length+' модулей';
  $('wideLinks').textContent=diagram.relations.length+' связей';
  if(!wide)return;
  // Optional projection only. Leave editor geometry and automatic layout intact.
  const aligned=setting.value==='aligned';
  const rows=aligned?{H1:296,H2:296,I1:456,I2:456,A1:72}: {};
  const routes=aligned?{
    L1:['M752 128 H1192 V352 H1280 V400',1040,128],
    L29:['M1216 408 H1024 V352 H752',1024,380],
    L30:['M432 352 H320',376,352],
    L33:['M1216 472 H1176 V428 H784 V512 H752',904,428],
    L34:['M432 512 H320',376,512],
    L37:['M432 104 H376 V56 H320',376,80],
    L38:['M432 152 H376 V208 H320',376,180]
  }:{};
  const elements=diagram.elements.map(n=>{
    const [x,y,width,height]=wideCards[n.id];
    return {...n,x,y:rows[n.id]??y,width,height};
  });
  const relations=diagram.relations.map(e=>{
    const [path,label_x,label_y]=routes[e.id]||wideRoutes[e.id].slice(2);
    return {...e,path,route_mode:'auto',label_x:label_x??2148,label_y:label_y??860};
  });
  wideGraph={...diagram,elements,relations,canvas:{width:3040,height:1176}};
}

// Geometry is explicit so every port, arrow and text box can be tested without a server write.
function decorateWide(g,n){
  const item=n.kind==='item',hub=n.id==='A2',tone=hub?'#61f0d2':color(n);
  const chip=g.querySelector('.code-badge'),code=g.querySelector('.code-big,.code-small');
  if(item){
    chip.setAttribute('x',9);
    const title=g.querySelectorAll('.title-small');
    if(title.length===1)title[0].setAttribute('y',n.height/2+5);
    return;
  }
  const title=g.querySelector('.title-main'),sub=g.querySelector('.sub');
  const shell=['C3','D2','D3','E1','F2'].includes(n.id);
  const icon=g.querySelector('.node-icon');
  icon?.remove();
  const glyph=icons[n.icon]||icons[({A2:'terminal',B4:'bell',M1:'person',M2:'gear',F2:'cart',C3:'people'})[n.id]]||icons.box;
  const mark=S('g',{class:'module-mark',transform:'translate(16 '+(shell?12:hub?24:16)+')'});
  const side=hub?56:40;
  mark.append(S('rect',{width:side,height:side,rx:11,fill:tone,'fill-opacity':.105}),
    S('path',{d:glyph,transform:hub?'translate(11 11) scale(1.22)':'translate(9 9) scale(.8)',stroke:tone,'stroke-width':1.9,'stroke-linecap':'round','stroke-linejoin':'round',fill:'none'}));
  g.append(mark);
  const x=hub?88:68;
  chip.setAttribute('x',x);chip.setAttribute('y',hub?24:12);
  code.setAttribute('x',x+6);code.setAttribute('y',hub?42:30);
  title.setAttribute('x',x);title.setAttribute('y',shell?53:hub?78:57);
  const room=n.id==='E1'?405:n.width-x-15;
  const size=hub?28:19;
  title.style.fontSize=Math.min(size,size*room/labelWidth(n.title,size))+'px';
  if(sub){
    sub.setAttribute('x',18);sub.setAttribute('y',hub?112:88);
    sub.removeAttribute('textLength');
    if(labelWidth(sub.textContent,14)>n.width-34)sub.setAttribute('textLength',n.width-34);
  }
  if(hub){
    const orbit=S('g',{transform:'translate(350 78)',class:'hub-orbit'});
    for(const r of [23,38,54])orbit.append(S('circle',{r,stroke:tone,'stroke-opacity':.34,fill:'none'}));
    const outer=S('g',{class:'outer-dots'}),inner=S('g',{class:'inner-dots'});
    for(let i=0;i<6;i++){
      const a=i*Math.PI/3,r=[54,38,23][i%3];
      (r===54?outer:inner).append(S('circle',{cx:r*Math.cos(a),cy:r*Math.sin(a),r:3,fill:tone}));
    }
    orbit.append(outer,inner,S('circle',{class:'core',r:7,fill:tone}),
      S('circle',{class:'hub-wave',r:56,fill:'none',stroke:tone,'stroke-width':2,opacity:0}));
    g.append(orbit);
  }
  if(n.id==='E1'){
    for(const [x,y,text] of [[20,86,'01   Автомобиль и подбор'],[20,238,'02   Замены и обслуживание'],[532,86,'03   Предложения и цены'],[532,238,'04   Работы и диагностика']]){
      g.append(S('text',{x,y,class:'section-caption'},text));
    }
    const detail=S('g',{class:'structure-button',role:'button',tabindex:0,transform:'translate(530 370)','aria-label':'Структура E1'});
    detail.append(S('rect',{width:452,height:40,rx:8}),S('text',{x:226,y:26,'text-anchor':'middle'},'Внутренние связи   ↗'));
    detail.onclick=e=>{e.stopPropagation();showGroup('E1')};
    detail.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();detail.onclick(e)}};
    g.append(detail);
  }
}
function decorateZones(stage){
  const backdrop=S('g',{class:'regions','pointer-events':'none'});
  const regions=[
    [1728,211,'УПРАВЛЕНИЕ'],[824,$('desktopLayout').value==='aligned'?328:238,'КОММУНИКАЦИИ'],[2720,432,'МАГАЗИН'],[840,1040,'ЗНАНИЯ И ПАМЯТЬ']
  ];
  for(const [x,y,text] of regions)if(text)backdrop.append(S('text',{x,y,class:'zone-title'},text));
  const zones=[
    [-24,-24,800,304,'#72bdee'],[824,624,352,392,'#ae93d6'],
    [1704,184,1360,176,'#86bcdc'],[2696,432,368,616,'#7ce5b5'],
    [1224,656,368,504,'#ffd373'],[1624,656,1048,504,'#ff9e9a']
  ];
  for(const [x,y,width,height,tone] of zones){
    backdrop.append(S('rect',{x,y,width,height,rx:24,fill:tone,'fill-opacity':.026,stroke:tone,'stroke-opacity':.095}));
  }
  stage.append(backdrop);
}

let cameraFrame=0,previousCamera=null,settleTimer=0,painted=null;
const motionOff=()=>matchMedia('(prefers-reduced-motion:reduce)').matches||$('flowMode').value==='static';
function stopCamera(){
  cancelAnimationFrame(cameraFrame);
  cameraFrame=0;
}
function cameraPose(){return {x:offsetX,y:offsetY,k:scale}}
function moveCamera(goal,duration=280){
  stopCamera();
  const from=cameraPose(),start=performance.now();
  function tick(now){
    const f=duration?Math.min(1,Math.max(0,(now-start)/duration)):1;
    const t=1-(1-f)**3;
    offsetX=from.x+(goal.x-from.x)*t;
    offsetY=from.y+(goal.y-from.y)*t;
    scale=from.k+(goal.k-from.k)*t;
    if(f<1)cameraFrame=requestAnimationFrame(tick);
    else{cameraFrame=0}
    transform(f<1);
    if(f===1)rememberView();
  }
  if(!duration||motionOff()||!wideGraph){duration=0;tick(start)}
  else cameraFrame=requestAnimationFrame(tick);
}
function wideFit(animate=false){
  const viewport=$('viewport'),w=viewport.clientWidth-desktopInset(),h=viewport.clientHeight;
  const k=Math.max(.12,Math.min((w-128)/3088,(h-204)/1200,1.02));
  previousCamera=null;
  const x=w/2-1520*k,y=h/2-588*k;
  moveCamera({x,y,k},animate&&(scale!==k||offsetX!==x||offsetY!==y)?300:0);
}
function wideFocus(type,obj){
  const vp=$('viewport'),w=vp.clientWidth-desktopInset(),h=vp.clientHeight;
  const nodes=type==='element'?[obj]:[byId.get(obj.from),byId.get(obj.to)];
  // Keep the hub and the entire first hop visible, including G1 at the bottom.
  if(type==='element'&&obj.id==='A2'){
    for(const e of wideGraph.relations){
      if(e.from===obj.id||e.to===obj.id)nodes.push(byId.get(e.from===obj.id?e.to:e.from));
    }
  }
  const points=nodes.flatMap(n=>[{x:n.x,y:n.y},{x:n.x+n.width,y:n.y+n.height}]);
  if(type==='relation')points.push(...routeSegments(obj.path).flat());
  const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
  const l=Math.min(...xs),r=Math.max(...xs),top=Math.min(...ys),bottom=Math.max(...ys);
  const k=Math.max(.12,Math.min(1.45,(w-160)/(r-l),(h-208)/(bottom-top)));
  moveCamera({x:w/2-(l+r)*k/2,y:h/2-(top+bottom)*k/2,k});
}
function desktopPanelChanged(){
  if(!wideGraph||!cleanView())return;
  if(!desktopInset()){
    if(previousCamera)moveCamera(previousCamera,220);
    previousCamera=null;
    return;
  }
  if(!previousCamera)previousCamera=cameraPose();
  if(inspected){
    const obj=inspected.type==='element'?byId.get(inspected.id):wideGraph.relations.find(e=>e.id===inspected.id);
    if(obj)wideFocus(inspected.type,obj);
  }
}
// Reuse the last crisp SVG layer between wheel/drag frames. Commit the exact
// SVG matrix when the gesture settles, keeping DOM hit testing and focus.
function paintStage(moving){
  const stage=$('stage'),layer=$('cameraLayer');
  clearTimeout(settleTimer);
  if(!stage)return;
  mapMotion.travel(moving);
  if(moving&&desktopMedia.matches&&cleanView())settleTimer=setTimeout(()=>transform(),160);
  if(moving&&cleanView()&&panoramicMedia.matches&&painted?.stage===stage){
    cameraPreview.show(painted);
    const ratio=scale/painted.k;
    layer.style.transform='translate3d('+(offsetX-painted.x*ratio)+'px,'+(offsetY-painted.y*ratio)+'px,0) scale('+ratio+')';
    return;
  }
  cameraPreview.hide();
  layer.style.transform='';
  stage.setAttribute('transform',`translate(${offsetX} ${offsetY}) scale(${scale})`);
  painted={stage,...cameraPose()};
  const gridPlane=Boolean(wideGraph||panoramicMedia.matches&&cleanView());
  $('viewport').classList.toggle('grid-plane',gridPlane);
  if(gridPlane){
    const vp=$('viewport'),grid=32*scale*2**Math.round(Math.log2(1/scale));
    vp.style.setProperty('--grid',grid+'px');
    vp.style.setProperty('--grid-x',((offsetX-grid/2+64)%grid)+'px');
    vp.style.setProperty('--grid-y',((offsetY-grid/2+64)%grid)+'px');
  }
  if(cleanView())syncMiniVisibility();
  if(!moving)mapMotion.flash();
}
$('motionSetting').onclick=()=>{
  settingsOpen(true);
  $('flowMode').focus();
};
function updateMotionLabel(){
  const caption=$('motionSetting').querySelector('span');
  const text=$('flowMode').selectedOptions[0]?.textContent||'Потоки';
  if(caption.textContent!==text)caption.textContent=text;
}
let manualMini=false;
document.addEventListener('keydown',e=>{
  if(!desktopMedia.matches||!cleanView()||!diagram||gesture||pan||e.defaultPrevented||e.altKey||
    document.querySelector('dialog[open]')||e.target.closest('input,textarea,select,[contenteditable=true]'))return;
  const key=e.key.toLowerCase();
  if((e.ctrlKey||e.metaKey)&&key==='k'){
    e.preventDefault();$('mapQuery').focus();$('mapQuery').select();return;
  }
  if(e.ctrlKey||e.metaKey)return;
  if(key==='f'){if(e.shiftKey)$('fullView').click();else $('mapFit').click()}
  else if(key==='a')$('viewHub').click();
  else if(key==='1')$('mapScale').click();
  else if(key==='m'){
    const show=$('miniMap').hasAttribute('hidden');
    manualMini=show;$('viewMini').checked=show;$('miniMap').toggleAttribute('hidden',!show);rememberView();
  }else return;
  e.preventDefault();
});
