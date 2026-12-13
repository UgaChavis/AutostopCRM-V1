// Original 28-unit strokes. An explicit non-default icon from the editor wins.
const mapMarks={
  A1:['document','M8 3H19L24 8V20Q24 22 22 22H8ZM19 3V8H24M4 7V23Q4 26 7 26H18M12 12H20M12 16H17'],
  A4:['book','M3 5H9Q14 5 14 10Q14 5 19 5H25V22H19Q14 22 14 25Q14 22 9 22H3ZM14 10V25'],
  A5:['document','M7 3H3V7H7ZM11 5H25M7 12H3V16H7ZM11 14H25M7 21H3V25H7ZM11 23H20'],
  B1:['telegram','M3 12 24 3Q26 2 25 6L21 24Q21 26 18 23L12 18 8 22 9 15 3 13Q1 13 3 12ZM9 15 20 8 12 18'],
  B2:['people','M3 8H25V24H3ZM10 8V4H18V8M3 14Q14 19 25 14M14 15V19'],
  B3:['person','M9 9A5 5 0 1 0 19 9A5 5 0 1 0 9 9M4 25Q4 17 14 17Q24 17 24 25'],
  B4:['','M2 15H8L12 4 16 24 20 12 22 15H26'],
  C2:['gateway','M2 8H10V20H2ZM18 8H26V20H18ZM10 14H18M14 11 17 14 14 17'],
  C3:['people','M5 6H23Q26 6 26 9V21Q26 24 23 24H5Q2 24 2 21V9Q2 6 5 6ZM7 3H21M7 12H12V18H7ZM16 12H21M16 17H20'],
  D2:['book','M3 5H8Q14 5 14 10Q14 5 20 5H25V23H19L14 25 9 23H3ZM14 10V25M7 10H10M7 15H10M18 13H22M20 11V15'],
  D3:['database','M4 7C4 1 24 1 24 7C24 13 4 13 4 7V21C4 27 24 27 24 21V7M4 14C4 20 24 20 24 14'],
  E1:['car','M3 19V15Q3 13 6 11L8 6Q9 5 11 5H17Q19 5 20 6L22 11Q25 13 25 15V19Q25 21 23 21H5Q3 21 3 19ZM6 11H22M2 10 5 11M26 10 23 11M7 15 10 16M18 16 21 15M6 21V23M22 21V23'],
  F1:['box','M3 9H24L19 4M25 19H4L9 24M11 5V13M17 15V23'],
  F2:['box','M3 11 6 4H22L25 11Q24 16 19 13Q14 16 9 13Q4 16 3 11M5 15V24H23V15M12 24V18H17V24'],
  G1:['bell','M5 10A10 10 0 0 1 23 8L24 4M23 8H18M23 18A10 10 0 0 1 5 20L4 24M5 20H10M15 9 11 15H17L13 20'],
  H1:['plug','M4 4V24H25M8 18 14 12 18 15 25 6M20 6H25V11'],
  H2:['camera','M10 3H18Q25 3 25 10V18Q25 25 18 25H10Q3 25 3 18V10Q3 3 10 3ZM9 14A5 5 0 1 0 19 14A5 5 0 1 0 9 14M20 8H20.2'],
  I1:['mail','M3 7H24V20H15M3 7 14 15 24 7M3 13V20M1 17H10M5 22H11'],
  I2:['mail','M3 6H25V22H3ZM3 7 14 16 25 7M3 21 10 14M25 21 18 14'],
  J1:['globe','M3 12A9 9 0 1 0 21 12A9 9 0 1 0 3 12M12 3Q4 12 12 21Q20 12 12 3M3 12H21M19 19 26 26'],
  K1:['globe','M3 4H25V24H3ZM3 10H25M7 7H8M11 7H12M7 15H13M7 19H20'],
  M1:['','M10 3H18V10H10ZM14 10V15H5V19M14 15H23V19M2 19H8V25H2ZM20 19H26V25H20Z'],
  M2:['','M24 10A7 7 0 0 1 15 16L6 25 3 22 12 13A7 7 0 0 1 19 4L15 8 20 13ZM4 4 9 9M18 19 24 25'],
  A2:['terminal','M14 2 25 8V20L14 26 3 20V8ZM14 8 19 11V17L14 20 9 17V11ZM14 2V8M25 20 19 17M3 20 9 17'],
  A3:['terminal','M6 4H22Q25 4 25 7V21Q25 24 22 24H6Q3 24 3 21V7Q3 4 6 4ZM3 10H25M7 7H7.2M11 7H11.2M7 14 10 17 7 20M14 20H20'],
  D1:['gear','M10 10H18V18H10ZM14 10V5H5M18 14H24M14 18V23H22M10 14H4M2 3H6V7H2ZM22 12H26V16H22ZM21 21H25V25H21ZM2 12H6V16H2Z'],
  Q1:['','M3 10H10V18H3ZM10 14H14V6H24M20 2 24 6 20 10M14 14V22H24M20 18 24 22 20 26'],
  Q2:['','M8 5H20Q23 5 23 8V20Q23 23 20 23H8Q5 23 5 20V8Q5 5 8 5ZM10 10H18V18H10ZM10 2V5M18 2V5M10 23V26M18 23V26M2 10H5M2 18H5M23 10H26M23 18H26']
};
const itemMarks={
  C4:'B3',C5:'E1',C6:'M2',C7:'A1',D4:'D2',D5:'A4',F3:'D3',F4:'H1',F5:'A1',
  E2:'E1',E3:'J1',E4:'A4',E5:'F1',E6:'C2',E7:'M2',E8:'D3',E9:'F2',E10:'G1',
  E11:'H1',E12:'A5',E13:'H1',E14:'D2'
};
// Shared vector finishes. No per-card blur buffers or bitmap textures.
function mapFinishes(defs){
  function paint(id,stops,radial=false,attrs={}){
    const gradient=S(radial?'radialGradient':'linearGradient',
      {id,...(radial?{}:{x2:1,y2:1}),...attrs});
    for(const [offset,color,opacity=1] of stops){
      gradient.append(S('stop',{offset,'stop-color':color,'stop-opacity':opacity}));
    }
    defs.append(gradient);
  }
  paint('cardShade',[[0,'#284964'],[.28,'#18344f'],[.7,'#10273e'],[1,'#0a192d']]);
  paint('hubShade',[[0,'#14675e'],[.3,'#0a4649'],[.68,'#083137'],[1,'#041e2a']]);
  paint('modelShade',[[0,'#1a5754'],[.4,'#0c383f'],[1,'#061d2b']]);
  paint('rowShade',[[0,'#23435c'],[.48,'#18354f'],[1,'#132d45']],false,{x2:.92,y2:.24});
  paint('glass',[[0,'#fff',.33],[.27,'#d3f7ff',.095],[.48,'#0d1830',.21],[.83,'#000e21',.35],[1,'#fff',.12]],false,{x2:.18});
  paint('rim',[[0,'#fff',.54],[.3,'#d4f5ff',.18],[.72,'#e9faff',.025],[1,'#d4eaff',.18]]);
  paint('zoneTint',[[0,'#b4e2ff',.048],[.24,'#98dfff',.018],[1,'#051125',.18]],false,{x2:.18});
  paint('aura',[[0,'#a8fff0',.82],[.3,'#25ffdf',.42],[.64,'#0eefdf',.15],[1,'#08e6db',0]],true);
  paint('spill',[[0,'#129e94',.45],[.62,'#10d1b8',.23],[1,'#0ce6e0',0]],true);
  paint('metal',[[0,'#efffff'],[.12,'#61b8bc'],[.29,'#12404b'],[.57,'#061a27'],[.85,'#487d92'],[1,'#b0f6ed']]);
  paint('opticWell',[[0,'#0e4752'],[.52,'#062634'],[.87,'#030e1c'],[1,'#0b323e']],true);
  paint('energy',[[0,'#fff'],[.24,'#dafff6'],[.5,'#62ffdf'],[.8,'#0cbfbc'],[1,'#086888']],true,
    {cx:'.48',cy:'.47',fx:'.37',fy:'.3',r:'.53'});
  paint('trace',[[0,'#3eeacd',0],[.56,'#45e8cd',.5],[1,'#ebffff']],false,{x2:0});
}
function moduleMark(node,tone,size,x,y){
  const [original,path]=mapMarks[node.id]||[];
  const glyph=node.icon&&node.icon!==original&&icons[node.icon]||path||icons[node.icon]||icons.box;
  const mark=S('g',{class:'module-mark',transform:'translate('+x+' '+y+')'});
  const frame={width:size,height:size,rx:size*.28};
  const symbol=S('g',{transform:'translate('+size*.18+' '+size*.18+') scale('+size*.64/28+')'});
  symbol.append(S('path',{class:'glyph',d:glyph,stroke:tone,'stroke-width':1.85,
    'stroke-linecap':'round','stroke-linejoin':'round',fill:'none'}));
  mark.append(S('rect',{...frame,fill:'#05131f',y:1.8,stroke:'#010915','stroke-width':3.5,'stroke-opacity':.65}),
    S('rect',{class:'keycap',...frame,fill:tone,'fill-opacity':.26,stroke:tone,'stroke-opacity':.75}),
    S('rect',{x:1,y:1,width:size-2,height:size-2,rx:frame.rx-1,fill:'url(#glass)',stroke:'url(#rim)'}),symbol);
  return mark;
}
function cardDepth(g,width,height){
  const face=g.querySelector('rect');
  // Only the four live modules cast light. A shared radial paint avoids blur filters.
  if(['A2','Q1','Q2','G1'].includes(g.dataset.id)){
    face.before(S('ellipse',{class:'optical-depth',cx:width/2,cy:height*.57,rx:width*.73,ry:height*.98,fill:'url(#spill)'}));
  }
  face.before(S('path',{class:'card-shadow',d:'M4 '+(height-17)+' q0 18 15 18 h'+(width-38)+' q15 0 15 -18',
    stroke:'#010812','stroke-width':8,'stroke-linecap':'round',fill:'none'}));
  face.after(S('path',{class:'bevel',stroke:'url(#rim)',
    d:'M1.5 '+(height-17)+' V17 Q1.5 1.5 17 1.5 H'+(width-17)+' Q'+(width-1.5)+' 1.5 '+(width-1.5)+' 17'}),
    S('path',{class:'edge-light',d:'M22 1.5H61'}));
}
function hubInstrument(){
  const orbit=S('g',{transform:'translate(371 94)',class:'hub-orbit',fill:'none'});
  // Recessed steel bezel with a 60-division dial and illuminated major ticks.
  orbit.append(S('circle',{r:81,fill:'url(#aura)',opacity:.55}),
    S('circle',{r:73,fill:'#020c18',stroke:'#578f92','stroke-width':1.5}),
    S('circle',{r:69,stroke:'url(#metal)','stroke-width':5}),
    S('circle',{r:66,fill:'url(#opticWell)',stroke:'#0c3d48','stroke-width':2}),
    S('circle',{r:61,stroke:'#7ac7cf','stroke-width':4,pathLength:60,'stroke-dasharray':'.19 .81'}),
    S('circle',{r:61,stroke:'#b4fff8','stroke-width':7,pathLength:60,'stroke-dasharray':'.29 4.71'}),
    S('circle',{r:69,stroke:'#65f9dc','stroke-width':2,pathLength:120,'stroke-dasharray':'13 17','stroke-dashoffset':-8}),
    S('circle',{r:45,class:'hub-arc',stroke:'#55deea','stroke-opacity':.75,'stroke-width':2,
      pathLength:120,'stroke-dasharray':'15 2 2 2 2 17'}));
  for(const r of [53,37,25]){
    orbit.append(S('circle',{r,stroke:'#64cdd1','stroke-opacity':.35}));
  }
  const outer=S('g',{class:'outer-dots'}),inner=S('g',{class:'inner-dots'});
  for(const [r,angle] of [[53,0],[53,180],[37,60],[37,240],[25,120],[25,300]]){
    const particle=S('g',{transform:'rotate('+angle+') scale(1 '+(r===53?1:-1)+')'});
    // The trail ends tangentially at the bead on each orbit.
    particle.append(S('path',{d:'M0 -'+r+' A'+r+' '+r+' 0 0 1 '+r+' 0',
      stroke:'url(#trace)','stroke-width':r===53?2:1.5}),
      S('circle',{cx:r,r:10,fill:'url(#aura)'}),
      S('circle',{cx:r,r:r===53?3.2:2.4,fill:'#eaffff',stroke:'#5effd6'}));
    (r===53?outer:inner).append(particle);
  }
  orbit.append(outer,inner,S('circle',{class:'optic-glow',r:38,fill:'url(#aura)',opacity:.6}),
    S('circle',{r:18,stroke:'url(#metal)','stroke-width':3,fill:'#081f2a'}),
    S('circle',{class:'core',r:14,fill:'url(#energy)',stroke:'#99fff0'}),
    S('path',{d:'M-11 -3 A12 12 0 0 1 9 -8 Q-2 -10 -11 -3',fill:'white',opacity:.6}),
    S('path',{class:'lens-flare',d:'M-47 0 0 -1.6 47 0 0 1.6Z',fill:'#b2fffd',opacity:.38}),
    S('circle',{class:'hub-wave',r:73,stroke:'#61f0d2','stroke-width':2,opacity:0}));
  return orbit;
}

// Wrap by measured advances. Keep each word intact whenever it fits a line.
function mapLines(text,width,size,weight){
  const lines=[];
  let line='';
  for(const word of text.split(/\s+/)){
    const joined=line?line+' '+word:word;
    if(labelWidth(joined,size,weight)<=width){line=joined;continue}
    if(line)lines.push(line);
    line='';
    for(const letter of word){
      if(line&&labelWidth(line+letter,size,weight)>width){lines.push(line);line=''}
      line+=letter;
    }
  }
  if(line)lines.push(line);
  return lines;
}
function mapTitle(target,title,x,y,width,size,weight,leading){
  const stamp=[x,y,width,size,title].join('|');
  if(target.dataset.layout===stamp)return;
  target.dataset.layout=stamp;
  const lines=mapLines(title,width,size,weight);
  target.removeAttribute('textLength');
  target.removeAttribute('lengthAdjust');
  target.style.fontSize=size+'px';
  target.style.fontWeight=weight;
  target.replaceChildren(...lines.map((line,i)=>S('tspan',{x,y:y+i*leading},line+(i<lines.length-1?' ':''))));
}
