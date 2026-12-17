// Private illustration in the same world coordinates as the graph, never an editor node.
let networkBox=null,networkData=null,networkRequest=null;
function clearNetwork(){
  networkRequest?.abort();
  networkRequest=networkData=networkBox=null;
  $('networkMap')?.remove();
  $('viewNetwork').hidden=true;
  $('networkDevice').close();
  for(const id of ['deviceName','deviceLabel','deviceDate'])$(id).textContent='';
}
function networkAllowed(){
  return diagram?.can_edit&&diagramSession&&diagramSession===sessionIdentity();
}
async function loadNetwork(){
  const request=networkRequest=new AbortController();
  try{
    const data=await api('/api/manager_structure/network',undefined,request.signal);
    if(request!==networkRequest||!networkAllowed())return;
    networkData=data;
    if(data.svg&&cleanView()){
      drawNetwork();
      buildMiniMap();
      syncMiniVisibility();
      positionMiniMap();
      if(location.hash==='#network')focusNetwork();
    }
  }catch(error){
    if(request===networkRequest&&[401,403].includes(error.status))clearNetwork();
  }finally{
    if(request===networkRequest)networkRequest=null;
  }
}
function drawNetwork(){
  $('networkMap')?.remove();
  networkBox=null;
  $('viewNetwork').hidden=true;
  if(!networkAllowed()||!cleanView())return;
  if(!networkData){
    if(!networkRequest)loadNetwork();
    return;
  }
  if(!networkData.svg)return;
  const nodes=displayGraph().elements;
  const right=Math.max(0,...nodes.map(n=>n.x+n.width));
  const hub=nodes.find(n=>n.id==='A2');
  const x=right+260,y=(hub?hub.y+hub.height/2:900)-909;
  networkBox={x,y,width:3024,height:1818};
  const layer=S('g',{id:'networkMap',transform:'translate('+x+' '+y+') scale(1.8)',
    role:'group','aria-label':'Инфраструктура и доступы'});
  // SVG is an image, never insert markup from the private file into the document.
  layer.append(S('image',{href:'data:image/svg+xml;base64,'+networkData.svg,
    width:1680,height:1010,'pointer-events':'none'}));
  for(const device of networkData.devices){
    const {x,y,width,height,name,label,date}=device;
    const rect=S('rect',{x,y,width,height,rx:8,role:'button',tabindex:0,
      'data-action':'device','aria-label':label+' · '+name});
    rect.append(S('title',{},label+' · '+name));
    function open(){
      if(!networkAllowed())return;
      $('deviceName').textContent=name;
      $('deviceLabel').textContent=label;
      $('deviceDate').textContent='Последний вход по SSH на момент снимка — '+date;
      $('networkDevice').showModal();
    }
    rect.onclick=open;
    rect.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();open()}};
    layer.append(rect);
  }
  $('stage').append(layer);
  $('viewNetwork').hidden=false;
}
function focusNetwork(){
  if(!cleanView()||!networkBox||!networkAllowed())return;
  const {x,y,width,height}=networkBox;
  const w=innerWidth,h=innerHeight;
  const k=Math.max(.12,Math.min((w-48)/width,(h-188)/height,2));
  clearInspector();
  previousCamera=null;
  moveCamera({x:w/2-(x+width/2)*k,y:h/2-(y+height/2)*k,k});
}
$('viewNetwork').onclick=focusNetwork;
window.addEventListener('hashchange',()=>{if(location.hash==='#network')focusNetwork()});
