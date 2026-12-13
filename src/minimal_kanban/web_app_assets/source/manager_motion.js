// Decorations share the flow controls. Only the small hub runs continuously.
const mapMotion=(()=>{
  const reduced=matchMedia('(prefers-reduced-motion:reduce)');
  const effects=new Set();
  let hub=null,loops=[],opened=false,moving=false,constrained=false,inView=true;
  const visibility=new IntersectionObserver(entries=>{
    for(const entry of entries)if(entry.target===hub)inView=entry.isIntersecting;
    sync();
  });
  function tween(node,frames,options){
    if(!node||!desktopMedia.matches||motionOff()||document.hidden||moving)return;
    const effect=node.animate(frames,options);
    effects.add(effect);
    effect.onfinish=effect.oncancel=()=>effects.delete(effect);
    return effect;
  }
  function open(){
    sync();
    if(opened||!wideGraph||!cleanView()||!$('stage'))return;
    opened=true;
    // Leave the map readable on its first frame. Only the central lens fades in.
    tween(hub,[{opacity:.25},{opacity:1}],{duration:320,easing:'ease-out'});
  }
  function sync(){
    const disabled=!desktopMedia.matches||motionOff()||document.hidden;
    document.body.classList.toggle('map-still',disabled);
    if(disabled||moving){
      for(const effect of effects)effect.cancel();
      effects.clear();
    }
    const next=!disabled&&wideGraph&&cleanView()?$('stage')?.querySelector('.hub-orbit'):null;
    if(next!==hub){
      visibility.disconnect();
      for(const loop of loops)loop.cancel();
      loops=[];
      inView=true;
      hub=next;
      if(hub){
        visibility.observe(hub);
        const spin=(name,angle,duration)=>hub.querySelector(name).animate(
          [{transform:'rotate(0deg)'},{transform:'rotate('+angle+'deg)'}],
          {duration,iterations:Infinity});
        loops=[spin('.outer-dots',360,24000),spin('.inner-dots',-360,16000),
          hub.querySelector('.core').animate([{opacity:1},{opacity:.48},{opacity:1}],
            {duration:4000,iterations:Infinity,easing:'ease-in-out'})];
      }
    }
    const rate=qData.state==='running'&&qData.current?.id?1.5:1;
    for(const loop of loops){
      if(loop.playbackRate!==rate)loop.updatePlaybackRate(rate);
      const pause=moving||!inView||constrained&&loop!==loops[0];
      if(pause&&loop.playState==='running')loop.pause();
      if(!pause&&loop.playState==='paused')loop.play();
    }
  }
  function constrain(value){
    if(value===constrained)return;
    constrained=value;
    document.body.classList.toggle('map-limited',value);
    sync();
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
  $('diagram').addEventListener('maprender',sync);
  document.addEventListener('visibilitychange',sync);
  for(const query of [desktopMedia,reduced])query.addEventListener('change',sync);
  return {sync,travel,open,select,flash,tween,constrain,get moving(){return moving}};
})();
function mapTween(node,frames,options){return mapMotion.tween(node,frames,options)}
