// Original 28-unit strokes. An explicit non-default icon from the editor wins.
const mapMarks={
  A1:['document','M8 3H23V21H8ZM4 7V25H19M12 8H19M12 12H19M12 16H16'],
  A4:['book','M3 5H9Q14 5 14 10Q14 5 19 5H25V22H19Q14 22 14 25Q14 22 9 22H3ZM14 10V25'],
  A5:['document','M4 5H24M4 14H8M4 23H8M12 14H24M12 23H24M6 5V23'],
  B1:['telegram','M2 13 26 3 21 25 13 18 8 22 9 16 21 8 13 18'],
  B2:['people','M3 8H25V24H3ZM10 8V4H18V8M3 14Q14 19 25 14M14 15V19'],
  B3:['person','M9 9A5 5 0 1 0 19 9A5 5 0 1 0 9 9M4 25Q4 17 14 17Q24 17 24 25'],
  B4:['','M2 15H8L12 4 16 24 20 12 22 15H26'],
  C2:['gateway','M2 8H10V20H2ZM18 8H26V20H18ZM10 14H18M14 11 17 14 14 17'],
  C3:['people','M3 8H25V24H3ZM6 4H21M7 14H12V19H7ZM16 14H21M16 19H20'],
  D2:['book','M3 5H8Q14 5 14 10Q14 5 20 5H25V23H19L14 25 9 23H3ZM14 10V25M7 10H10M7 15H10M18 13H22M20 11V15'],
  D3:['database','M4 7C4 1 24 1 24 7C24 13 4 13 4 7V21C4 27 24 27 24 21V7M4 14C4 20 24 20 24 14'],
  E1:['car','M3 20V14L6 11 9 5H19L22 11 25 14V20ZM6 11H22M7 16H10M18 16H21M6 20V23M22 20V23'],
  F1:['box','M3 9H24L19 4M25 19H4L9 24M11 5V13M17 15V23'],
  F2:['box','M3 11 6 4H22L25 11Q24 16 19 13Q14 16 9 13Q4 16 3 11M5 15V24H23V15M12 24V18H17V24'],
  G1:['bell','M5 10A10 10 0 0 1 23 8L24 4M23 8H18M23 18A10 10 0 0 1 5 20L4 24M5 20H10M15 9 11 15H17L13 20'],
  H1:['plug','M4 4V24H25M8 18 14 12 18 15 25 6M20 6H25V11'],
  H2:['camera','M3 8H8L10 5H18L20 8H25V23H3ZM9 15A5 5 0 1 0 19 15A5 5 0 1 0 9 15M21 11H22'],
  I1:['mail','M3 7H24V20H15M3 7 14 15 24 7M3 13V20M1 17H10M5 22H11'],
  I2:['mail','M3 6H25V22H3ZM3 7 14 16 25 7M3 21 10 14M25 21 18 14'],
  J1:['globe','M3 12A9 9 0 1 0 21 12A9 9 0 1 0 3 12M12 3Q4 12 12 21Q20 12 12 3M3 12H21M19 19 26 26'],
  K1:['globe','M3 4H25V24H3ZM3 10H25M7 7H8M11 7H12M7 15H13M7 19H20'],
  M1:['','M10 3H18V10H10ZM14 10V15H5V19M14 15H23V19M2 19H8V25H2ZM20 19H26V25H20Z'],
  M2:['','M24 10A7 7 0 0 1 15 16L6 25 3 22 12 13A7 7 0 0 1 19 4L15 8 20 13ZM4 4 9 9M18 19 24 25'],
  A2:['terminal','M14 2 25 8V20L14 26 3 20V8ZM14 8 19 11V17L14 20 9 17V11ZM14 2V8M25 20 19 17M3 20 9 17'],
  A3:['terminal','M3 4H25V24H3ZM3 9H25M7 13 11 16 7 19M14 19H20'],
  D1:['gear','M10 10H18V18H10ZM14 10V5H5M18 14H24M14 18V23H22M10 14H4M2 3H6V7H2ZM22 12H26V16H22ZM21 21H25V25H21ZM2 12H6V16H2Z'],
  Q1:['','M3 10H10V18H3ZM10 14H14V6H24M20 2 24 6 20 10M14 14V22H24M20 18 24 22 20 26'],
  Q2:['','M5 5H23V23H5ZM10 10H18V18H10ZM10 2V5M18 2V5M10 23V26M18 23V26M2 10H5M2 18H5M23 10H26M23 18H26']
};
const itemMarks={
  C4:'B3',C5:'E1',C6:'M2',C7:'A1',D4:'D2',D5:'A4',F3:'D3',F4:'H1',F5:'A1',
  E2:'E1',E3:'J1',E4:'A4',E5:'F1',E6:'C2',E7:'M2',E8:'D3',E9:'F2',E10:'G1',
  E11:'H1',E12:'A5',E13:'H1',E14:'D2'
};
function moduleMark(node,tone,size,x,y){
  const [original,path]=mapMarks[node.id]||[];
  const glyph=node.icon&&node.icon!==original&&icons[node.icon]||path||icons[node.icon]||icons.box;
  const mark=S('g',{class:'module-mark',transform:'translate('+x+' '+y+')'});
  mark.append(S('rect',{width:size,height:size,rx:size*.28,fill:tone,'fill-opacity':.105,stroke:tone,'stroke-opacity':.23}),
    S('path',{d:glyph,transform:'translate('+size*.18+' '+size*.18+') scale('+size*.64/28+')',
      stroke:tone,'stroke-width':1.8,'stroke-linecap':'round','stroke-linejoin':'round',fill:'none'}));
  return mark;
}
function cardDepth(g,width,height){
  const face=g.querySelector('rect');
  face.before(S('path',{class:'card-shadow',d:'M18 '+height+' H'+(width-18),stroke:'#010811',
    'stroke-width':10,'stroke-linecap':'round',opacity:.45}));
  face.after(S('path',{class:'bevel',d:'M2 18 Q2 2 18 2 H'+(width-18)+' Q'+(width-2)+' 2 '+(width-2)+' 18'}));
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
