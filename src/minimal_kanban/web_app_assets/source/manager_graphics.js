// Original 28-unit strokes. An explicit non-default icon from the editor wins.
const mapMarks={
  A2:['terminal','M14 2 25 8V20L14 26 3 20V8ZM14 8 19 11V17L14 20 9 17V11ZM14 2V8M25 20 19 17M3 20 9 17'],
  A3:['terminal','M3 4H25V24H3ZM3 9H25M7 13 11 16 7 19M14 19H20'],
  D1:['gear','M10 10H18V18H10ZM14 10V5H5M18 14H24M14 18V23H22M10 14H4M2 3H6V7H2ZM22 12H26V16H22ZM21 21H25V25H21ZM2 12H6V16H2Z'],
  Q1:['','M3 10H10V18H3ZM10 14H14V6H24M20 2 24 6 20 10M14 14V22H24M20 18 24 22 20 26'],
  Q2:['','M5 5H23V23H5ZM10 10H18V18H10ZM10 2V5M18 2V5M10 23V26M18 23V26M2 10H5M2 18H5M23 10H26M23 18H26']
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
