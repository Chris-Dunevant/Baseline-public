function createScoutBoard(){
  const volume={scoutMinThrees:'tpa_g',scoutMinFreeThrows:'fta_g'};
  const limits={scoutMinMinutes:'mpg',scoutMinAssists:'apg',scoutMinUsage:'usage_pct',scoutMinRatio:'ast_to',...volume};
  const fields=['season','conf','find','minimum','scoutRole','scoutX','scoutY',...Object.keys(limits)];
  const axes={mpg:'MPG',ppg:'PPG',rpg:'RPG',apg:'APG',usage_pct:'Usage %',ts_pct:'TS %',ast_to:'AST/TO',tpa_g:'3PA/G',fta_g:'FTA/G',gp:'Games',pts100:'PTS / 100',form_change:'Form change'};
  for(const id of ['scoutX','scoutY']){
    for(const [field,label] of Object.entries(axes))add($(id),'option',label).value=field;
    $(id).onchange=plot;
  }
  $('scoutX').value='usage_pct';$('scoutY').value='ts_pct';
  $('plotBuilder').ontoggle=plot;
  function plot(resize=false){
    if(tab!==1||!$('plotBuilder').open)return;
    const x=$('scoutX').value,y=$('scoutY').value,root=$('scatter');
    const points=rows.filter(r=>Number.isFinite(r[SC[x]])&&Number.isFinite(r[SC[y]]));
    const old=resize===true&&root.querySelector('svg');
    if(!old){
      root.replaceChildren();$('plotCSV').disabled=!points.length;
      if(!points.length){add(root,'p','No paired values for these filters.');return}
      $('plotCSV').onclick=()=>downloadCSV(`Scout-${$year()}`,['Player','School','Season','Athlete ID','Team ID','X: '+axes[x],'Y: '+axes[y]],
        points.map(r=>[r[SC.name],r[SC.school],r[SC.season],r[SC.athlete_id],r[SC.team_id],r[SC[x]],r[SC[y]]]));
    }
    if(!points.length)return;
    const title=`${axes[y]} vs ${axes[x]} · ${points.length} of ${rows.length} player-team seasons`;
    if(!old)add(root,'p',title+' · Select a point or open a player in the table below.');
    const w=Math.min(960,Math.max(280,root.clientWidth)),h=260;
    function svg(tag,props,parent){
      const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
      for(const [k,v] of Object.entries(props))node.setAttribute(k,v);
      parent?.append(node);return node;
    }
    const chart=svg('svg',{viewBox:`0 0 ${w} ${h}`,role:'img','aria-label':title},old?null:root);
    function scale(field,horizontal){
      const values=points.map(r=>r[SC[field]]),min=Math.floor(Math.min(...values)),max=Math.max(min+1,Math.ceil(Math.max(...values)));
      const start=horizontal?50:216,end=horizontal?w-27:18;
      const coord=v=>start+(v-min)*(end-start)/(max-min);
      for(let i=0;i<=4;i++){
        const value=min+(max-min)*i/4,pos=coord(value);
        svg('line',{x1:horizontal?pos:50,x2:horizontal?pos:w-27,y1:horizontal?18:pos,y2:horizontal?216:pos,stroke:'var(--edge)'},chart);
        svg('text',{x:horizontal?pos:22,y:horizontal?234:pos+4,'text-anchor':'middle',fill:'currentColor','font-size':11},chart).textContent=fmt(value);
      }
      return coord;
    }
    const cx=scale(x,true),cy=scale(y,false);
    svg('text',{x:w/2,y:255,'text-anchor':'middle',fill:'currentColor','font-size':12},chart).textContent=axes[x];
    svg('text',{x:2,y:10,fill:'currentColor','font-size':11},chart).textContent=axes[y];
    const values=r=>` · ${r[SC.school]} · ${axes[x]} ${r[SC[x]]} · ${axes[y]} ${r[SC[y]]}`;
    for(const r of points){
      const dot=svg('circle',{cx:cx(r[SC[x]]),cy:cy(r[SC[y]]),r:points.length>300?3:5,fill:'var(--series1)',opacity:.68},chart);
      svg('title',{},dot).textContent=r[SC.name]+values(r);
      dot.onclick=()=>detail(r);
    }
    if(old){old.replaceWith(chart);return}
    const text=add(root,'details');add(text,'summary','Chart points as text');
    text.ontoggle=()=>{
      if(!text.open)return;
      text.ontoggle=null;
      const list=add(text,'ul');
      for(const r of points){
        const item=add(list,'li');playerName(item,r);item.append(values(r));
      }
    };
  }
  const key=r=>`${r[SC.season]}:${r[SC.athlete_id]}:${r[SC.team_id]}`;
  const storage='baseline.scout.v1', message=$('scoutMessage');
  let pins=new Set(),saved,restoring;
  try{
    const state=JSON.parse(localStorage.getItem(storage));
    if(Array.isArray(state?.pins))pins=new Set(state.pins);
    if(state?.saved&&data.scoutYears.includes(+state.saved.season))saved=state.saved;
  }catch{}
  function persist(note){
    try{
      localStorage.setItem(storage,JSON.stringify({pins:[...pins],saved}));
      message.textContent=note;
    }catch{message.textContent='Storage unavailable · changes last for this page only.'}
  }
  $('restoreScout').disabled=!saved;
  $('saveScout').onclick=()=>{
    saved=Object.fromEntries(fields.map(id=>[id,$(id).value]));saved.surge=$('surge').checked;
    $('restoreScout').disabled=false;persist('Search saved on this browser.');
  };
  $('restoreScout').onclick=()=>{
    restoring=saved;$('season').value=saved.season;render();
  };
  for(const id in limits)$(id).oninput=render;
  $('scoutRole').onchange=render;
  $('moreFilters').onclick=()=>$('moreFilters').setAttribute('aria-expanded',$('board').classList.toggle('showMore'));
  // A typed volume minimum counts even at zero: it still excludes players with missing attempts.
  const minimums=ids=>Object.keys(ids).filter(id=>ids===volume?$(id).value!=='':+$(id).value>0);
  function filter(list){
    const role=$('scoutRole').value,wanted=minimums(limits),counts=minimums(volume);
    $('moreFilters').textContent='More filters'+(wanted.length?` · ${wanted.length} on`:'');
    if(role)list=list.filter(r=>({G:['G','PG','SG'],F:['F','SF','PF'],C:['C']})[role].includes(r[SC.position]));
    // Exported attempt rates are rounded, so compare the exact total per appearance.
    const value=(r,id)=>id in volume?r[SC[limits[id]]]==null?null:attempts(r,limits[id])/r[SC.gp]:r[SC[limits[id]]];
    const meets=ids=>r=>ids.every(id=>Number.isFinite(value(r,id))&&value(r,id)>=+$(id).value);
    list=list.filter(meets(wanted.filter(id=>!counts.includes(id))));
    const missing=list.filter(r=>counts.some(id=>r[SC[limits[id]]]==null)).length;
    $('volumeNote').textContent=counts.length?`3PA and FTA minimums are per appearance (games with minutes). ${fmt(missing)} ${missing===1?'player':'players'} excluded: attempts missing from at least one game.`:'';
    return list.filter(meets(counts));
  }
  // Only while screening on volume, so the usual table keeps its width.
  const volumeColumns=()=>minimums(volume).length?[SC.tpa_g,SC.fta_g]:[];
  const attempts=(r,field)=>r[SC[field]]==null?null:Math.round(r[SC[field]]*r[SC.gp]);
  function schoolHash(r){
    const id=r[SC.team_id];
    return r[SC.season]===data.home?.year&&data.home.peers[id]&&`#team=college:${id}`;
  }
  function conferenceHash(r){
    const name=r[SC.conference];
    return schoolHash(r)&&data.home.conferences[name]?.includes(r[SC.team_id])&&'#standings=college:'+standingsSlug(name);
  }
  function playerName(parent,r){
    add(parent,'button',r[SC.name]).onclick=()=>detail(r);
  }
  function update(){
    pageLinks.scoutFilters();
    if(returningToEvidence())return;
    if(restoring){
      if(restoring.season===$('season').value){
        // An older saved search has no value for a newer minimum: clear it rather than keep today's.
        for(const id of fields)if(restoring[id]!=null||id in limits)$(id).value=restoring[id]??'';
        $('surge').checked=!!restoring.surge;
        if($('conf').selectedIndex<0){$('conf').selectedIndex=0;message.textContent='Saved conference unavailable. Showing all.'}
        else message.textContent='Search restored.';
      }
      restoring=null;
    }
    const selected=board.filter(r=>pins.has(key(r)));
    const table=$('scoutCompare');table.replaceChildren();
    $('scoutCount').textContent=`Shortlist · ${seasonLabel($year())} · ${selected.length}`;
    if(!selected.length){table.textContent='Open a player in the table to shortlist their season.';return}
    const metrics={Pos:'position',GP:'gp',MPG:'mpg',PPG:'ppg',APG:'apg','AST/TO':'ast_to','3PA/G':'tpa_g','FTA/G':'fta_g','Usage %':'usage_pct','TS %':'ts_pct','Last 5 PPG':'last5','Prior ≤10 PPG':'prior10','Checked GP':'clean_gp'};
    if(selected.length>=2&&$year()===release.year)scoringForm(table,selected);
    const grid=add(table,'table'),head=add(add(grid,'thead'),'tr');grid.setAttribute('aria-label','Shortlist comparison');
    for(const title of ['Player','School',...Object.keys(metrics),'List'])add(head,'th',title).scope='col';
    const body=add(grid,'tbody'),stats=Object.values(metrics),even=stats.map(f=>evenPlaces(selected.map(r=>r[SC[f]])));
    for(const r of selected){
      const row=add(body,'tr');playerName(add(row,'td'),r);evidenceLink(add(row,'td'),r[SC.school],schoolHash(r));
      stats.forEach((f,i)=>add(row,'td',even[i](r[SC[f]])));
      const cell=add(row,'td'),remove=add(cell,'button','Remove');
      const review=add(cell,'button','Review');review.className='reviewFilm';review.onclick=()=>detail(r);
      remove.setAttribute('aria-label','Remove '+r[SC.name]);
      remove.onclick=()=>{pins.delete(key(r));persist('Removed from shortlist.');update()};
    }
  }
  const gameFields=[['observation','Observation',1200],['tags','Tags',160],['question','Question',400],['timestamp','Video timestamp (optional)',16]];
  function scoringForm(parent,selected){
    const box=add(parent,'details');box.id='scoutForm';
    add(box,'summary','Compare scoring form · 2–3 players').style.cssText='cursor:pointer;line-height:2.75rem';
    box.ontoggle=()=>{
      if(!box.open)return;
      box.ontoggle=null;
      add(box,'p','Positive-minute appearances, newest first. Use Review to queue games for film.');
      const controls=add(box,'div'),cards=add(box,'div');
      cards.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px;overflow-wrap:anywhere';
      if(selected.length<=3){selected.forEach(r=>formCard(cards,r));return}
      const choices=selected.map(r=>{
        const label=add(controls,'label'),input=add(label,'input');input.type='checkbox';
        label.append(`${r[SC.name]} · ${r[SC.school]}`);
        return input;
      });
      const compare=add(controls,'button','Compare selected');compare.disabled=true;
      controls.onchange=()=>{
        cards.replaceChildren();
        const n=choices.filter(input=>input.checked).length;
        choices.forEach(input=>input.disabled=n===3&&!input.checked);
        compare.disabled=n<2;
      };
      compare.onclick=()=>{
        cards.replaceChildren();
        selected.forEach((r,i)=>{if(choices[i].checked)formCard(cards,r)});
      };
    };
  }
  function game(parent,r,id,day,opp,table=false){
    const team=r[SC.team_id],pair=window.programs[team]?.boxes?.[id];
    // Player-only observations have no paired final and must not open a game.
    const rival=pair?.[0].id===team?pair[1].id:null;
    evidenceLink(table?add(parent,'td'):parent,fmt(day),rival!=null&&`#team=college:${team}&game=${id}`);
    if(rival==null)add(table?parent.lastChild:parent,'small',' · No paired final');
    if(!table)parent.append(' · ');
    evidenceLink(table?add(parent,'td'):parent,fmt(opp),data.home.peers[rival]&&`#team=college:${rival}`);
  }
  function formCard(cards,r){
    const card=add(cards,'article'),name=r[SC.name];
    const title=add(card,'h3');playerName(title,r);title.append(' · ');evidenceLink(title,r[SC.school],schoolHash(r));
    const status=add(card,'p');status.setAttribute('role','status');
    if(!data.home.schools.some(([id])=>id===r[SC.team_id])){status.textContent='No linked team log.';return}
    async function show(){
      status.textContent='Loading appearances…';
      let team;
      try{team=await homePage.load(r[SC.team_id])}
      catch{
        status.textContent='Log unavailable. ';
        const retry=add(status,'button','Retry');retry.setAttribute('aria-label','Retry '+name);retry.onclick=show;
        return;
      }
      if(!card.isConnected)return;
      const games=team.logs?.[r[SC.athlete_id]];
      if(!games?.length){status.textContent='No linked appearances.';return}
      const windows=[['Last',games.slice(0,5)],['Prior',games.slice(5,15)]].map(([label,rows])=>[`${label} ${rows.length}`,rows]);
      const complete=games.length>=15&&games.length===r[SC.gp]&&games.slice(0,15).every(g=>Number.isFinite(g[4]));
      status.textContent=complete?'': 'Short sample or incomplete log · no full comparison.';
      const means=windows.map(([label,rows])=>{
        const points=rows.map(g=>g[4]).filter(Number.isFinite),n=points.length;
        const mean=n?points.reduce((a,b)=>a+b,0)/n:null;
        add(card,'div',`${label}: ${n?mean.toFixed(1):'—'} PPG · ${n} ${n===1?'game':'games'}`);
        return mean;
      });
      if(complete){
        const change=means[0]-means[1];
        add(card,'strong',`Change: ${change>0?'+':''}${change.toFixed(1)} PPG`);
      }
      const evidence=add(card,'details');
      add(evidence,'summary',`Supporting games · ${name}`).style.cssText='cursor:pointer;line-height:2.75rem';
      for(const [label,rows] of windows){
        if(!rows.length)continue;
        add(evidence,'b',label);
        const list=add(evidence,'ul');
        for(const [id,day,opp,,pts] of rows){
          const item=add(list,'li');game(item,r,id,day,opp);item.append(` · ${fmt(pts)} PTS`);
        }
      }
    }
    show();
  }
  function brief(r,rows,note,annotations){
    const box=$('filmBrief'),modal=$('modal');box.replaceChildren();
    const controls=add(box,'div');controls.className='row';
    add(controls,'button','Close ×').onclick=()=>{modal.inert=false;box.close()};
    add(controls,'button','Print / PDF').onclick=()=>window.print();
    const label=add(controls,'label'),include=add(label,'input');
    include.id='includeFilmNote';include.type='checkbox';label.append('Include private player and game notes');
    add(box,'p',`Second Break · Scouting / ${seasonLabel(r[SC.season])} · built ${release.built.slice(0,10)}`);
    const title=add(box,'h2',r[SC.name]+' · ');title.id='briefTitle';evidenceLink(title,r[SC.school],schoolHash(r));
    add(box,'p',`${r[SC.gp]} games · ${fmt(r[SC.mpg])} MPG · ${fmt(r[SC.ppg])} PPG · ${fmt(r[SC.apg])} APG · ${fmt(r[SC.usage_pct])}% usage`);
    add(box,'p',`Scoring: ${fmt(r[SC.last5])} PPG in last ${Math.min(5,r[SC.gp])} games vs ${fmt(r[SC.prior10])} in prior ${Math.max(0,Math.min(10,r[SC.gp]-5))} games. ${r[SC.clean_gp]} score-checked games.`);
    add(box,'h3','Film queue');
    if(!rows.length)add(box,'p','No games selected.');
    const games=add(box,'ol');
    for(const [id,day,opp,min,pts,reb,ast,tov] of rows){
      const item=add(games,'li');game(item,r,id,day,opp);item.append(` (#${id}) · ${fmt(min)} MIN · ${fmt(pts)} PTS · ${fmt(reb)} REB · ${fmt(ast)} AST · ${fmt(tov)} TO`);
    }
    const observation=add(box,'p');observation.style.whiteSpace='pre-wrap';
    include.onchange=()=>{
      observation.textContent=include.checked?note:'';
      rows.forEach(([id],i)=>{
        const item=games.children[i],entry=annotations[id];
        item.querySelector('p')?.remove();
        if(!include.checked||!entry)return;
        const lines=gameFields.filter(([field])=>entry[field]).map(([field,title])=>`${title}: ${entry[field]}`);
        add(item,'p',[entry.date,...lines].join('\n')).style.whiteSpace='pre-wrap';
      });
    };
    add(box,'small',`Source: hoopR ${r[SC.athlete_id]} · positive-minute appearances only. ${active===r[SC.season]?'Provisional through '+release.collegeThrough+'. ':''}Missing values are not zeros. Check role and opponent context on film.`);
    box.oncancel=()=>{modal.inert=false};
    box.onclose=()=>{modal.inert=false;if(!evidenceReturn)box.replaceChildren()};
    modal.inert=true;showDialog(box);
  }
  function film(r){
    if(r[SC.season]!==release.year||!data.home.schools.some(([id])=>id===r[SC.team_id]))return;
    const storageKey='baseline.film.v1.'+key(r);
    const box=add($('detail'),'details');box.id='filmLog';
    add(box,'summary','Game log & film queue');
    const note=add(add(box,'label','Film question · saved on this browser, not encrypted'),'textarea');
    note.id='filmNote';note.maxLength=1200;
    const status=add(box,'p'),holder=add(box,'div');holder.className='filmRows';
    const editors=add(box,'div');
    add(box,'style','@media print{#filmLog{display:none!important}}');
    let marked=new Set(),annotations={};
    try{
      const state=JSON.parse(localStorage.getItem(storageKey));
      if(state){note.value=state.note??'';marked=new Set(state.games);annotations=state.annotations??{}}
    }catch{}
    function save(){
      if(!pins.has(key(r))){$('scoutPin')?.click()}
      try{
        localStorage.setItem(storageKey,JSON.stringify({games:[...marked],note:note.value,annotations}));
        status.textContent=`${marked.size} queued · saved locally`;
      }catch{status.textContent='Browser storage unavailable. Not saved.'}
    }
    note.oninput=save;
    function editGames(rows){
      editors.replaceChildren();
      if(marked.size)add(editors,'p','Private on this browser · unchecking a game hides its notes. Clear note and queue deletes them.');
      for(const [gid,day,opp] of rows){
        if(!marked.has(gid))continue;
        const group=add(editors,'div'),entry=annotations[gid]??{};
        group.className='gameNote';
        const title=add(group,'h3');game(title,r,gid,day,opp);title.append(` (#${gid})`);
        const date=add(group,'small',entry.date?'Edited '+entry.date:'');
        for(const [field,title,length] of gameFields){
          const control=add(add(group,'label',title),field==='observation'?'textarea':'input');
          control.value=entry[field]??'';control.maxLength=length;control.autocomplete='off';
          if(control.tagName==='INPUT'){control.style.width='100%';control.style.height='auto'}
          if(field==='timestamp')control.placeholder='mm:ss or h:mm:ss';
          control.oninput=()=>{
            entry[field]=control.value;
            if(gameFields.some(([name])=>entry[name])){
              entry.date=new Date().toLocaleDateString('sv-SE');
              date.textContent='Edited '+entry.date;annotations[gid]=entry;
            }else{delete annotations[gid];date.textContent=''}
            save();
          };
        }
      }
    }
    const report=add(box,'button','Preview scouting brief');report.id='makeBrief';report.disabled=true;
    const clear=add(box,'button','Clear note and queue');
    clear.onclick=()=>{
      note.value='';marked.clear();annotations={};editors.replaceChildren();holder.querySelectorAll('input').forEach(i=>i.checked=false);
      try{localStorage.removeItem(storageKey);status.textContent='Cleared.'}catch{status.textContent='Could not clear storage.'}
    };
    async function show(){
      holder.textContent='Loading appearances…';
      try{
        const team=await homePage.load(r[SC.team_id]);
        if(!box.isConnected)return;
        const rows=team.logs?.[r[SC.athlete_id]];
        if(!rows?.length){holder.textContent='No linked appearances.';return}
        report.disabled=false;report.onclick=()=>brief(r,rows.filter(([gid])=>marked.has(gid)),note.value,annotations);
        editGames(rows);
        holder.replaceChildren();
        status.textContent=`${marked.size} queued · ${rows.length} positive-minute appearances`;
        const t=add(holder,'table'),head=add(add(t,'thead'),'tr');t.setAttribute('aria-label','Game log & film queue');
        for(const title of ['Queue','Date','Opponent','MIN','PTS','REB','AST','TO'])add(head,'th',title).scope='col';
        const body=add(t,'tbody');
        for(const [gid,day,opp,...stats] of rows){
          const row=add(body,'tr'),input=add(add(row,'td'),'input');
          input.type='checkbox';input.checked=marked.has(gid);input.setAttribute('aria-label',`Queue ${day} ${opp}`);
          input.onchange=()=>{if(input.checked)marked.add(gid);else marked.delete(gid);editGames(rows);save()};
          game(row,r,gid,day,opp,true);
          for(const value of stats)add(row,'td',fmt(value));
        }
      }catch{holder.textContent='Log unavailable. ';add(holder,'button','Retry').onclick=show}
    }
    box.ontoggle=()=>{if(box.open){box.ontoggle=null;show()}};
  }
  function action(r){
    // A saved brief belongs to the previous profile, even if its own link is still connected.
    $('filmBrief').replaceChildren();
    if(schoolHash(r)){
      const [school,conference]=$('school').children,name=r[SC.conference];
      school.lastChild.remove();evidenceLink(school,r[SC.school],schoolHash(r));
      if(conferenceHash(r)){
        conference.lastChild.remove();evidenceLink(conference,name,conferenceHash(r));
      }
    }
    add($('detail'),'p',`Position: ${fmt(r[SC.position])} · AST/TO: ${fmt(r[SC.ast_to])} · No ratio for zero turnovers or incomplete counts.`);
    add($('detail'),'p',`Shooting volume: ${fmt(r[SC.tpa_g])} 3PA/G (${fmt(attempts(r,'tpa_g'))}) · ${fmt(r[SC.fta_g])} FTA/G (${fmt(attempts(r,'fta_g'))}) in ${r[SC.gp]} positive-minute appearances, ${fmt(r[SC.minutes])} minutes.`);
    film(r);
    if($('scout').hidden)return;
    const button=add($('detail'),'button');button.id='scoutPin';
    const label=()=>{button.textContent=pins.has(key(r))?'Remove from shortlist':'Add to shortlist'};
    label();button.onclick=()=>{
      if(pins.has(key(r)))pins.delete(key(r));else pins.add(key(r));
      persist('Shortlist updated.');label();update();
    };
  }
  return {filter,volumeColumns,attempts,update,action,plot,schoolHash,conferenceHash,playerName};
}
