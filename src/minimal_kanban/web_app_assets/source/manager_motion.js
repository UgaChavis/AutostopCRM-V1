// Decorations share the flow controls. Only the small hub runs continuously.
const mapMotion=(()=>{
  const reduced=matchMedia('(prefers-reduced-motion:reduce)');
  const effects=new Set(),intro=new Set();
  let hub=null,loops=[],opened=false,moving=false;
  function tween(node,frames,options){
    if(!node||!desktopMedia.matches||motionOff()||document.hidden||moving)return;
    const effect=node.animate(frames,options);
    effects.add(effect);
    effect.onfinish=effect.oncancel=()=>{effects.delete(effect);intro.delete(effect)};
    return effect;
  }
  function endIntro(){
    for(const effect of intro)effect.cancel();
    intro.clear();
  }
  function open(){
    sync();
    if(opened||!wideGraph||!cleanView()||!$('stage'))return;
    opened=true;
    if(motionOff()||document.hidden)return;
    function reveal(node,delay,duration){
      const effect=tween(node,[{opacity:0},{}],{delay,duration,fill:'backwards',easing:'ease-out'});
      if(effect)intro.add(effect);
    }
    for(const [id,node] of viewNodes){
      if(id==='A2')reveal(node,0,150);
      else if(byId.get(id).parent)reveal(node,300,300);
      else reveal(node,100,200);
    }
    reveal($('qBranch'),100,200);
    for(const edge of viewEdges.values())reveal(edge,200,250);
  }
  function sync(){
    const disabled=!desktopMedia.matches||motionOff()||document.hidden;
    document.body.classList.toggle('map-still',disabled);
    if(disabled||moving){
      for(const effect of effects)effect.cancel();
      effects.clear();
      endIntro();
    }
    const next=!disabled&&wideGraph&&cleanView()?$('stage')?.querySelector('.hub-orbit'):null;
    if(next!==hub){
      for(const loop of loops)loop.cancel();
      loops=[];
      hub=next;
      if(hub){
        const spin=(name,angle,duration)=>hub.querySelector(name).animate(
          [{transform:'rotate(0deg)'},{transform:'rotate('+angle+'deg)'}],
          {duration,iterations:Infinity});
        loops=[spin('.outer-dots',360,24000),spin('.inner-dots',-360,16000),
          hub.querySelector('.core').animate([{opacity:1},{opacity:.48},{opacity:1}],
            {duration:4000,iterations:Infinity,easing:'ease-in-out'})];
      }
    }
    const rate=qData.state==='running'&&qData.current?1.5:1;
    for(const loop of loops){
      if(loop.playbackRate!==rate)loop.updatePlaybackRate(rate);
      if(moving&&loop.playState==='running')loop.pause();
      if(!moving&&loop.playState==='paused')loop.play();
    }
  }
  function travel(active){
    if(moving===active)return;
    moving=active;
    sync();
  }
  let pending=null;
  function flash(){
    if(!pending||pending!==inspected||moving||cameraFrame)return;
    const node=viewNodes.get(pending.id);
    pending=null;
    tween(node?.querySelector('.body'),[{stroke:'#b8fff0',strokeWidth:6},{}],
      {duration:450,easing:'ease-out'});
    tween(node?.querySelector('.hub-wave'),[{opacity:.85,transform:'scale(.18)'},{opacity:0,transform:'scale(1)'}],
      {duration:480,easing:'ease-out'});
  }
  function select(){
    pending=inspected;
    flash();
  }
  for(const event of ['pointerdown','keydown','wheel'])document.addEventListener(event,endIntro,{capture:true,passive:true});
  $('diagram').addEventListener('maprender',sync);
  document.addEventListener('visibilitychange',sync);
  for(const query of [desktopMedia,reduced])query.addEventListener('change',sync);
  return {sync,travel,open,select,flash,tween,get moving(){return moving}};
})();
function mapTween(node,frames,options){return mapMotion.tween(node,frames,options)}
