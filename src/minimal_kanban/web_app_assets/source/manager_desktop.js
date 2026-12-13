// Presentation coordinates for the standard infrastructure. Never pass these to mutations.
const wideCards={
  A4:[0,0,336,128], A5:[0,160,336,128], A1:[416,80,336,128],
  H2:[0,336,336,128], H1:[416,336,336,128],
  I2:[0,496,336,128], I1:[416,496,336,128],
  B3:[0,672,336,128], B1:[416,672,336,128],
  B2:[0,848,336,128], B4:[416,848,336,128], G1:[416,1048,336,128],
  A3:[832,480,336,128], D2:[832,688,336,168], D3:[832,904,336,168],
  D4:[844,766,312,76], D5:[844,982,312,76],
  A2:[1248,416,456,192], C2:[1304,704,336,128], C3:[1304,896,336,296],
  M1:[1792,232,352,128], M2:[2304,232,352,128], K1:[2816,232,336,128],
  D1:[1792,480,352,128], J1:[2304,480,352,128], F1:[2816,480,336,128],
  E1:[1696,704,1048,512], F2:[2816,856,336,248]
};
for(let i=0;i<4;i++)wideCards['C'+(i+4)]=[1316,972+i*52,312,48];
for(let i=0;i<3;i++)wideCards['F'+(i+3)]=[2828,936+i*52,312,48];
for(let i=0;i<13;i++){
  const row=i%7;
  wideCards['E'+(i+2)]=[i<7?1712:2240,808+row*50+(row>=3?32:0),472,44];
}
// Endpoints and optional badge centres are part of the read-only projection.
const wideRoutes={
  L1:['A1','A2','M752 144 H1200 V376 H1312 V416',1024,144],
  L2:['A2','A3','M1248 544 H1168',1208,544],
  L3:['A3','B1','M832 560 H800 V640 H688 V672',744,640],
  L4:['B1','B2','M416 768 H368 V888 H336',368,824],
  L5:['B1','B3','M416 728 H336',376,728],
  L6:['B2','B4','M336 936 H416',376,936],
  L7:['B4','A2','M752 912 H784 V656 H1192 V576 H1248',784,792],
  L10:['A2','C2','M1476 608 V704',1476,656],
  L11:['C2','C3','M1472 832 V896',1472,864],
  L12:['A2','D1','M1704 544 H1792',1748,544],
  L14:['D1','E1','M1968 608 V704',1968,656],
  L15:['D1','F1','M2080 480 V416 H2984 V480',2504,416],
  L16:['D2','D3','M1000 856 V904',1000,880],
  L17:['E1','E2','M2212 704 V830 H2184'],
  L18:['E1','E4','M2220 704 V930 H2184'],
  L20:['E4','E6','M2184 930 H2212 V1044 H2184'],
  L21:['E6','E5','M2184 1044 H2212 V994 H2184'],
  L23:['E6','E11','M2184 1044 H2212 V930 H2240'],
  L22:['E6','J1','M2184 1044 H2212 V648 H2384 V608',2212,664],
  L24:['E11','J1','M2712 930 H2776 V664 H2576 V608',2648,664],
  L19:['F1','F2','M2984 608 V856',2984,744],
  L25:['D1','J1','M2144 544 H2304',2224,544],
  L26:['A2','G1','M1360 608 V648 H1216 V1104 H752',1216,840],
  L27:['C3','G1','M1304 1152 H752',992,1152],
  L28:['G1','B1','M416 1112 H392 V784 H416',392,1016],
  L29:['A2','H1','M1248 448 H1024 V400 H752',912,400],
  L30:['H1','H2','M416 400 H336',376,400],
  L31:['E11','E10','M2240 920 H2224 V890 H2240'],
  L32:['E11','E10','M2240 940 H2208 V870 H2240'],
  L33:['A2','I1','M1248 504 H1192 V464 H776 V560 H752',920,464],
  L34:['I1','I2','M416 560 H336',376,560],
  L35:['A3','D2','M1096 608 V688',1096,630],
  L36:['C3','F2','M1544 1192 V1256 H2984 V1104',2240,1256],
  L37:['A1','A4','M416 120 H376 V64 H336',376,92],
  L38:['A1','A5','M416 176 H376 V224 H336',376,200],
  R1:['M1','M2','M2144 296 H2304',2224,296],
  R2:['M1','A2','M1792 296 H1616 V416',1616,352],
  K1R1:['M2','K1','M2656 296 H2816',2736,296]
};
const desktopMedia=matchMedia('(min-width:1280px)');
const panoramicMedia=matchMedia('(min-width:1850px) and (min-height:900px)');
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
    (choice==='wide'||choice==='auto'&&panoramicMedia.matches&&shippedLayout(diagram));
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
  // All coordinates below are transient. Never write the projection to the editor.
  const elements=diagram.elements.map(n=>{
    const [x,y,width,height]=wideCards[n.id];
    return {...n,x,y,width,height};
  });
  const relations=diagram.relations.map(e=>{
    const [path,label_x,label_y]=wideRoutes[e.id].slice(2);
    return {...e,path,route_mode:'auto',label_x:label_x??2212,label_y:label_y??880};
  });
  wideGraph={...diagram,elements,relations,canvas:{width:3152,height:1256}};
}

