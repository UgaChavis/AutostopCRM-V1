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
  let highlighted=[],limit=64,sampleTime=0,sampleFrames=0;

  // A single delayed frame must not permanently reduce the quality of the map.
  // Allow the full response and request to run even in the reduced demo budget.
  function frameBudget(dt){
    if(dt<=0)return;
    sampleTime+=dt;
    sampleFrames++;
    if(sampleTime<1200)return;
    const fps=1000*sampleFrames/sampleTime;
    sampleTime=sampleFrames=0;
    if(fps<30){
      limit=Math.max(8,Math.ceil(Math.min(limit,tracks.length)/2));
      mapMotion.constrain(true);
    }else if(fps>38){
      limit=Math.min(64,limit*2);
      mapMotion.constrain(false);
    }
  }

  // Cache distances in diagram units. No SVG layout reads on animation frames.
  function geometry(path,anchor){
    const d=path.getAttribute('d');
    let route=paths.get(path);
    if(route?.d===d&&route.x===anchor?.x&&route.y===anchor?.y)return route;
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
    route={d,length,pieces,x:anchor?.x,y:anchor?.y};
    paths.set(path,route);
    return route;
  }
  function at(route,distance){
    const {pieces}=route;
    let low=0,high=pieces.length-1;
    while(low<high){
      const middle=(low+high)>>1;
      if(pieces[middle].end>=distance)high=middle;
      else low=middle+1;
    }
    const p=pieces[low];
    const t=(distance-p.start)/(p.end-p.start);
    return {x:p.a.x+(p.b.x-p.a.x)*t,y:p.a.y+(p.b.y-p.a.y)*t};
  }

  // A luminous core and a fading trail follow the same geometry, even in a bend.
  // Only redraw a tile at bends and endpoints. Translate it on straight runs.
  const tiles=[],half=72;
  function tileAt(index){
    if(!tiles[index]){
      const canvas=document.createElement('canvas');
      canvas.style.width=canvas.style.height=2*half+'px';
      layer.append(canvas);
      tiles.push(canvas);
    }
    const canvas=tiles[index],size=Math.ceil(2*half*Math.min(2,devicePixelRatio));
    const ctx=canvas.getContext('2d');
    if(canvas.width!==size){
      canvas.width=canvas.height=size;
      canvas.heading=null;
      const ratio=size/(2*half);
      ctx.setTransform(ratio,0,0,ratio,size/2,size/2);
    }
    return ctx;
  }
  function pulse(track,index,distance){
    const {route,tint,reverse}=track;
    const point=d=>at(route,reverse?route.length-d/scale:d/scale);
    const head=point(distance);
    const x=head.x*scale+offsetX,y=head.y*scale+offsetY;
    if(x<-half||y<-half||x>width+half||y>height+half)return false;
    const ctx=tileAt(index);
    if(ctx.canvas.hidden)ctx.canvas.hidden=false;
    ctx.canvas.style.transform='translate3d('+(x-half)+'px,'+(y-half)+'px,0)';
    const reach=Math.min(distance,60),tail=point(distance-reach);
    const dx=(tail.x-head.x)*scale,dy=(tail.y-head.y)*scale;
    const port=Math.min(distance,route.length*scale-distance);
    const straight=Math.abs(Math.hypot(dx,dy)-reach)<.001;
    const heading=reach===60&&port>=28&&straight&&(!dx||!dy)
      ? tint+':'+Math.sign(dx)+','+Math.sign(dy) : null;
    if(heading&&ctx.canvas.heading===heading)return true;
    ctx.canvas.heading=heading;
    ctx.clearRect(-half,-half,2*half,2*half);
    ctx.lineCap=ctx.lineJoin='round';
    if(port<28){
      const leaving=distance<route.length*scale/2;
      const end=point(leaving?0:route.length*scale);
      const px=(end.x-head.x)*scale,py=(end.y-head.y)*scale;
      const gain=1-port/28;
      ctx.globalAlpha=.9*gain;
      ctx.strokeStyle=tint;
      ctx.lineWidth=1.4;
      ctx.beginPath();
      ctx.arc(px,py,7+port*.32,0,Math.PI*2);
      ctx.stroke();
      ctx.fillStyle=tint;
      ctx.globalAlpha=.18*gain;
      ctx.fill();
    }
    if(reach>0){
      ctx.beginPath();
      ctx.moveTo(0,0);
      if(!straight){
        for(let i=2;i<reach;i+=2){
          const p=point(distance-i);
          ctx.lineTo((p.x-head.x)*scale,(p.y-head.y)*scale);
        }
      }
      ctx.lineTo(dx,dy);
      const trail=ctx.createLinearGradient(0,0,dx,dy);
      trail.addColorStop(0,'#f1ffff');
      trail.addColorStop(.2,tint);
      trail.addColorStop(.6,tint+'98');
      trail.addColorStop(1,tint+'00');
      ctx.strokeStyle=trail;
      for(const [size,alpha] of [[20,.06],[12,.15],[6,.36],[3,1]]){
        ctx.globalAlpha=alpha;
        ctx.lineWidth=size;
        ctx.stroke();
      }
      if(straight&&reach>1){
        // A tapered white centre makes direction readable even in a still frame.
        const k=1.8/Math.hypot(dx,dy);
        ctx.beginPath();
        ctx.moveTo(-dy*k,dx*k);
        ctx.lineTo(dx*.62,dy*.62);
        ctx.lineTo(dy*k,-dx*k);
        ctx.fillStyle='#ecffffd6';
        ctx.fill();
      }
    }
    const halo=ctx.createRadialGradient(0,0,0,0,0,28);
    halo.addColorStop(0,'#ffffff');
    halo.addColorStop(.1,'#ffffff');
    halo.addColorStop(.17,tint);
    halo.addColorStop(.32,tint+'88');
    halo.addColorStop(.66,tint+'1e');
    halo.addColorStop(1,tint+'00');
    ctx.globalAlpha=1;
    ctx.fillStyle=halo;
    ctx.fillRect(-28,-28,56,56);
    if(track.timed){
      // Cross-axis glint lets the head stand out from the coloured conductor.
      const vertical=Math.abs(dy)>Math.abs(dx);
      ctx.save();
      ctx.scale(vertical ? 1 : .11,vertical ? .11 : 1);
      ctx.fillRect(-24,-24,48,48);
      ctx.restore();
    }
    return true;
  }
  function paint(now){
    frame=0;
    const dt=last?now-last:0;
    last=now;
    const previous=elapsed;
    elapsed+=Math.min(dt,80)*.2;
    if(replies.length&&elapsed>=replies[0].end){
      const {tint}=replies.shift();
      hubSignal(tint,true);
      update();
      return;
    }
    frameBudget(dt);
    // With a limited frame budget, rotate the demo routes so each remains discoverable.
    let count=0,again=false;
    const start=tracks.length>limit?Math.floor(elapsed/450)*limit:0;
    for(let i=0;i<tracks.length&&count<limit;i++){
      const t=tracks[(start+i)%tracks.length];
      const length=t.route.length*scale;
      if(elapsed<t.begin){again=true;continue}
      const age=elapsed-t.begin;
      let distance;
      if(t.period){
        // Relay each pulse through Q1 on the same clock, even after a poll.
        const leg=age%t.period;
        const arrival=elapsed-leg+t.budget;
        if(previous<arrival&&arrival<=elapsed)receiveSignal(t.target,t.tint);
        again=true;
        if(leg>t.budget)continue;
        distance=length*leg/t.budget;
      }else if(t.once){
        if(t.target&&previous<t.begin+t.budget&&age>=t.budget)receiveSignal(t.target,t.tint);
        distance=age*(t.timed?length/t.budget:Math.max(1,length/t.budget));
        if(distance>length)continue;
      }else distance=(age+t.phase*length)%length;
      again=true;
      if(pulse(t,count,distance))count++;
    }
    for(let i=count;i<tiles.length;i++)if(!tiles[i].hidden)tiles[i].hidden=true;
    if(again)frame=requestAnimationFrame(paint);
    else last=0;
  }
  function add(path,direction,tint,once=false,anchor=null,begin=started,budget=244,target=null,period=0){
    if(!path||direction==='none')return;
    const route=geometry(path,anchor);
    if(!route.length||!route.pieces.some(({a,b})=>
      Math.max(a.x,b.x)*scale+offsetX>=0&&Math.min(a.x,b.x)*scale+offsetX<=width&&
      Math.max(a.y,b.y)*scale+offsetY>=0&&Math.min(a.y,b.y)*scale+offsetY<=height))return;
    const phase=(tracks.length*.38197)%1;
    const track={route,tint,once,phase:anchor?0:phase,begin,budget,target,period,timed:Boolean(anchor)};
    if(direction!=='reverse')tracks.push({...track,reverse:false});
    if(direction!=='forward')tracks.push({...track,reverse:true,phase:anchor?0:(phase+.47)%1,
      begin:direction==='reverse'?begin:begin+24});
  }
  function update(){
    const selected=inspected?.type==='relation'?inspected.id:null;
    const live=mode.value==='live'&&qData.state==='running'&&qData.current?.id;
    const valid=mode.value==='live'&&!document.hidden&&!reduced.matches&&cleanView()&&
      desktop.matches&&$('viewLinks').checked&&qwenAnchor()&&qData.state!=='unknown';
    if(!valid||replies[0]?.session!==diagramSession||performance.now()>replies[0]?.expires)replies.length=0;
    const job=valid&&live?live:null;
    if(activeJob!==job){activeJob=job;sentAt=elapsed+48}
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
            const start=demo?0:sentAt;
            // Zoom changes the distance on screen, never the phase of a transfer.
            const transit=244,handoff=128;
            const period=transit+20;
            add(agent,'reverse',tint,false,anchor,start,transit,'Q1',period);
            add(worker,'forward',demo?tint:'#5ffff0',false,anchor,start+transit,handoff,'Q2',period);
          }
          if(reply){
            const {begin,brief,tint}=reply;
            if(brief){
              add(agent,'reverse','#7edaff',true,anchor,begin,88,'Q1');
              add(worker,'forward','#7edaff',true,anchor,begin+88,52,'Q2');
            }
            const back=begin+(brief?140:0);
            add(worker,'reverse',tint,true,anchor,back,52,'Q1');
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
      cancelAnimationFrame(frame);frame=last=sampleTime=sampleFrames=0;limit=64;
      mapMotion.constrain(false);
      for(const tile of tiles)if(!tile.hidden)tile.hidden=true;
      if(!mapMotion.moving)for(const tile of tiles.splice(enabled?2:0))tile.remove();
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
