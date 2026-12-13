// Tab-local observations only. Never copy payloads, IDs or job names into the UI.
const mapActivity=(()=>{
  const style=document.createElement('style');
  style.textContent=`
    #activityToggle[hidden],#activityDrawer[hidden]{display:none!important}
    #activityCount{margin-left:8px;color:#061a22;background:#6de5c1;padding:2px 7px;border-radius:12px;font-size:12px}
    #activityDrawer{display:flex;flex-direction:column;gap:14px;max-height:calc(100dvh - 220px)}
    #activityDrawer header,#activityDrawer footer,#activityDrawer .activity-filters{
      display:flex;align-items:center;justify-content:space-between;gap:10px;padding:0;border:0;background:none}
    #activityDrawer strong{font-size:18px}
    #activityDrawer small{color:#adc3d2;font-size:13px}
    #activityDrawer select{width:auto}
    #activityDrawer label{display:flex;align-items:center;gap:7px;font-size:14px}
    #activityDrawer input{width:auto;accent-color:var(--accent)}
    #activityList{overflow:auto;overscroll-behavior:contain;min-height:52px}
    #activityList button{display:grid;width:100%;grid-template-columns:72px 1fr;gap:5px 10px;
      border:0;border-top:1px solid #294156;background:none;text-align:left;padding:13px 7px;
      font-size:14px;border-radius:0;white-space:normal;color:var(--ink)}
    #activityList button:hover,#activityList button:focus-visible{background:#193249}
    #activityList time{font-size:13px;line-height:18px;color:#adc3d2;font-variant-numeric:tabular-nums}
    #activityList b{color:#85dcff}
    #activityList span{grid-column:2}
    #activityList [data-kind="error"] b{color:#ff9b95}
    #activityList [data-kind="warning"] b{color:#ffd178}
    #activityList [data-kind="success"] b{color:#72e7be}
    @media(prefers-reduced-motion:no-preference){body:not(.map-still) #activityDrawer{animation:sheet-arrive .18s ease-out}}
  `;
  document.head.append(style);
  function element(tag,id,text=''){
    const el=textElement(tag,text);
    el.id=id;
    return el;
  }
  const toggle=element('button','activityToggle','Активность');
  const badge=element('b','activityCount');
  badge.hidden=true;
  toggle.append(badge);
  const panel=element('aside','activityDrawer');
  panel.setAttribute('aria-label','Последняя активность');
  toggle.setAttribute('aria-controls',panel.id);
  toggle.setAttribute('aria-expanded','false');
  const header=document.createElement('header'),footer=document.createElement('footer');
  const close=element('button','activityClose','×');
  close.setAttribute('aria-label','Закрыть активность');
  header.append(textElement('strong','Последняя активность'),close);
  const filters=textElement('div','','activity-filters'),source=element('select','activitySource');
  source.setAttribute('aria-label','Источник событий');
  source.add(new Option('Все источники','all'));
  source.add(new Option('Qwen','Q1'));
  source.add(new Option('Автоматизации','G1'));
  const label=textElement('label','Только ошибки'),errors=element('input','activityErrors');
  errors.type='checkbox';label.prepend(errors);
  filters.append(source,label);
  const list=element('div','activityList'),clear=element('button','activityClear','Очистить');
  footer.append(textElement('small','До 100 событий · Красноярск'),clear);
  panel.append(header,filters,list,footer);
  panel.hidden=toggle.hidden=true;
  const tabs=$('monitorTabs'),status=$('monitorStatus');
  const overview=element('button','statusToggle','Состояние');
  const issues=element('button','errorsToggle','Ошибки');
  issues.setAttribute('aria-controls',panel.id);
  tabs.append(overview,toggle,issues);
  status.after(panel);
  function selectTab(tab){
    panel.hidden=tab===overview;
    status.hidden=!panel.hidden;
    for(const button of tabs.children)button.setAttribute('aria-pressed',String(tab===button));
    if(!panel.hidden){errors.checked=tab===issues;unread=0}
    render();
  }

  const clock=new Intl.DateTimeFormat('ru-RU',{timeZone:'Asia/Krasnoyarsk',timeStyle:'medium'});
  const empty=()=>({running:null,enabled:null,errors:null,timers:null,last:'',next:''});
  let rows=[],unread=0,summary=empty(),previousJobs=null,controllerState='',qReady=false;
  const seen=new Set();
  function render(){
    badge.hidden=!unread;
    badge.textContent=String(unread);
    toggle.setAttribute('aria-expanded',String(!panel.hidden&&!errors.checked));
    if(panel.hidden)return;
    const visible=rows.filter(row=>(source.value==='all'||source.value===row.id)&&(!errors.checked||row.kind==='error'));
    const fragment=document.createDocumentFragment();
    if(!visible.length)fragment.append(textElement('small','Пока нет событий по этим условиям'));
    for(const row of visible){
      const button=textElement('button','');
      button.dataset.source=row.id;button.dataset.kind=row.kind;
      const stamp=textElement('time',clock.format(row.at));
      stamp.title=new Date(row.at).toLocaleString('ru-RU',{timeZone:'Asia/Krasnoyarsk'});
      button.append(stamp,textElement('b',row.id==='Q1'?'Qwen':'Автоматизации'),textElement('span',row.message));
      button.onclick=()=>{
        hide();
        if(diagramSession!==sessionIdentity())return;
        if(row.id==='G1')$('sourceJobs').click();
        else if(qwenAnchor())visitMonitorTarget('Q2');
      };
      fragment.append(button);
    }
    clear.disabled=!rows.length;
    list.replaceChildren(fragment);
  }
  function hide(){selectTab(overview)}
  function reset(){
    rows=[];unread=0;seen.clear();previousJobs=null;controllerState='';qReady=false;summary=empty();
    source.value='all';errors.checked=false;tabs.hidden=toggle.hidden=true;
    hide();list.replaceChildren();
  }
  function sync(){
    tabs.hidden=toggle.hidden=!desktopMedia.matches||!cleanView()||!diagram||!diagramSession||diagramSession!==sessionIdentity();
    source.options[1].hidden=!qwenAnchor();
    if(toggle.hidden)hide();
  }
  for(const button of tabs.children)button.onclick=()=>selectTab(button);
  monitor.addEventListener('toggle',()=>{if(!monitor.open)hide()});
  close.onclick=()=>{hide();overview.focus()};
  errors.onchange=()=>selectTab(errors.checked?issues:toggle);
  source.onchange=render;
  hide();
  clear.onclick=()=>{rows=[];unread=0;render()};
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden){qReady=false;previousJobs=null;controllerState='';summary=empty()}
  });
  function append(id,kind,message,at,live,brief=false){
    rows.unshift({id,kind,message,at});
    rows.sort((a,b)=>b.at-a.at);
    if(rows.length>100)rows.length=100;
    if(live&&panel.hidden)unread=Math.min(unread+1,100);
    if(live&&cleanView()&&desktopMedia.matches&&!document.hidden)activitySignal(id,kind,brief);
  }
  function qwen(data){
    if(!qwenAnchor()||document.hidden||!data||data.state==='unknown'){qReady=false;return}
    const events=[];
    for(const item of Array.isArray(data.history)?data.history:[]){
      if(!item||!Number.isFinite(item.time)||!Number.isFinite(item.seconds)||item.seconds<0||!item.id)continue;
      const kind=item.status==='completed'?'success':
        ['transport','context','timeout','failed','empty','sandbox'].includes(item.status)?'error':'warning';
      const label=Object.hasOwn(qStates,item.status)?qStates[item.status]:'Нет результата';
      events.push({job:item.id,key:'end/'+item.id+'/'+item.time,kind,message:label+' · '+duration(item.seconds),at:(item.time+item.seconds)*1000});
    }
    if(data.state==='running'&&data.current?.id&&Number.isFinite(data.current.seconds)){
      events.push({key:'start/'+data.current.id,kind:'start',message:'Начато делегирование',
        at:(Number.isFinite(data.at)?data.at*1000:Date.now())-data.current.seconds*1000});
    }
    let changed=false;
    for(const event of events.sort((a,b)=>a.at-b.at)){
      if(seen.has(event.key)||!Number.isFinite(new Date(event.at).getTime()))continue;
      seen.add(event.key);
      if(seen.size>200)seen.delete(seen.values().next().value);
      if(!qReady&&event.kind==='start')continue;
      append('Q1',event.kind,event.message,event.at,qReady,
        Boolean(event.job&&!seen.has('start/'+event.job)));
      changed=true;
    }
    qReady=true;
    if(changed)render();
  }
  function automation(status,state){
    summary=empty();
    if(!status||document.hidden||state==='unknown'||status.controller?.stale){
      previousJobs=null;controllerState='';return;
    }
    const controller=status.controller||{};
    const count=n=>Number.isInteger(n)&&n>=0?n:null;
    summary.enabled=count(controller.enabled_jobs);
    summary.errors=count(controller.error_count);
    const canManage=status.can_manage===true;
    const jobs=canManage&&Array.isArray(status.jobs)?status.jobs.filter(job=>job&&!job.archived):null;
    const timers=canManage&&Array.isArray(status.system_timers)?status.system_timers.filter(Boolean):null;
    summary.running=jobs?.filter(job=>job.actual_state==='running').length??null;
    summary.timers=timers?.length??null;
    const now=Date.now(),current=new Map();
    let last=0,next=Infinity,changed=false;
    for(const [type,items] of [['Задание',jobs],['Таймер',timers]]){
      for(const item of items||[]){
        const planned=Date.parse(item.next_run_at);
        if(planned>now&&planned<next)next=planned;
        const time=Date.parse(item.last_run_at);
        if(time>0)last=Math.max(last,time);
        const id=item.job_id||item.timer_id||item.id;
        if(!id)continue;
        const key=type+'/'+id;
        const prior=previousJobs?.get(key)||0;
        current.set(key,Math.max(time||0,prior));
        if(previousJobs&&previousJobs.has(key)&&time>prior){
          append('G1','start',type+' · зафиксирован запуск',time,true);
          changed=true;
        }
      }
    }
    previousJobs=current;
    if(last)summary.last=clock.format(last);
    if(Number.isFinite(next))summary.next=clock.format(next);
    if(controllerState&&controllerState!==state){
      const kind=state==='red'?'error':state==='green'?'success':'warning';
      append('G1',kind,'Контроллер · '+lampStates[state][1],now,true);
      changed=true;
    }
    controllerState=state;
    if(changed)render();
  }
  return {qwen,automation,reset,sync,get summary(){return summary}};
})();
