function createPageLinks(){
  const defaults=ids.slice(), status=$('linkStatus');
  const local=new Map(), external=new Map();
  // Some offline viewers disable history.
  function replace(state,hash){try{history.replaceState(state,'',hash)}catch{}}
  function copy(box){
    const field=box.querySelector('input');
    box.hidden=false;field.value=homePage.siteLink(location.hash);
    homePage.copyText(field,box.querySelector('span'),location.protocol==='file:'?'Append this fragment to your dashboard address.':'');
  }
  $('copyLink').onclick=()=>copy($('pageShare'));
  const views=['compare','scout','nba','recruiting','transfers','archive','quality'];
  function buttons(section){
    $('pageShare').hidden=true;
    $('copyTeam').hidden=tab!==-1;
    $('copyLink').hidden=true;
    if(!views.includes(section))status.textContent='';
  }
  function index(pid,nba){
    if(!pid||!(nba>0))return;
    local.set(pid,String(nba));external.set(String(nba),pid);
  }
  for(const r of nbaLab.players||[])index(r.player_id,r.nba_id);
  // ESPN IDs start with e. A number two careers share also carries a season, as in e4433137-2026.
  const espn=new Map(),espnIds=new Map(),shared=new Set();
  function careers(list=''){
    const order=[...people.keys()];let last=0;
    list.split(',').forEach((entry,i)=>{
      for(const part of entry?entry.split(' '):[]){
        const [step,season]=part.split(':'),id='e'+(last+=+step),key=season?id+'-'+season:id;
        external.set(key,order[i]);
        if(!espn.has(order[i]))espn.set(order[i],key);
        const idsFor=espnIds.get(order[i])||[];idsFor.push([last,season?+season:null]);espnIds.set(order[i],idsFor);
        if(season)shared.add(id);
      }
    });
  }
  const athleteIds=(pid,year)=>(espnIds.get(pid)||[]).filter(([,s])=>!s||s===year).map(([n])=>n);
  const address=id=>local.get(id)??espn.get(id);
  const reachedNBA=id=>people.get(id)?.some(r=>r[3]==='NBA');
  function person(key){
    if(external.has(key))return external.get(key);
    // A number that was shared when its link was copied may since have become one career's.
    const [id,season]=key.split('-'),pid=external.get(id);
    return season&&people.get(pid)?.some(r=>r[2]===+season&&r[3]==='College')?pid:undefined;
  }
  // A season not yet joined to its earlier career is numbered 20000000 + ESPN ID, and may have been saved that way.
  const renumbered=id=>people.has(id)?id:external.get('e'+(id-20000000));
  function found(key){
    if(people.has(person(key)))return true;
    problem=shared.has(key)?'ESPN gave this number to more than one player, so this link cannot say which.':'This link names a player Second Break cannot find.';
    return false;
  }
  let pending,invalid,problem,indexed=false;
  const known=new Set(),applied=new Set();
  function clear(){known.clear();known.add('view');applied.clear();pending=null;invalid=false;problem='';status.textContent=''}
  function restore(){
    clear();
    // A profile's address names only the player. Draw the page it was opened from; resume() puts the profile back on top.
    const under=historyState();
    if(under?.career&&under.built===release.built&&under.source&&!returningToEvidence())replace(under,under.source);
    const params=new URLSearchParams(location.hash.slice(1));
    const view=location.hash.startsWith('#view=')?params.get('view'):null;
    if(views.includes(view))pending=params;
    if(view==='archive'&&data.archive){
      fields(null,{archiveYear:data.archive[0],archiveMode:'teams',archiveTeam:''});
      // Search text is never in an address. A school's games open without it, and Back brings it back.
      if(listReturn?.[0]==='lines')$('archiveFind').value=listReturn[4]??'';
      else if(params.has('archiveTeam'))$('archiveFind').value='';
    }
    if(view==='scout')fields(null,{season:data.scoutYears[0]});
    if(view==='quality')fields(null,{gapSeason:''});
    if(view==='recruiting')fields(null,recruitClass());
    return viewNames.indexOf(view);
  }
  function needsHistory(){
    if(!data.nba||indexed)return false;
    if(pending)return [pending.get('profile')||'',...(pending.get('players')||'').split(',')].some(v=>/^[1-9]\d{0,9}$/.test(v)?!external.has(v):reachedNBA(person(v))&&!local.has(person(v)));
    const unknown=ids.filter(id=>!local.has(id));
    // One player with no ID in any file leaves the comparison without an address, so the others' would not help.
    return !usual()&&unknown.some(reachedNBA)&&unknown.every(id=>reachedNBA(id)||espn.has(id));
  }
  function take(key,fallback,valid){
    if(!pending?.has(key))return fallback;
    known.add(key);
    const value=pending.get(key);
    if(pending.getAll(key).length===1&&valid(value))return value;
    invalid=true;return fallback;
  }
  // An empty or low minimum is written as the lowest number, which gives the same rows.
  function fields(params,values,always=false){
    for(const [id,initial] of Object.entries(values)){
      const el=$(id),number=el.type==='number';
      // A link sets each control once, so a change made while its season loads is kept.
      // A number box empties itself when given something it cannot hold.
      if(pending&&!applied.has(id)){applied.add(id);el.value=take(id,initial,v=>number?(el.value=v,el.value!==''):[...el.options].some(o=>o.value===v))}
      const value=number&&(el.value!==''||initial!=='')?String(Math.max(el.min===''?-Infinity:el.min,el.value)):el.value;
      if(value!==''&&(always||value!==String(initial)))params?.set(id,value);
    }
  }
  function update(params,missing=false){
    if(pending&&[...pending.keys()].some(k=>!known.has(k)))invalid=true;
    $('copyLink').hidden=missing||!homePage;
    $('pageShare').hidden=true;
    const hash='#'+params.toString().replaceAll('%2C',',');
    if(missing||invalid||location.hash!==hash||params.get('view')==='compare')status.textContent=missing?'No verified link for this selection.':invalid?problem||'Some settings in this link are unavailable.':'';
    pending=null;invalid=false;problem='';
    // A place in a list holds only for the list it was in.
    if(!dialog.open&&location.hash!==hash)replace({...historyState(),list:undefined},hash);
  }
  function indexHistory(){
    if(!indexed&&bundles.pro){
      for(const [,nba,pid] of bundles.pro.players)index(pid,nba);
      indexed=true;
    }
  }
  const dialog=$('profile');
  let current,forward,closing=false;
  function dismiss(){
    if(closing)return;
    if(historyState()?.career){closing=true;history.back();return}
    dialog.close();
    if(location.hash.includes('&profile='))replace(historyState(),location.hash.replace(/&profile=[^&]*/,''));
  }
  dialog.oncancel=e=>{e.preventDefault();dismiss()};
  function back(){
    closing=false;
    const prior=current,state=historyState();
    current=undefined;
    if(dialog.open&&prior?.source===location.hash){
      dialog.close();
      forward=location.hash;
      // A reload or followed evidence can leave another page under the dialog. Normal Back needs no redraw.
      if(!prior.live)restoreView(true);
      if(prior.focus&&!prior.live){
        const [box,index,label,y,left,top]=prior.focus;
        requestAnimationFrame(()=>{
          if(location.hash!==prior.source||dialog.open)return;
          const root=$(box),button=index<0?root:root?.querySelectorAll('button')[index];
          if(button?.textContent===label){
            button.focus({preventScroll:true});scrollTo(0,y);
            button.closest('.scroller')?.scrollTo(left,top);
          }
        });
      }
      return true;
    }
    const replay=forward===state?.source,career=state?.career&&state.built===release.built;
    forward=undefined;
    if(returningToEvidence()&&(career||location.hash.includes('&profile='))){
      // The followed page is still drawn. Replace it before the same profile reopens on top.
      restoreView(true);
      current=state;return true;
    }
    if(career&&replay&&people.has(state.career)){
      profile(state.career,true);current={...state,live:true};return true;
    }
    return false;
  }
  // Reload an unaddressed profile independently: Teams and Methods don't use the tab loader.
  async function resume(){
    const state=historyState();
    if(!state?.career||state.built!==release.built||state.source!==location.hash)return;
    const here=()=>historyState()?.career===state.career&&location.hash===state.source&&!dialog.open&&!returningToEvidence();
    if(!here())return;
    try{if(!bundles.careers)await fetchBundle('careers')}
    catch{
      if(here()){
        status.textContent='Career unavailable. ';
        add(status,'button','Retry').onclick=()=>{status.textContent='';resume()};
      }
      return;
    }
    if(!here())return;
    indexCareers();
    if(people.has(state.career))profile(state.career,true);
  }
  async function opened(id,direct,trigger){
    const title=$('profileTitle');
    // A career is a history step even without a public address. Local IDs stay in this build's state.
    if(!direct){
      const cur=historyState(),source=cur?.source??location.hash,box=trigger.closest('[id]');
      const scroller=trigger.closest('.scroller');
      const focus=box&&[box.id,box===trigger?-1:[...box.querySelectorAll('button')].indexOf(trigger),
        trigger.textContent,scrollY,scroller?.scrollLeft,scroller?.scrollTop];
      const state={career:id,source,built:release.built,focus,players:cur?.players};
      try{history[cur?.career?'replaceState':'pushState'](state,'',source)}catch{}
      current={...state,live:true};
    }else current=historyState();
    if(!local.has(id)&&reachedNBA(id)){
      try{await fetchBundle('pro');indexHistory()}
      catch{
        if(title.isConnected)add(dialog,'button','Retry profile link').onclick=e=>{e.target.remove();opened(id,true)};
        return;
      }
    }
    if(!title.isConnected||!dialog.open)return;
    if(!address(id)){add(title.parentNode,'small','No verified link for this player.');return}
    const box=add(title.parentNode,'div');box.hidden=true;
    const field=add(box,'input');field.readOnly=true;field.className='linkField';field.setAttribute('aria-label','Profile link');
    add(box,'span').setAttribute('role','status');
    const button=add(title.parentNode,'button','Copy link');box.before(button);button.onclick=()=>copy(box);
    if(historyState()?.career===id)replace(historyState(),'#view=compare&profile='+address(id));
  }
  const filters={level:'',metric:'ppg',games:0,columns:'all'};
  // The usual pair is what a plain address opens, so it needs no IDs.
  const usual=()=>String(ids)===String(defaults);
  // Before the comparison is drawn. The address follows with its table.
  function players(){
    indexHistory();
    if(!pending)return;
    const keys=take('players',null,v=>{
      const list=v.split(',');
      return v==='none'||(list.length<=3&&list.every(found)&&new Set(list.map(person)).size===list.length);
    });
    const kept=historyState()?.players;
    ids=keys?keys==='none'?[]:keys.split(',').map(person):
      kept?.every(([id,name])=>people.get(id)?.[0][1]===name)?kept.map(([id])=>id):defaults.slice();
    fields(null,filters);
  }
  function compare(){
    const params=new URLSearchParams({view:'compare'}),missing=!usual()&&ids.some(id=>!address(id));
    if(!usual()&&!missing)params.set('players',ids.map(address).join(',')||'none');
    fields(params,filters);
    order(params);
    const player=take('profile',null,found);
    if(player)params.set('profile',player);
    // No address can name these players, so Back and reload find them in this browser's history.
    const kept=missing?ids.map(id=>[id,people.get(id)[0][1]]):undefined;
    if(String(kept)!==String(historyState()?.players))replace({...historyState(),players:kept});
    update(params,missing);
    if(player&&!returningToEvidence())profile(person(player),true);
  }
  function sorted(params,labels,current,initial,key='sort'){
    const value=take(key,pending?initial:current,v=>labels.includes(v.replace(/^-/,'')));
    if(value!==initial)params.set(key,value);
    return [labels.indexOf(value.replace(/^-/,'')),value.startsWith('-')?-1:1];
  }
  // The table all views but NBA Lab share. Scouting's order is written with field names.
  function order(params,key){
    const labels=tabs[tab]===$('scout')?data.scoutColumns.map((k,i)=>i<head.length||scoutBoard.volumeColumns().includes(i)?k:null):head;
    [sort,dir]=sorted(params,labels,sort<0?'':(dir<0?'-':'')+labels[sort],'',key);
  }
  function panelState(params,panel){
    if(pending)panel.open=!!take('open',false,v=>v==='1'&&!panel.hidden);
    if(panel.open&&!panel.hidden)params.set('open','1');
  }
  const recruitClass=()=>({provider:$('provider').options[0].value,year:$('year').options[0].value});
  function recruiting(){
    const params=new URLSearchParams({view:'recruiting'}),panel=$('recruitDetail');
    fields(params,recruitClass());
    order(params);
    panelState(params,panel);
    if(panel.open&&!panel.hidden)fields(params,{classBand:$('classBand').options[0]?.value||'',peerProvider:''});
    update(params);
  }
  function archive(){
    const params=new URLSearchParams({view:'archive'});
    for(const [key,initial] of [['archiveYear',String(data.archive[0])],['archiveMode','teams']]){
      const value=$(key).value;
      if(pending?.has(key)&&pending.get(key)!==value)invalid=true;
      if(value!==initial)params.set(key,value);
    }
    if($('archiveMode').value==='games')fields(params,{archiveTeam:''});
    order(params);
    update(params);
  }
  function coverage(){
    const params=new URLSearchParams({view:'quality'});
    fields(params,{gapSeason:''});
    order(params);
    update(params);
  }
  function transfers(panel,labels,index,direction,school,loaded){
    const params=new URLSearchParams({view:'transfers'});
    order(params,'summarySort');
    panelState(params,panel);
    fields(params,{transferYear:$('transferYear').options[0].value,transferSide:'either',transferMin:''});
    const list=sorted(params,labels,(direction<0?'-':'')+labels[index-1],'-'+labels[7]);
    // Keep a closed list lazy. Only the selected season's file can verify the school.
    school=take('transferSchool',pending?'':school,v=>v.length>0&&v.length<=200);
    if(loaded&&school!==$('transferSchool').value){school='';invalid=true}
    if(school)params.set('transferSchool',school);
    update(params);
    return [list[0]+1,list[1],school];
  }
  function nbaFilters(params){
    const mode=$('nbaMode').value,start=mode==='players'?nbaLab.usualGames():0;
    fields(params,{nbaTeam:''});
    // Early in a season a plain address opens lower than it will later, so always write the number.
    fields(params,{nbaMin:start},mode==='players'&&start<20);
    fields(params,{nbaMinutes:mode==='lineups'?50:0,nbaSet:$('nbaSet').options[0].value,nbaShow:'values'});
    if(mode==='lineups')fields(params,{nbaSize:5});
  }
  function nbaStart(){
    if(!pending)return false;
    fields(null,{nbaMode:'players',nbaYear:$('nbaYear').options[0].value});return true;
  }
  function nbaMembers(params){fields(params,{nbaWith:'',nbaWithout:''})}
  function nbaSort(key,desc,columns){
    if(tabs[tab]!==$('nba'))return [key,desc];
    const params=new URLSearchParams({view:'nba'}),labels=['name','team',...columns];
    fields(params,{nbaMode:'players',nbaYear:$('nbaYear').options[0].value});
    nbaFilters(params);
    if($('nbaMode').value==='lineups')nbaMembers(params);
    const [i,way]=sorted(params,labels,(desc?'-':'')+key,'-'+columns[0]);
    update(params);return [labels[i],way<0];
  }
  function scoutFilters(params){
    const start=scoutMinimum();
    fields(params,{season:data.scoutYears[0],conf:$('conf').options[0].value,scoutRole:''});
    fields(params,{minimum:start},start<5);
    fields(params,Object.fromEntries([...$('board').querySelectorAll('.more input')].map(el=>[el.id,''])));
    if(pending)$('surge').checked=!!take('surge',false,v=>v==='1');
    if($('surge').checked)params?.set('surge','1');
  }
  function scout(){
    const params=new URLSearchParams({view:'scout'});
    scoutFilters(params);
    order(params);
    update(params);
  }
  // Whenever the shared table is drawn, the address says how to draw it again.
  const written={compare,scout,recruiting,archive,quality:coverage,transfers:()=>$('transferList').address()};
  const table=()=>written[tabs[tab].id]?.();
  return {careers,athleteIds,renumbered,buttons,restore,clear,needsHistory,players,opened,back,dismiss,resume,recruiting,transfers,nbaStart,nbaFilters,nbaMembers,nbaSort,scoutFilters,table};
}
