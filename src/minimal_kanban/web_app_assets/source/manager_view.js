// Read-only projection. No presentation state is written to the graph or the editor.
const groupNames={A:'Агент',B:'Telegram',C:'CRM',D:'Знания',E:'Автомобильные данные',F:'Магазин',G:'Автоматизации',H:'Соцсети',I:'Почта',J:'Исследования',K:'Сайт',M:'Управление',Q:'Qwen'};
const viewFields=['desktopLayout','flowMode','viewDetail','viewGroup','viewStatus','viewLinks','viewLabels','viewMini'];
let foldChoices=new Map(),viewNodes=new Map(),viewEdges=new Map(),families=new Map(),byId=new Map();
let viewStamp='',viewBounds,saveTimer,viewUser='',viewKey='',expandedTrail=false;
const cleanView=()=>document.body.classList.contains('clean');
const familyKey=n=>groupNames[n.id[0]]?n.id[0]:n.group||n.id[0];
const modeFor=n=>n.indicator_mode||(n.id==='G1'?'automation':n.indicator&&n.indicator!=='off'?'manual':'none');
function stateFor(n){
  const mode=modeFor(n);
  return mode==='automation'?automationState:mode==='none'?'none':n.indicator_state||n.indicator||'green';
}
function level(){
  if(!cleanView())return 'edit';
  const detail=$('viewDetail').value;
  return detail!=='auto'?detail:scale<.55?'overview':scale<.8?'structure':scale<=1.1?'work':'full';
}
function folded(id){
  if(!cleanView()||!families.has(id))return false;
  // Folding a single child in a small drawing makes its only entry unreachable.
  const compact=level()==='overview'&&($('viewDetail').value!=='auto'||byId.size>12||families.get(id).length>1);
  return foldChoices.get(id)??compact;
}
function viewRoot(id){
  const parent=byId.get(id)?.parent;
  return parent&&folded(parent)?parent:id;
}
function directionSign(edge){
  return ({reverse:'←',both:'↔',none:'—',forward:'→'})[edge.direction]||'→';
}
function foldControl(g,node,children){
  const fold=S('g',{class:'fold',tabindex:0,role:'button',transform:'translate('+(node.width-65-(modeFor(node)==='none'?0:28))+' 5)'});
  fold.append(S('rect',{width:57,height:28,rx:7}),S('text',{x:28,y:20,'text-anchor':'middle'}));
  fold.addEventListener('click',event=>{
    event.stopPropagation();
    foldChoices.set(node.id,!folded(node.id));
    clearInspector();
    syncView(true);
  });
  fold.addEventListener('keydown',e=>{
    if(['Enter',' '].includes(e.key)){
      e.stopPropagation();e.preventDefault();fold.dispatchEvent(new MouseEvent('click'));
    }
  });
  g.append(fold);
  const overview=S('g',{class:'fold-info'});
  if(node.height>=150){
    const categories={E2:'Автомобиль и подбор',E5:'Замены и обслуживание',E9:'Предложения и цены',E12:'Работы и диагностика'};
    const rows=children.filter(n=>node.id!=='E1'||Object.hasOwn(categories,n.id));
    const limit=Math.min(rows.length,Math.floor((node.height-76)/36));
    const gap=Math.min(102,(node.height-76)/Math.max(1,limit));
    rows.slice(0,limit).forEach((child,i)=>{
      const name=node.id==='E1'?categories[child.id]:child.title;
      const size=Math.min(node.width>=400?27:23,20*(node.width-30)/labelWidth(name,20));
      overview.append(S('text',{class:'group-count',x:14,y:78+(i+.5)*gap,'font-size':size},name));
    });
  }
  g.append(overview);
  if(!wideGraph&&node.height>=160&&node.width>=170){
    const detail=S('g',{class:'inner-view',role:'button',tabindex:0,'aria-label':'Структура '+node.id,
      transform:'translate(16 '+(node.height-49)+')'});
    const room=node.height-Math.max(...children.map(n=>n.y+n.height-node.y));
    if(room<46)return;
    detail.append(S('rect',{width:node.width-32,height:36,rx:8}),
      S('text',{x:(node.width-32)/2,y:25,'text-anchor':'middle'},'Структура  ↗'));
    detail.onclick=e=>{e.stopPropagation();showGroup(node.id)};
    detail.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();e.stopPropagation();detail.onclick(e)}};
    g.append(detail);
  }
}
function rebuildView(){
  const stage=$('stage');
  if(viewUser!==diagramSession&&cleanView())restoreView().finally(mapMotion.open);
  viewStamp='';
  families=new Map();
  byId=new Map(displayGraph().elements.map(n=>[n.id,n]));
  for(const n of displayGraph().elements){
    if(!n.parent)continue;
    if(!families.has(n.parent))families.set(n.parent,[]);
    families.get(n.parent).push(n);
  }
  viewNodes=new Map([...stage.querySelectorAll('.node[data-type]')].map(g=>[g.dataset.id,g]));
  viewEdges=new Map([...stage.querySelectorAll('.edge[data-type]')].map(g=>[g.dataset.id,g]));
  for(const [id,g] of viewNodes){
    const n=byId.get(id),parent=byId.get(n.parent);
    g.querySelectorAll(':scope > .inner-view,:scope > .fold,:scope > .fold-info,:scope > .mini-title,:scope > .technical,:scope > title').forEach(child=>child.remove());
    g.style.setProperty('--tone',n.id==='A2'?'#69efd5':color(n));
    if(n.height>=105&&!families.has(id)){
      const count=displayGraph().relations.filter(e=>e.from===id||e.to===id).length;
      const code=g.querySelector('.code-big');
      const inset=id==='A2'?180:42; // Keep full-detail counts clear of the orbit.
      const position=wideGraph?{x:n.width-inset,y:Number(code.getAttribute('y'))}:{x:12,y:n.height-10};
      g.append(S('text',{class:'technical',...position},'Связей · '+count));
    }
    g.classList.toggle('has-shell',families.has(id));
    if(parent&&n.x>=parent.x&&n.y>=parent.y&&n.x+n.width<=parent.x+parent.width&&n.y+n.height<=parent.y+parent.height){
      g.classList.add('in-shell');
    }
    if(families.has(id)){
      foldControl(g,n,families.get(id));
      g.querySelector('.node-icon')?.remove();
    }
    if(!desktopMedia.matches||!cleanView())g.prepend(S('title',{},id+' · '+n.title));
    if(!n.parent||n.kind!=='item'){
      const label=S('text',{class:'mini-title',x:n.width/2,y:Math.min(65,n.height*.65),'text-anchor':'middle'});
      g.append(label);
    }
  }
  $('viewHub').disabled=!byId.has('A2');
  const select=$('viewGroup'),current=select.value;
  const groups=new Set(displayGraph().elements.map(familyKey));
  if(qwenAnchor())groups.add('Q');
  select.replaceChildren(new Option('Все группы',''));
  for(const key of [...groups].sort())select.add(new Option(key+' · '+(groupNames[key]||key),key));
  select.value=groups.has(current)?current:'';
  for(const edge of displayGraph().relations){
    const g=viewEdges.get(edge.id);
    const wire=g.querySelector('.wire');
    const route=smoothWire(edge);
    wire.setAttribute('d',route);
    if(wideGraph&&!(edge.from.startsWith('E')&&edge.to.startsWith('E'))&&!g.querySelector('.link-port')){
      const segments=routeSegments(edge.path);
      wire.before(S('path',{class:'conduit',d:route}));
      // Put the sockets just outside card faces, clear of the arrowheads.
      for(const [point,other] of [segments[0],[...segments.at(-1)].reverse()]){
        const gap=4/Math.max(1,Math.hypot(other.x-point.x,other.y-point.y));
        g.append(S('circle',{class:'link-port',cx:point.x+(other.x-point.x)*gap,
          cy:point.y+(other.y-point.y)*gap,r:3.5,stroke:color(edge)}));
      }
    }
    g.classList.add(({reverse:'reverse',both:'bidirectional',none:'no-arrow'})[edge.direction]||'forward');
    if(edge.kind!=='event'){
      g.classList.toggle('control',['R1','R2','K1R1','L26'].includes(edge.id));
      g.classList.toggle('info',['L1','L35','L37','L38'].includes(edge.id));
    }
    // A straight SVG line has zero bounding height or width. Give active
    // unlabelled links a visible midpoint and a focusable area.
    if(!g.querySelector('text,.flow-point')&&/^M[\d. -]+[HV][\d.-]+$/.test(edge.path)){
      const [[a,b]]=routeSegments(edge.path);
      const point={x:(a.x+b.x)/2,y:(a.y+b.y)/2};
      g.append(S('circle',{class:'flow-point',cx:point.x,cy:point.y,r:4,fill:color(edge)}));
    }
    if(!g.querySelector('text')&&$('viewLabels').checked){
      const path=g.querySelector('.hit');
      const point=wideGraph&&wideRoutes[edge.id].length===5
        ?{x:edge.label_x,y:edge.label_y}:path.getPointAtLength(path.getTotalLength()/2);
      const width=Math.max(38,edge.id.length*8+12);
      if(g.querySelector('.extra-id'))continue;
      const badge=S('g',{class:'extra-id'});
      badge.append(S('rect',{x:point.x-width/2,y:point.y-13,width,height:26,rx:6}),S('text',{x:point.x,y:point.y+5,'text-anchor':'middle'},edge.id));
      g.append(badge);
    }
  }
  drawNetwork();
  buildMiniMap();
  if($('groupMap').open){
    const {id,edges}=$('groupMap').dataset;
    const keys=edges&&new Set(JSON.parse(edges));
    showGroup(id,keys?displayGraph().relations.filter(e=>keys.has(e.id)):null);
  }
}
function smoothWire(edge){
  if(edge.route_mode==='manual'||/[CQL]/.test(edge.path))return edge.path;
  const lines=routeSegments(edge.path);
  if(lines.length<2)return edge.path;
  let d='M'+lines[0][0].x+' '+lines[0][0].y;
  for(let i=1;i<lines.length;i++){
    const [a,b]=lines[i-1],c=lines[i][1];
    const len=(p)=>Math.hypot(p.x-b.x,p.y-b.y);
    const radius=Math.min(wideGraph?18:14,len(a)/3,len(c)/3);
    if(!radius)continue;
    const trim=p=>(b.x+(p.x-b.x)*radius/len(p))+' '+(b.y+(p.y-b.y)*radius/len(p));
    d+=' L'+trim(a)+' Q'+b.x+' '+b.y+' '+trim(c);
  }
  const end=lines.at(-1)[1];
  return d+' L'+end.x+' '+end.y;
}
function adaptTitle(g,n,detail){
  const mini=g.querySelector('.mini-title');
  if(!mini)return;
  const terse=detail==='overview'||(!wideGraph&&detail==='structure');
  if(!terse){
    if(g.classList.contains('adaptive')){
      for(const el of g.querySelectorAll('[data-rest-y]'))el.setAttribute('y',el.dataset.restY);
      g.classList.remove('adaptive','short-card','only-id');
    }
    return;
  }
  if(wideGraph){
    const code=g.querySelector('.code-big'),chip=g.querySelector('.code-badge');
    for(const el of [code,chip])if(el)el.dataset.restY??=el.getAttribute('y');
    code?.setAttribute('y',30);
    chip?.setAttribute('y',12);
  }
  const topRow=n.height>=65;
  const limit=Math.max(1,n.width-(topRow?20:modeFor(n)==='none'?16:52));
  const onlyCode=scale<.35;
  const size=onlyCode?Math.min(54,n.height*.55):n.id==='A2'?26:n.height<80?17:20;
  const candidate=onlyCode?n.id:n.title;
  const lines=mapLines(candidate,limit,size,650);
  const group=g.classList.contains('folded')&&n.height>=160;
  const center=group&&!onlyCode?58:n.height/2+size*.34;
  const leading=size+2;
  const showCode=topRow&&n.height>=36+lines.length*leading;
  const start=center-(lines.length-1)*leading/2;
  const first=onlyCode||!showCode?start:Math.max(36+size,start);
  mapTitle(mini,candidate,n.width/2,first,limit,size,650,leading);
  g.classList.toggle('adaptive',terse&&n.kind!=='item');
  g.classList.toggle('short-card',!showCode);
  g.classList.toggle('only-id',candidate===n.id);
}
const labelWidths=new Map();
function labelWidth(value,size,weight=650){
  const key=weight+' '+size+' '+value;
  if(!labelWidths.has(key)){
    labelContext.font=weight+' '+size+'px Inter,"Segoe UI",Arial,sans-serif';
    if(labelWidths.size>=900)labelWidths.clear();
    labelWidths.set(key,labelContext.measureText(value).width);
  }
  return labelWidths.get(key);
}
let detailTimer,lastViewScale;
function syncView(force=false){
  if(!diagram||!$('stage'))return;
  updateMotionLabel();
  const detail=level(),editing=detail==='edit';
  // Pan and continuous zoom should not rebuild bundles or remeasure SVG text.
  const compact=cleanView()&&scale<.35;
  $('diagram').classList.toggle('compact-overview',compact);
  if(!force&&viewStamp===detail){
    positionMiniMap();
    if(lastViewScale!==scale){
      lastViewScale=scale;
      clearTimeout(detailTimer);
      detailTimer=setTimeout(()=>{
        if(!diagram||detail!==level())return;
        if(detail==='overview'||detail==='structure'){
          for(const [id,g] of viewNodes)if(!g.classList.contains('is-hidden'))adaptTitle(g,byId.get(id),detail);
        }
        rememberView();
      },120);
    }
    return;
  }
  clearTimeout(detailTimer);
  lastViewScale=scale;
  viewStamp=detail;
  const board=$('diagram'),category=$('viewGroup').value,status=$('viewStatus').value;
  $('viewSettings').classList.toggle('filtered',Boolean(category||status||!$('viewLinks').checked));
  const visible=new Set();
  const matchesNode=n=>(!category||familyKey(n)===category)&&(!status||stateFor(n)===status);
  board.classList.toggle('terse',detail==='overview'||detail==='structure');
  board.dataset.detail=detail;
  if(!wideGraph)$('viewport').style.setProperty('--grid',Math.max(15,Math.min(38,25*Math.sqrt(scale)))+'px');
  for(const [id,g] of viewNodes){
    const n=byId.get(id),children=families.get(id)||[];
    const fold=folded(id);
    const filtered=!matchesNode(n)&&!children.some(matchesNode);
    const hide=!editing&&(folded(n.parent)||filtered)&&!g.classList.contains('inspected');
    if(!hide)visible.add(id);
    const revealed=!hide&&g.classList.contains('is-hidden');
    g.classList.toggle('is-hidden',hide);
    if(revealed&&wideGraph&&n.parent){
      const index=families.get(n.parent).indexOf(n);
      mapTween(g,[{opacity:0},{}],{duration:240,delay:Math.min(12,index)*14,fill:'backwards',easing:'ease-out'});
    }
    g.classList.toggle('folded',fold);
    if(children.length){
      const button=g.querySelector('.fold');
      button.querySelector('text').textContent=children.length+(fold?' +':' −');
      button.setAttribute('aria-label',(fold?'Раскрыть ':'Свернуть ')+id);
      button.setAttribute('aria-expanded',String(!fold));
      const flagged=children.some(item=>['yellow','red'].includes(stateFor(item)));
      button.querySelector('rect').setAttribute('fill',flagged?'#594735':'#263e53');
    }
    if(!hide)adaptTitle(g,n,detail);
  }
  const qstate=({ready:'green',running:'green',offline:'red',unknown:'unknown',disabled:'off'})[qData.state]||'yellow';
  $('qBranch')?.classList.toggle('is-hidden',Boolean((category&&category!=='Q')||(status&&qstate!==status)));
  const links=editing||$('viewLinks').checked;
  board.classList.toggle('no-links',!links);
  const bundles=new Map();
  for(const edge of displayGraph().relations){
    const g=viewEdges.get(edge.id),a=viewRoot(edge.from),b=viewRoot(edge.to);
    const projected=a!==edge.from||b!==edge.to;
    const key=JSON.stringify([a,b,edge.direction]);
    const hide=!links||!visible.has(a)||!visible.has(b)||a===b;
    g.classList.toggle('is-hidden',hide||projected);
    g.querySelector('.extra-id')?.classList.toggle('is-hidden',editing||!$('viewLabels').checked);
    g.classList.toggle('force-label',!editing&&$('viewLabels').checked);
    if(hide||!projected)continue;
    if(!bundles.has(key))bundles.set(key,{a,b,edges:[]});
    bundles.get(key).edges.push(edge);
  }
  for(const bridge of board.querySelectorAll('.bridge,.bridge-mask')){
    bridge.classList.toggle('is-hidden',!links||(!editing&&Boolean(category||status||bundles.size)));
  }
  drawBundles(bundles);
  syncMiniVisibility();
  positionMiniMap();
  updateFlow();
  if(monitorGroup)monitorHighlight();
  if(!editing)rememberView();
}
function drawBundles(bundles){
  $('aggregateLinks')?.remove();
  if(!bundles.size)return;
  const layer=S('g',{id:'aggregateLinks'});
  $('stage').insertBefore(layer,$('stage').querySelector('.node'));
  for(const {a,b,edges} of bundles.values()){
    const from=byId.get(a),to=byId.get(b);
    const start=from.x+from.width/2,end=to.x+to.width/2;
    const y=from.y+from.height/2,v=to.y+to.height/2;
    const pos=Math.max(from.x,to.x),right=Math.min(from.x+from.width,to.x+to.width);
    const mid=pos<right?(pos+right)/2:((start<end?from.x+from.width:from.x)+(start<end?to.x:to.x+to.width))/2;
    const d=pos<right?'M'+mid+' '+y+' V'+v:'M'+start+' '+y+' H'+mid+' V'+v+' H'+end;
    const g=S('g',{class:'bundle',tabindex:0,role:'button','aria-label':a+' '+directionSign(edges[0])+' '+b+' · '+edges.map(e=>e.id).join(', ')});
    const cy=pos<right?((y<v?from.y+from.height:from.y)+(y<v?to.y:to.y+to.height))/2:(y+v)/2;
    const sign=directionSign(edges[0]);
    const glyph=pos>=right&&start>end?({'→':'←','←':'→'})[sign]||sign:pos<right?({'↔':'↕','→':v>y?'↓':'↑','←':v>y?'↑':'↓'})[sign]||sign:sign;
    g.append(S('path',{d,stroke:color(edges[0]),'stroke-width':3,fill:'none'}),
      S('rect',{x:mid-23,y:cy-15,width:46,height:30,rx:7,fill:'#284354'}),
      S('text',{x:mid,y:cy+6,'text-anchor':'middle',fill:'white','font-size':18},glyph+' '+edges.length));
    g.onclick=e=>{e.stopPropagation();showGroup(a,edges)};
    g.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();g.onclick(e)}};
    layer.append(g);
  }
}
// Internal wires are behind the group background. Trace a selected one in
// its left gutter without changing the stored path or editor hit targets.
function traceInternal(edge){
  const a=byId.get(edge.from),b=byId.get(edge.to);
  const shell=byId.get(a?.parent||b?.parent);
  if(!shell||![a,b].every(n=>n===shell||viewNodes.get(n.id)?.classList.contains('in-shell')))return;
  const x=shell.x+11;
  const point=n=>n===shell?[x,shell.y+44]:[n.x,n.y+n.height/2];
  const [ax,ay]=point(a),[bx,by]=point(b);
  const path=viewEdges.get(edge.id).querySelector('.wire').cloneNode(false);
  path.removeAttribute('class');
  path.setAttribute('id','innerFlow');
  if(!wideGraph)path.setAttribute('d','M'+ax+' '+ay+(ax===x?'':' H'+x)+' V'+by+(bx===x?'':' H'+bx));
  path.setAttribute('fill','none');
  path.setAttribute('stroke-width','2.5');
  path.setAttribute('pointer-events','none');
  $('stage').append(path);
}
function showGroup(id,subset){
  const dialog=$('groupMap'),children=families.get(id)||[];
  if(!byId.has(id)){dialog.close();return}
  dialog.dataset.id=id;
  dialog.dataset.edges=subset?JSON.stringify(subset.map(e=>e.id)):'';
  const members=new Set([id,...children.map(n=>n.id)]);
  const edges=subset||displayGraph().relations.filter(e=>members.has(e.from)&&members.has(e.to));
  $('groupTitle').textContent=subset?'Связи групп':id+' · '+byId.get(id).title;
  const left=document.createElement('div'),right=document.createElement('div');
  const jump=(kind,key)=>{
    dialog.close();inspectItem(kind,key,true);
  };
  const categories={E2:'Автомобиль и подбор',E5:'Замены и обслуживание',E9:'Предложения и цены',E12:'Работы и диагностика'};
  for(const n of subset?displayGraph().elements.filter(n=>edges.some(e=>[e.from,e.to].includes(n.id))):[byId.get(id),...children]){
    if(id==='E1'&&Object.hasOwn(categories,n.id))left.append(textElement('h3',categories[n.id]));
    const button=textElement('button',n.id+' · '+n.title);
    button.onclick=()=>jump('element',n.id);
    left.append(button);
  }
  right.append(textElement('h3',(subset?'Исходные связи':'Внутренние связи')+' · '+edges.length));
  for(const edge of edges){
    const button=textElement('button','','flow');
    button.dataset.edge=edge.id;
    button.append(textElement('b',edge.id),textElement('span',[edge.from,directionSign(edge),edge.to].join(' ')),
      textElement('span',edge.label||edge.protocol||'Связь'));
    button.onclick=()=>jump('relation',edge.id);
    right.append(button);
  }
  if(!edges.length)right.append(textElement('p','Связей между этими карточками нет.'));
  $('groupBody').replaceChildren(left,right);
  if(!dialog.open)dialog.showModal();
}
$('groupClose').onclick=()=>$('groupMap').close();
function buildMiniMap(){
  const mini=$('miniMap');
  mini.replaceChildren();
  const boxes=[...displayGraph().elements],anchor=qwenAnchor();
  if(anchor)for(const dx of [0,qCard.width+qCard.gap])boxes.push({x:anchor.x+dx,y:anchor.y,width:qCard.width,height:qCard.height,color:'#72dfbf'});
  if(networkBox)boxes.push({...networkBox,color:'#42cdbb'});
  if(!boxes.length){viewBounds=null;return}
  const x=Math.min(...boxes.map(n=>n.x))-55,y=Math.min(...boxes.map(n=>n.y))-55;
  const width=Math.max(...boxes.map(n=>n.x+n.width))-x+55,height=Math.max(...boxes.map(n=>n.y+n.height))-y+55;
  viewBounds={x,y,width,height};
  mini.setAttribute('viewBox',[x,y,width,height].join(' '));
  for(const edge of displayGraph().relations)mini.append(S('path',{d:edge.path,stroke:color(edge),'stroke-width':9,fill:'none',opacity:.55}));
  for(const n of boxes)mini.append(S('rect',{x:n.x,y:n.y,width:n.width,height:n.height,fill:color(n),rx:12,opacity:n.parent ? .65 : .82}));
  mini.append(S('rect',{id:'miniWindow',fill:'#58f3c423',stroke:'#9affde','stroke-width':1.5,'vector-effect':'non-scaling-stroke'}));
}
function syncMiniVisibility(){
  const fits=desktopMedia.matches&&viewBounds&&cleanView()&&
    offsetX+(viewBounds.x+55)*scale>=0&&offsetY+(viewBounds.y+55)*scale>=0&&
    offsetX+(viewBounds.x+viewBounds.width-55)*scale<=innerWidth&&
    offsetY+(viewBounds.y+viewBounds.height-55)*scale<=innerHeight;
  const networkFits=networkBox&&offsetX+networkBox.x*scale>=0&&offsetY+networkBox.y*scale>=0&&
    offsetX+(networkBox.x+networkBox.width)*scale<=innerWidth&&
    offsetY+(networkBox.y+networkBox.height)*scale<=innerHeight;
  $('miniMap').toggleAttribute('hidden',!$('viewMini').checked||!viewBounds||Boolean((fits||networkFits)&&!manualMini));
}
function positionMiniMap(){
  const rect=$('miniWindow');
  if(!rect||!cleanView()||$('miniMap').hasAttribute('hidden'))return;
  const {x,y,width,height}=viewBounds;
  const left=Math.max(x,-offsetX/scale),top=Math.max(y,-offsetY/scale);
  const right=Math.min(x+width,(innerWidth-offsetX)/scale);
  const bottom=Math.min(y+height,(innerHeight-offsetY)/scale);
  rect.setAttribute('x',left);rect.setAttribute('y',top);
  rect.setAttribute('width',Math.max(0,right-left));rect.setAttribute('height',Math.max(0,bottom-top));
}
function miniMove(e){
  if(!viewBounds||!$('miniMap').hasPointerCapture(e.pointerId))return;
  stopCamera();
  previousCamera=null;
  const pt=new DOMPoint(e.clientX,e.clientY).matrixTransform($('miniMap').getScreenCTM().inverse());
  offsetX=innerWidth/2-pt.x*scale;
  offsetY=innerHeight/2-pt.y*scale;
  transform();rememberView();
}
$('miniMap').onpointerdown=e=>{if(e.button===0){$('miniMap').setPointerCapture(e.pointerId);miniMove(e)}};
$('miniMap').onpointermove=miniMove;
function rememberView(){
  if(!viewKey||!cleanView()||viewUser!==sessionIdentity())return;
  clearTimeout(saveTimer);
  const key=viewKey;
  saveTimer=setTimeout(()=>{
    if(key!==viewKey||!cleanView()||viewUser!==sessionIdentity())return;
    const pose=wideGraph&&previousCamera||cameraPose();
    const settings={projection:5,panoramic:Boolean(wideGraph),folds:[...foldChoices].filter(([id])=>families.has(id)),scale:pose.k,
      x:(innerWidth/2-pose.x)/pose.k,y:(innerHeight/2-pose.y)/pose.k};
    for(const field of viewFields)settings[field]=$(field).type==='checkbox'?$(field).checked:$(field).value;
    try{localStorage.setItem(key,JSON.stringify(settings))}catch{}
  },220);
}
async function restoreView(){
  if(!diagram||!sessionIdentity()||!crypto.subtle||diagramSession!==sessionIdentity())return;
  const token=sessionIdentity();
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(token));
  if(token!==sessionIdentity()||diagramSession!==token)return;
  viewUser=token;viewKey='map.view.2.'+(desktopMedia.matches?'pc.':'')+Array.from(new Uint8Array(digest).slice(0,16),b=>b.toString(16).padStart(2,'0')).join('');
  try{
    const stored=JSON.parse(localStorage.getItem(viewKey));
    if(!stored||!cleanView())return;
    for(const field of viewFields){
      const el=$(field),v=field==='desktopLayout'&&stored[field]==='aligned'?'wide':stored[field];
      if(el.type==='checkbox')el.checked=v===true;
      else if([...el.options].some(o=>o.value===v))el.value=v;
    }
    for(const [key,v] of stored.folds)if(families.has(key)&&typeof v==='boolean')foldChoices.set(key,v);
    if(standardMap&&Boolean(wideGraph)!==wantsPanorama()){render();fit()}
    if((!wideGraph||stored.projection===5)&&Boolean(stored.panoramic)===Boolean(wideGraph)&&viewBounds&&Number.isFinite(stored.x)&&Number.isFinite(stored.y)&&stored.scale>=.1&&stored.scale<=4){
      scale=Number(stored.scale);
      offsetX=innerWidth/2-stored.x*scale;
      offsetY=innerHeight/2-stored.y*scale;
    }
    if($('viewLabels').checked)rebuildView();
    viewStamp='';transform();
  }catch{}
}
const visits=[];
let visitIndex=-1;
function updateVisits(){
  $('viewBack').disabled=visitIndex<1;
  $('viewForward').disabled=visitIndex+1>=visits.length;
}
function visit(type,id){
  if(visits[visitIndex]?.id===id&&visits[visitIndex].type===type)return;
  visits.splice(visitIndex+1);
  visits.push({type,id});
  if(visits.length>50)visits.shift();
  visitIndex=visits.length-1;updateVisits();
}
function historyJump(step){
  const next=visitIndex+step;
  if(!visits[next])return;
  visitIndex=next;
  const {type,id}=visits[next];
  inspectItem(type,id,true);updateVisits();
}
$('viewBack').onclick=()=>historyJump(-1);
$('viewForward').onclick=()=>historyJump(1);
$('viewHub').onclick=()=>inspectItem('element','A2',true);
$('fullView').onclick=async()=>{
  try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}
  catch{$('fullView').title='Полный экран недоступен в этом окне'}
};
$('mapScale').onclick=()=>zoomCanvas(1/scale);
function settingsOpen(open){
  $('viewSettings').setAttribute('aria-expanded',String(open));
  $('viewOptions').hidden=!open;
}
$('viewSettings').onclick=()=>settingsOpen($('viewOptions').hidden);
document.addEventListener('pointerdown',e=>{
  if(!e.target.closest('#viewOptions,#viewSettings'))settingsOpen(false);
});
for(const field of viewFields)$(field).onchange=()=>{
  if(field==='viewMini')manualMini=$('viewMini').checked;
  if(field==='flowMode'){mapMotion.sync();updateMotionLabel();rememberView();updateFlow();return}
  if(field==='desktopLayout'){clearInspector();render();fit();rememberView();return}
  clearInspector();
  // Detail adjusts text density without overriding independent wire settings.
  if(field==='viewDetail')foldChoices.clear();
  if(field==='viewLabels')rebuildView();
  syncView(true);
};
function toggleGroups(fold){
  clearInspector();
  foldChoices=new Map([...families.keys()].map(id=>[id,fold]));
  syncView(true);
}
$('foldAll').onclick=()=>toggleGroups(true);
$('unfoldAll').onclick=()=>toggleGroups(false);
function resetView(){
  manualMini=false;foldChoices.clear();clearInspector();
  for(const field of viewFields){
    const el=$(field);
    if(el.type==='checkbox')el.checked=el.defaultChecked;else el.selectedIndex=0;
  }
  if(standardMap)render();
  viewStamp='';fit();
}
$('viewReset').onclick=resetView;
$('modeToggle').addEventListener('click',()=>{
  settingsOpen(false);
  if(diagram){if(standardMap)render();else{rebuildView();syncView(true)}}
});
window.addEventListener('storage',e=>{
  if(e.key&&e.key!=='kanban-operator-session')return;
  clearTimeout(saveTimer);viewKey='';viewUser='';visits.length=0;visitIndex=-1;updateVisits();
  $('groupMap').close();settingsOpen(false);resetView();
});