// Geometry is explicit so every port, arrow and text box can be tested without a server write.
function decorateWide(g,n){
  const item=n.kind==='item',hub=n.id==='A2',tone=hub?'#61f0d2':color(n);
  const chip=g.querySelector('.code-badge'),code=g.querySelector('.code-big,.code-small');
  if(item){
    const titles=g.querySelectorAll('.title-small');
    for(const extra of [...titles].slice(1))extra.remove();
    const symbol=icons[n.icon]||mapMarks[itemMarks[n.id]]?.[1];
    const spare=n.width-labelWidth(n.title,16,550)-(modeFor(n)==='none'?12:36);
    const x=symbol&&n.width>300&&(spare>=82||spare<60)?82:60;
    if(x===82)g.append(S('path',{class:'item-mark',d:symbol,stroke:tone,fill:'none','stroke-width':2,
      'stroke-linecap':'round','stroke-linejoin':'round',transform:'translate(54 '+(n.height/2-9)+') scale(.64)'}));
    const room=n.width-x-(modeFor(n)==='none'?12:36);
    const count=mapLines(n.title,room,16,550).length;
    mapTitle(titles[0],n.title,x,n.height/2+6-(count-1)*9,room,16,550,18);
    code.setAttribute('x',12);
    return;
  }
  const title=g.querySelector('.title-main'),sub=g.querySelector('.sub');
  const shell=['C3','D2','D3','E1','F2'].includes(n.id);
  const icon=g.querySelector('.node-icon');
  icon?.remove();
  const inset=!sub&&!shell&&!hub&&n.id!=='G1'?22:0;
  cardDepth(g,n.width,n.height);
  g.append(moduleMark(n,tone,hub?56:46,16,hub?23:12+inset));
  const x=hub?88:n.id==='E1'?70:76;
  chip.setAttribute('x',x);chip.setAttribute('y',hub?24:12+inset);
  code.setAttribute('x',x+6);code.setAttribute('y',hub?42:30+inset);
  const size=hub?31:19,weight=hub?700:650;
  const room=n.width-x-(hub?150:n.id==='E1'?538:14);
  const lines=mapLines(n.title,room,size,weight);
  const top=hub?89:shell?55:(lines.length>1?55:64)+inset;
  mapTitle(title,n.title,x,top,room,size,weight,22);
  if(sub)mapTitle(sub,n.lines[0],18,hub?145:107,n.width-36,14.5,450,17);
  if(hub){
    const orbit=S('g',{transform:'translate(374 90)',class:'hub-orbit'});
    for(const r of [25,43,62])orbit.append(S('circle',{r,stroke:tone,'stroke-opacity':.34,fill:'none'}));
    const outer=S('g',{class:'outer-dots'}),inner=S('g',{class:'inner-dots'});
    for(let i=0;i<6;i++){
      const a=i*Math.PI/3,r=[62,43,25][i%3];
      const particle=S('g',{transform:'rotate('+(a*180/Math.PI)+')'});
      for(let j=5;j>=0;j--)particle.append(S('circle',{cx:r,cy:0,r:j?2.2-j*.27:3.4,
        transform:'rotate('+(j*(r===62?-4:6))+')',opacity:j ? .48-j*.08 : 1,fill:j?tone:'#acfff0'}));
      (r===62?outer:inner).append(particle);
    }
    orbit.append(outer,inner,S('circle',{class:'core',r:10,fill:'url(#energy)'}),
      S('circle',{class:'hub-wave',r:64,fill:'none',stroke:tone,'stroke-width':2,opacity:0}));
    g.append(orbit);
  }
  if(n.id==='E1'){
    for(const [x,y,text] of [[20,94,'01   Автомобиль и подбор'],[20,276,'02   Замены и обслуживание'],[548,94,'03   Предложения и цены'],[548,276,'04   Работы и диагностика']]){
      g.append(S('text',{x,y,class:'section-caption'},text));
    }
    const detail=S('g',{class:'structure-button',role:'button',tabindex:0,transform:'translate(544 440)','aria-label':'Структура E1'});
    detail.append(S('rect',{width:472,height:44,rx:8}),S('text',{x:236,y:28,'text-anchor':'middle'},'Внутренние связи   ↗'));
    detail.onclick=e=>{e.stopPropagation();showGroup('E1')};
    detail.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();detail.onclick(e)}};
    g.append(detail);
  }
}
function decorateZones(stage){
  const backdrop=S('g',{class:'regions','pointer-events':'none'});
  const zones=[
    [-16,-40,784,346,'#65c8ff','ИНСТРУКЦИИ','A1'],
    [1776,192,1392,184,'#86bcdc','УПРАВЛЕНИЕ','M1'],
    [2800,440,368,688,'#65d8ab','МАГАЗИН','F2'],
    [816,660,368,428,'#b79af5','ЗНАНИЯ И ПАМЯТЬ','D2'],
    [1288,664,368,544,'#eabb63','CRM','C3'],
    [1680,664,1080,568,'#f18f9b','АВТОМОБИЛЬНЫЕ ДАННЫЕ','E1'],
    [-16,634,784,562,'#65c8ff','TELEGRAM И АВТОМАТИЗАЦИИ','B1']
  ];
  for(const [x,y,width,height,tone,label,id] of zones){
    const group=S('g',{transform:'translate('+x+' '+y+')'});
    group.append(S('rect',{width,height,rx:22,fill:tone,'fill-opacity':.036,stroke:tone,'stroke-opacity':.16}),
      S('path',{d:mapMarks[id][1],transform:'translate(16 7) scale(.62)',stroke:tone,'stroke-width':2,fill:'none'}),
      S('text',{x:42,y:21,class:'zone-title'},label));
    backdrop.append(group);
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
function moveCamera(goal,duration=380){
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
function wideFitScale(w,h){
  return Math.max(.12,Math.min((w-128)/3184,(h-164)/1296,1.02));
}
function wideFit(animate=false){
  const viewport=$('viewport'),w=viewport.clientWidth-desktopInset(),h=viewport.clientHeight;
  const k=wideFitScale(w,h);
  previousCamera=null;
  const x=w/2-1576*k,y=h/2-608*k;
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
    vp.style.setProperty('--grid-fade',String(Math.min(.85,scale*.85)));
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
