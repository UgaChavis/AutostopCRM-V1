// Keep reading positions in memory only. No document text or session key is persisted.
const readingPositions=new Map();
const reader=$('toolDialogScroll'),readerSearch=$('readerSearch'),outline=$('readerOutline');
let readingSession='',readingTargets=[],readerHits=[],hitIndex=-1;
function rememberReading(){
  if(toolDialogModule&&toolDialogSession===sessionIdentity()&&!$('readerBar').hidden){
    readingPositions.set(toolDialogModule,reader.scrollTop);
  }
}
function resetReader(){
  if(readingSession!==sessionIdentity()){
    readingPositions.clear();
    readingSession=sessionIdentity();
  }
  $('readerBar').hidden=true;
  $('readerLinks').replaceChildren();
  $('readerLinks').hidden=true;
  $('readerPurpose').hidden=$('readerTools').hidden=$('readerInstruction').hidden=true;
  readerSearch.value='';
  clearReaderMatches();
  readingTargets=[];
  outline.replaceChildren();
  reader.scrollTop=0;
}
function linkedComponents(node){
  const linked=new Set();
  if(node.parent)linked.add(node.parent);
  for(const item of diagram.elements)if(item.parent===node.id)linked.add(item.id);
  for(const edge of diagram.relations){
    if(edge.from===node.id)linked.add(edge.to);
    if(edge.to===node.id)linked.add(edge.from);
  }
  const links=$('readerLinks');
  links.replaceChildren();
  links.hidden=!linked.size;
  if(linked.size)links.append(textElement('span','Связанные модули'));
  for(const item of diagram.elements){
    if(!linked.has(item.id))continue;
    const button=textElement('button',item.id);
    button.title=item.title;
    button.setAttribute('aria-label',item.id+' · '+item.title);
    button.onclick=()=>{
      closeToolDialog();
      inspectItem('element',item.id,true);
    };
    links.append(button);
  }
}
function finishReader(node){
  const body=$('toolDialogInstruction'),heading=body.querySelector(':scope > h1:first-child');
  const normalized=title=>title.trim().toLowerCase().replace(/[—·\s]+/g,' ');
  if(heading&&!heading.querySelector('a')&&normalized(heading.textContent)===normalized($('toolDialogTitle').textContent))heading.remove();
  $('readerPurpose').hidden=!$('toolDialogPurpose').textContent;
  $('readerInstruction').hidden=!body.textContent.trim();
  $('readerTools').hidden=!toolCards.size;
  $('readerToolCount').textContent=String(toolCards.size);
  linkedComponents(node);
  for(const table of reader.querySelectorAll('table')){
    const scroll=textElement('div','','reader-table');
    scroll.tabIndex=0;
    scroll.setAttribute('role','region');
    scroll.setAttribute('aria-label','Таблица');
    table.replaceWith(scroll);
    scroll.append(table);
  }
  outline.add(new Option('Оглавление',''));
  for(const target of reader.querySelectorAll('.reader-heading,#toolDialogInstruction :is(h1,h2,h3),.tool-card > h3')){
    if(target.closest('[hidden],details'))continue;
    const label=(target.classList.contains('reader-heading')?'':'↳ ')+target.textContent;
    outline.add(new Option(label,String(readingTargets.length)));
    readingTargets.push(target);
  }
  $('readerBar').hidden=false;
  reader.scrollTop=readingPositions.get(node.id)||0;
}
outline.onchange=()=>{
  const target=readingTargets[outline.value];
  if(target)target.scrollIntoView({block:'start'});
  outline.value='';
};
$('readerExpand').onclick=()=>{
  const expanded=$('toolDialog').classList.toggle('expanded');
  $('readerExpand').setAttribute('aria-pressed',String(expanded));
  $('readerExpand').title=expanded?'Вернуть размер':'На весь экран';
  refreshSheet();
};
function clearReaderMatches(){
  readerHits=[];
  hitIndex=-1;
  CSS.highlights?.delete('reader-hit');
  $('readerCount').textContent='';
  $('readerNext').disabled=$('readerBack').disabled=true;
}
function showHit(step){
  if(!readerHits.length)return;
  hitIndex=(hitIndex+step+readerHits.length)%readerHits.length;
  const {node,start,length}=readerHits[hitIndex],element=node.parentElement;
  if(!reader.contains(node)||node.length<start+length){readerSearch.oninput();return}
  const hit=new Range();
  hit.setStart(node,start);
  hit.setEnd(node,start+length);
  for(let item=element;item&&item!==reader;item=item.parentElement){
    if(item.tagName==='DETAILS')item.open=true;
  }
  if(CSS.highlights)CSS.highlights.set('reader-hit',new Highlight(hit));
  else{
    const selection=window.getSelection();
    selection.removeAllRanges();
    selection.addRange(hit);
  }
  const box=hit.getBoundingClientRect(),viewport=reader.getBoundingClientRect();
  reader.scrollTop+=box.top-viewport.top-viewport.height/3;
  const table=element.closest('.reader-table');
  if(table)table.scrollLeft+=box.left-table.getBoundingClientRect().left-table.clientWidth/3;
  $('readerCount').textContent=(hitIndex+1)+' / '+readerHits.length;
}
readerSearch.oninput=()=>{
  clearReaderMatches();
  const query=readerSearch.value.trim();
  if(!query)return;
  const pattern=new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'giu');
  const walker=document.createTreeWalker(reader,NodeFilter.SHOW_TEXT);
  while(walker.nextNode()){
    const node=walker.currentNode;
    if(node.parentElement.closest('button,select,[hidden]'))continue;
    for(const match of node.nodeValue.matchAll(pattern)){
      readerHits.push({node,start:match.index,length:match[0].length});
    }
  }
  $('readerCount').textContent='Нет совпадений';
  if(readerHits.length){
    $('readerBack').disabled=$('readerNext').disabled=readerHits.length<2;
    showHit(1);
  }
};
readerSearch.onkeydown=event=>{
  if(event.key==='Enter'){event.preventDefault();showHit(event.shiftKey?-1:1)}
};
$('readerBack').onclick=()=>showHit(-1);
$('readerNext').onclick=()=>showHit(1);
