// Pulses explain direction. Only fresh Qwen job telemetry drives ongoing live motion.
const updateFlow=(()=>{
  const desktop=desktopMedia;
  const reduced=matchMedia('(prefers-reduced-motion:reduce)');
  const mode=document.createElement('select');
  mode.id='flowMode';
  for(const [value,title] of [['live','Живой режим'],['inspect','Исследование'],['static','Без движения'],['demo','Демо всех связей']]){
    mode.add(new Option(title,value));
  }
  const label=textElement('label','Потоки');
  label.id='flowControl';
  label.append(mode);
  $('viewReset').before(label);
  const hint=textElement('button','ДЕМО · направления связей  ×');
  hint.id='flowDemo';
  hint.title='Демонстрация направлений без телеметрии. Вернуться в живой режим';
  hint.hidden=true;
  hint.onclick=()=>{mode.value='live';mode.dispatchEvent(new Event('change'))};
  const layer=document.createElement('div');
  layer.id='flowLayer';
  layer.setAttribute('aria-hidden','true');
  $('viewport').append(layer,hint);
  const paths=new WeakMap();
  // Times share the animation clock (200 screen pixels per second).
  const replies=[];
  let activeJob=null, sentAt=0;
  let width=0,height=0,tracks=[],frame=0,last=0,elapsed=0,lastInspection=null,started=0;
  let highlighted=[],slow=0,limit=64;

  // Cache distances in diagram units. No SVG layout reads on animation frames.
  function geometry(path,anchor){
    const d=path.getAttribute('d');
    let route=paths.get(path);
    if(route?.d===d)return route;
    const pieces=[];
    let length=0;
    const absolute=p=>anchor?{x:p.x+anchor.x,y:p.y+anchor.y}:p;
    for(const [from,to] of routeSegments(d)){
      const a=absolute(from),b=absolute(to);
      const distance=Math.hypot(b.x-a.x,b.y-a.y);
      if(!distance)continue;
      pieces.push({a,b,start:length,end:length+distance});
      length+=distance;
    }
    route={d,length,pieces};
    paths.set(path,route);
    return route;
  }
  function at(route,distance){
    const p=route.pieces.find(piece=>piece.end>=distance)||route.pieces.at(-1);
    const t=(distance-p.start)/(p.end-p.start);
    return {x:p.a.x+(p.b.x-p.a.x)*t,y:p.a.y+(p.b.y-p.a.y)*t};
  }

  // Small transparent tiles keep paint cost independent of monitor resolution.
  const tiles=[];
  function tileAt(index){
    if(!tiles[index]){
      const canvas=document.createElement('canvas');
      layer.append(canvas);
      tiles.push(canvas);
    }
    const canvas=tiles[index],size=Math.ceil(80*Math.min(2,devicePixelRatio));
    const ctx=canvas.getContext('2d');
    if(canvas.width!==size){
      canvas.width=canvas.height=size;
      canvas.heading=null;
      ctx.setTransform(size/80,0,0,size/80,size/2,size/2);
    }
    return ctx;
  }
  function pulse(track,index,distance){
    const {route,tint,reverse}=track;
    const point=d=>at(route,reverse?route.length-d/scale:d/scale);
    const head=point(distance);
    const x=head.x*scale+offsetX,y=head.y*scale+offsetY;
    if(x<-40||y<-40||x>width+40||y>height+40)return false;
    const ctx=tileAt(index);
    if(ctx.canvas.hidden)ctx.canvas.hidden=false;
    ctx.canvas.style.transform='translate3d('+(x-40)+'px,'+(y-40)+'px,0)';
    // On straight sections move the compositor layer without repainting it.
    const tail=distance>=36&&point(distance-36);
    const port=Math.min(distance,route.length*scale-distance);
    const straight=tail&&Math.abs(Math.hypot(head.x-tail.x,head.y-tail.y)*scale-36)<.001;
    const heading=port>=28&&straight&&(tail.x===head.x||tail.y===head.y)
      ? tint+':'+Math.sign(head.x-tail.x)+','+Math.sign(head.y-tail.y) : null;
    if(heading&&ctx.canvas.heading===heading)return true;
    ctx.canvas.heading=heading;
    ctx.clearRect(-40,-40,80,80);
    ctx.strokeStyle=ctx.fillStyle=tint;
    ctx.lineWidth=3;
    ctx.lineCap='round';
    if(port<28){
      // Endpoint halo shares the pulse tile and fades into the route.
      const end=point(distance<route.length*scale/2?0:route.length*scale);
      ctx.globalAlpha=.75*(1-port/28);
      ctx.lineWidth=1.5;
      ctx.beginPath();
      ctx.arc((end.x-head.x)*scale,(end.y-head.y)*scale,7+port*.16,0,Math.PI*2);
      ctx.stroke();
    }
    let previous=head;
    for(let i=1;i<=18&&distance>2*(i-1);i++){
      const p=point(Math.max(0,distance-i*2));
      const strength=(19-i)/18;
      ctx.globalAlpha=strength*strength;
      ctx.lineWidth=1+strength*3.2;
      ctx.beginPath();
      ctx.moveTo((previous.x-head.x)*scale,(previous.y-head.y)*scale);
      ctx.lineTo((p.x-head.x)*scale,(p.y-head.y)*scale);
      ctx.stroke();
      previous=p;
    }
    const halo=ctx.createRadialGradient(0,0,2,0,0,16);
    halo.addColorStop(0,tint);
    halo.addColorStop(1,tint+'00');
    ctx.globalAlpha=.48;
    ctx.fillStyle=halo;
    ctx.fillRect(-16,-16,32,32);
    ctx.fillStyle=tint;
    for(const r of [6,4,2]){
      ctx.globalAlpha=r===6 ? .3 : 1;
      if(r===2)ctx.fillStyle='#fff';
      ctx.beginPath();ctx.arc(0,0,r,0,Math.PI*2);ctx.fill();
    }
    return true;
  }
  function paint(now){
    frame=0;
    const dt=last?now-last:0;
    last=now;
    elapsed+=Math.min(dt,80)*.2;
    if(replies.length&&elapsed>=replies[0].end){
      const {tint}=replies.shift();
      const hub=viewNodes.get('A2');
      mapTween(hub?.querySelector('.body'),[{stroke:tint,strokeWidth:5},{}],{duration:440});
      mapTween(hub?.querySelector('.hub-wave'),
        [{stroke:tint,opacity:1,transform:'scale(.2)'},{opacity:0,transform:'scale(1)'}],{duration:600,easing:'ease-out'});
      const port=$('qBranch')?.querySelector('.hub-port');
      mapTween(port,[{fill:tint,stroke:tint,strokeWidth:10},{}],{duration:380});
      update();
      return;
    }
    if(dt>25&&++slow>=4){limit=Math.max(8,Math.floor(Math.min(limit,tracks.length)*.55));slow=0}
    // With a limited frame budget, rotate the demo routes so each remains discoverable.
    let count=0,again=false;
    const start=tracks.length>limit?Math.floor(elapsed/450)*limit:0;
    for(let i=0;i<tracks.length&&count<limit;i++){
      const t=tracks[(start+i)%tracks.length];
      const length=t.route.length*scale;
      if(elapsed<t.begin){again=true;continue}
      const distance=t.once?(elapsed-t.begin)*(t.timed?length/t.budget:Math.max(1,length/t.budget)):(elapsed-t.begin+t.phase*length)%length;
      if(distance>length)continue;
      again=true;
      if(pulse(t,count,distance))count++;
    }
    for(let i=count;i<tiles.length;i++)if(!tiles[i].hidden)tiles[i].hidden=true;
    if(again)frame=requestAnimationFrame(paint);
    else last=0;
  }
  function add(path,direction,tint,once=false,anchor=null,begin=started,budget=244){
    if(!path||direction==='none')return;
    const route=geometry(path,anchor);
    if(!route.length||!route.pieces.some(({a,b})=>
      Math.max(a.x,b.x)*scale+offsetX>=0&&Math.min(a.x,b.x)*scale+offsetX<=width&&
      Math.max(a.y,b.y)*scale+offsetY>=0&&Math.min(a.y,b.y)*scale+offsetY<=height))return;
    const phase=(tracks.length*.38197)%1;
    const track={route,tint,once,phase:anchor?0:phase,begin,budget,timed:Boolean(anchor)};
    if(direction!=='reverse')tracks.push({...track,reverse:false});
    if(direction!=='forward')tracks.push({...track,reverse:true,phase:anchor?0:(phase+.47)%1,
      begin:direction==='reverse'?begin:begin+24});
  }
  function update(){
    const selected=inspected?.type==='relation'?inspected.id:null;
    const live=mode.value==='live'&&qData.state==='running'&&qData.current;
    const valid=mode.value==='live'&&!document.hidden&&!reduced.matches&&cleanView()&&
      desktop.matches&&$('viewLinks').checked&&qwenAnchor()&&qData.state!=='unknown';
    if(!valid||replies[0]?.session!==diagramSession||performance.now()>replies[0]?.expires)replies.length=0;
    const job=valid&&live?live.id:null;
    if(activeJob!==job){activeJob=job;sentAt=elapsed}
    const reply=replies[0];
    if(!reply&&!selected&&!live&&mode.value!=='demo'&&hint.hidden&&!frame&&!tracks.length)return;
    const enabled=desktop.matches&&cleanView()&&!document.hidden&&!reduced.matches&&
      mode.value!=='static'&&diagram&&diagramSession===sessionIdentity()&&$('viewLinks').checked;
    const demo=enabled&&mode.value==='demo';
    if(hint.hidden===demo)hint.hidden=!demo;
    tracks=[];
    if(enabled&&!mapMotion.moving){
      if(lastInspection!==inspected){lastInspection=inspected;started=elapsed}
      const q=$('qBranch');
      if(q&&!q.classList.contains('is-hidden')&&(demo||live||reply)){
        const anchor=qwenAnchor();
        if(anchor){
          const [agent,worker]=q.querySelectorAll('.q-flow');
          const tint=demo?'#ffc65c':'#77ddff';
          if(demo||live){
            add(agent,'reverse',tint,false,anchor,demo?0:sentAt);
            add(worker,'forward',tint,false,anchor,demo?0:sentAt+(anchor.top-anchor.y-qCard.height)*scale);
          }
          if(reply){
            const {begin,brief,tint}=reply;
            if(brief){
              add(agent,'reverse','#7edaff',true,anchor,begin,88);
              add(worker,'forward','#7edaff',true,anchor,begin+88,52);
            }
            const back=begin+(brief?140:0);
            add(worker,'reverse',tint,true,anchor,back,52);
            add(agent,'forward',tint,true,anchor,back+52,88);
          }
        }
      }
      if(selected||demo){
        for(const e of displayGraph().relations){
          const current=e.id===selected;
          if(!current&&!demo)continue;
          const group=viewEdges.get(e.id);
          if(!group||group.classList.contains('is-hidden'))continue;
          const a=byId.get(e.from),b=byId.get(e.to);
          const internal=(a?.parent||e.from)===(b?.parent||e.to)&&
            [e.from,e.to].some(id=>viewNodes.get(id)?.classList.contains('in-shell'));
          if(internal&&!current)continue;
          const path=current&&$('innerFlow')||group.querySelector('.wire');
          add(path,e.direction,demo?'#ffc65c':'#73dfff',mode.value==='live');
        }
      }
    }
    if(!tracks.length){
      if(!mapMotion.moving)replies.length=0;
      cancelAnimationFrame(frame);frame=last=slow=0;limit=64;
      for(const tile of tiles)if(!tile.hidden)tile.hidden=true;
    }else if(!frame)frame=requestAnimationFrame(paint);
  }
  function highlight(edge){
    for(const g of highlighted)g.classList.remove('flow-neighbor');
    highlighted=[];
    if(!edge||!desktop.matches||!cleanView())return;
    const e=displayGraph().relations.find(r=>r.id===edge.dataset.id);
    if(!e)return;
    highlighted=[edge,viewNodes.get(e.from),viewNodes.get(e.to)].filter(Boolean);
    for(const g of highlighted)g.classList.add('flow-neighbor');
  }
  for(const event of ['pointerover','focusin'])$('diagram').addEventListener(event,e=>highlight(e.target.closest('.edge')));
  for(const event of ['pointerleave','focusout','maprender'])$('diagram').addEventListener(event,()=>highlight(null));
  new ResizeObserver(([entry])=>{
    width=entry.contentRect.width;height=entry.contentRect.height;update();
  }).observe($('viewport'));
  for(const query of [desktop,reduced])query.addEventListener('change',update);
  document.addEventListener('visibilitychange',update);
  update.reply=(tint,brief)=>{
    // Bound the visual backlog, retaining every event in the activity list.
    const begin=replies.length?replies.at(-1).end:elapsed;
    if(replies.length<3)replies.push({begin,end:begin+(brief?280:140),brief,tint,session:diagramSession,expires:performance.now()+5000});
    else if(tint==='#ff858d')replies.at(-1).tint=tint;
    update();
  };
  return update;
})();
