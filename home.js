// Keep the actual dialog (including filters, film notes and scroll) out of the URL.
let evidenceReturn;
// These lists are drawn again on Back, so remember the link's place and page, not the link.
function keepPlace(a){
  const box=a.closest('#lines,#summary,#pairResult,#transferRows,#standings');
  if(box)try{history.replaceState({...historyState(),list:[box.id,[...box.querySelectorAll('a')].indexOf(a),a.hash,page,$('archiveFind').value]},'')}catch{}
}
function evidenceLink(parent,text,hash){
  if(!hash){parent.append(text);return}
  const a=add(parent,'a',text);a.href=hash;a.className='evidenceLink';
  a.onclick=e=>{
    if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
    const top=a.closest('dialog');
    if(!top&&!a.closest('#scoutCompare,#nbaLab')){keepPlace(a);return}
    const dialogs=top?[top,...[...document.querySelectorAll('dialog[open]')].filter(d=>d!==top)]:[];
    const positions=dialogs.map(d=>d.scrollTop),y=scrollY,origin=location.hash;
    for(const dialog of dialogs)dialog.close();
    if(hash===origin)return;
    const token=performance.now();
    try{history.replaceState({...historyState(),evidence:token,list:undefined},'')}catch{return}
    evidenceReturn=()=>{
      if(historyState()?.evidence!==token)return;
      // Back at the entry the visitor left: reopen it if it is still there, and never wait for it again.
      evidenceReturn=null;
      if(location.hash!==origin||!a.isConnected)return;
      for(let i=dialogs.length-1;i>=0;i--){showDialog(dialogs[i]);dialogs[i].scrollTop=positions[i];if(i&&top.id==='filmBrief')dialogs[i].inert=true}
      a.focus({preventScroll:true});scrollTo(0,y);
    };
    evidenceReturn.token=token;evidenceReturn.link=a;
  };
  return a;
}
function returningToEvidence(){return evidenceReturn?.link.isConnected&&historyState()?.evidence===evidenceReturn.token}
// Set by Back until its list is drawn, which can wait for a file.
let listReturn;
const listPage=()=>listReturn?.[3];
addEventListener('popstate',()=>{listReturn=historyState()?.list;requestAnimationFrame(()=>evidenceReturn?.())});
function returnToList(...drawn){
  if(!drawn.includes(listReturn?.[0]))return;
  const [box,place,hash]=listReturn;listReturn=null;
  requestAnimationFrame(()=>{
    const link=$(box)?.querySelectorAll('a')[place];
    if(link?.hash!==hash||!link.offsetParent)return;
    link.focus({preventScroll:true});
    // The page returns to its place by itself. The list's own panel starts at the top.
    link.scrollIntoView({block:'nearest',inline:'nearest'});
  });
}

function teamFinder(college,nba,read,save,choose){
  const teams=new Map();
  for(const select of [college,nba])for(const option of select.options){
    const name=option.text,code=option.value,key=(select===nba?'nba:':'college:')+code;
    const initials=name.split(/\s+/).map(w=>w[0]).join('');
    const alias=key==='college:153'?'UNC':'';
    teams.set(key,{name,select,code,terms:fold(`${name} ${initials} ${code} ${alias}`)});
  }
  const saved=key=>(read(key)||'').split(',').filter(k=>teams.has(k));
  const favorites=new Set(saved('favorites')),query=$('teamQuery'),star=$('favoriteTeam');
  let recent=saved('recent'),kept=recent,current; // `kept` is saved; `recent` also shows teams seen without choosing.
  function buttons(id,keys,title){
    const box=$(id);box.replaceChildren();
    if(title&&keys.length)add(box,'small',title);
    for(const key of keys){
      const team=teams.get(key);
      const link=evidenceLink(box,team.name,'#team='+key);
      link.onclick=e=>{
        if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
        e.preventDefault();
        query.value='';$('teamResults').replaceChildren();choose(team);query.focus();
      };
    }
  }
  query.oninput=()=>{
    const q=fold(query.value.trim());
    const score=({terms,code})=>code.toLowerCase()===q?0:terms.startsWith(q)?1:terms.includes(' '+q)?2:3;
    const matches=q?[...teams.keys()].filter(key=>teams.get(key).terms.includes(q))
      .sort((a,b)=>score(teams.get(a))-score(teams.get(b))):[];
    buttons('teamResults',matches.slice(0,8));
    if(q&&!matches.length)$('teamResults').textContent='No matching team.';
  };
  function shortcuts(){
    star.setAttribute('aria-pressed',favorites.has(current));
    star.textContent=(favorites.has(current)?'Remove favorite: ':'Add favorite: ')+teams.get(current).name;
    buttons('teamFavorites',[...favorites],'Favorites');
    buttons('teamRecent',recent.filter(k=>k!==current),'Recently viewed');
  }
  star.onclick=()=>{
    if(favorites.has(current))favorites.delete(current);else favorites.add(current);
    save('favorites',[...favorites].join(','));shortcuts();
  };
  return (key,chosen)=>{
    const first=list=>[key,...list.filter(k=>k!==key)].slice(0,6);
    current=key;recent=first(recent);
    if(chosen){kept=first(kept);save('recent',kept.join(','))}
    shortcuts();
  };
}

function expectedNBARecord(team,finals){
  const {games,wins}=team;
  if(games<10||finals.length!==games)return null;
  const ids=new Set();
  let scored=0,allowed=0,won=0;
  for(const [id,code,,,,p,a] of finals){
    if(!id||ids.has(id)||code!==team.team||!Number.isInteger(p)||!Number.isInteger(a)||p<=0||a<=0||p===a)return null;
    ids.add(id);scored+=p;allowed+=a;if(p>a)won++;
  }
  if(won!==wins||scored!==team.points)return null;
  const expected=Math.round(10*games/(1+(allowed/scored)**14.1))/10;
  return `Expected ${expected.toFixed(1)}–${(games-expected).toFixed(1)}`;
}

function createTeamHome(){
  if(!data.home||!data.nba)return null;
  const {year,schools}=data.home, season=`${year-1}–${String(year).slice(-2)}`;
  const clubs=nbaLab.teams.filter(t=>t.season===year).sort((a,b)=>a.name.localeCompare(b.name));
  const players=nbaLab.players.filter(p=>p.season===year);
  const byId=new Map(players.map(p=>[p.nba_id,p])), byLocal=new Map(players.map(p=>[p.player_id,p]));
  const college=$('homeCollege'),nba=$('homeNBA'),root=$('teamContent'),heading=document.querySelector('h1');
  const programs=window.programs={},pending=new Map();
  function read(key){try{return localStorage.getItem('pathways.'+key)}catch{return null}}
  function save(key,value){try{localStorage.setItem('pathways.'+key,value)}catch{}}
  // Teams are saved only after the visitor picks one, not for the default.
  let chosen=!!read('recent');
  function choices(el,items,initial){
    for(const [value,label] of items)add(el,'option',label).value=value;
    el.value=read(el.id)||initial;
    if(el.selectedIndex<0)el.value=initial;
    if(el.selectedIndex<0)el.selectedIndex=0;
    el.onchange=()=>{standing=null;chosen=true;save(el.id,el.value);render()};
  }
  choices(college,schools,'153');choices(nba,clubs.map(t=>[t.team,t.name]),'CHA');
  let pro=read('league')==='nba',revision=0,standing=null,followedLink=null,popped=false,popSeq=0;
  $('teamHome').addEventListener('click',e=>{
    if(e.defaultPrevented||e.button||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
    const a=e.target.closest('a[href^="#"]');
    if(!a||a.hash===location.hash)return;
    followedLink=a.hash;
    if(a.closest('#standings,#peerTable'))return;
    const box=a.closest('#homeConf,#teamContent [id]');
    if(!box||box.id==='form')return;
    const links=[...box.querySelectorAll('a')];
    try{window.history.replaceState({...historyState(),teamFocus:[box.id,links.indexOf(a),a.hash]},'')}catch{}
  });
  addEventListener('popstate',()=>{const seq=++popSeq;popped=true;setTimeout(()=>{if(popSeq===seq){popped=false;followedLink=null}},0)});
  for(const [id,flag] of [['homeSchool',false],['homePro',true]])$(id).onclick=()=>{pro=flag;save('league',pro?'nba':'college');render()};
  const remember=teamFinder(college,nba,read,save,({select,code})=>{
    pro=select===nba;save('league',pro?'nba':'college');
    select.value=code;select.onchange();
  });
  // An address nothing can open gives way to the one for the team shown.
  function showSelected(){
    if(location.hash)try{window.history.replaceState(historyState(),'','#team='+(pro?'nba:'+nba.value:'college:'+college.value))}catch{}
  }
  function restoreTeam(hash){
    standing=null;
    if(hash.startsWith('#standings=')){
      const state=parseStandings(hash),known=state?.league==='nba'?['Eastern Conference','Western Conference']:Object.keys(data.home.conferences||{});
      if(state&&(state.slug==='all'||state.season!==year||findConference(known,state.slug))){
        standing=state;pro=state.league==='nba';$('teamWarning').textContent='';
        return;
      }
      $('teamWarning').textContent='Unknown conference or season. Showing your selected team instead.';
      return showSelected();
    }
    const match=/^#team=(nba|college):([A-Z0-9]+)(?:&game=([A-Za-z0-9_-]+)|&through=(\d{4})&span=([1-9]\d{0,2}))?$/.exec(hash);
    $('teamWarning').textContent=hash.startsWith('#team=')?'Unknown team or invalid game link. Showing your selected team instead.':'';
    if(!match||match[4]&&match[1]!=='college')return showSelected();
    const select=match[1]==='nba'?nba:college;
    if(![...select.options].some(o=>o.value===match[2]))return showSelected();
    $('teamWarning').textContent='';
    select.value=match[2];pro=select===nba;
    if(!historyState()?.shown)chosen=true;
    if(chosen){save('league',match[1]);save(select.id,select.value)}
  }
  $('jumpChange').onclick=()=>$('whatChanged').focus();
  const now=new Date();
  let selectedDate=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`;
  const one=v=>Number.isFinite(v)?v.toFixed(1):'—',signed=v=>(v>0?'+':'')+one(v);
  const percent=v=>Number.isFinite(v)?one(v)+'%':'—';
  function load(id){
    if(programs[id])return Promise.resolve(programs[id]);
    if(!pending.has(id))pending.set(id,new Promise((ok,fail)=>{
      const s=add(document.head,'script');s.src=sidecarURL(`program-${id}.js`);
      s.onload=()=>programs[id]?ok(programs[id]):fail();s.onerror=fail;
    }).finally(()=>pending.delete(id)));
    return pending.get(id);
  }
  function strip(items){
    const box=add(root,'div');box.className='teamStrip';
    for(const [key,v,sub,delta] of items){
      const cell=add(box,'div');add(cell,'small',key);
      const stat=add(cell,'b',v);if(delta)stat.className=delta>0?'positive':'negative';
      add(cell,'small',sub);
    }
  }
  function card(id,title,sub){
    const el=add(root,'article');el.id=id;el.className='panel';
    const head=add(el,'div');head.className='teamCardHead';add(head,'h2',title);if(sub)add(head,'small',sub);
    return el;
  }
  function line(el,name,sub,value,note,pid,delta){
    const row=add(el,'div');row.className='teamLine';const left=add(row,'div'),right=add(row,'div');
    const label=add(left,pid?'button':'b',name);
    if(pid)label.onclick=()=>{ids=[pid];$('level').value='';$('games').value=0;$('search').value='';search();$('compare').click();window.scrollTo(0,0)};
    if(sub)add(left,'small',sub);
    const stat=add(right,'strong',value);if(delta)stat.className=delta>0?'positive':'negative';
    if(note)add(right,'small',note);return label;
  }
  function list(el,items,limit,draw,empty){
    if(!items.length){add(el,'p',empty);return}
    items.slice(0,limit).forEach(item=>draw(el,item));
    if(items.length>limit){
      const more=add(el,'details');
      add(more,'summary',`Show ${items.length-limit} more`);
      more.ontoggle=()=>{
        if(!more.open)return;
        more.ontoggle=null;
        for(let i=limit;i<items.length;i++)draw(more,items[i]);
      };
    }
  }
  function loggedLeader(label,side,name,pts){
    if(!side||!name||pts==null)return;
    // Match team_home.py's positive-minute leader and tie rule by game and source ID.
    const leader=side.played.filter(p=>p.seconds>0&&Number.isFinite(p.pts)).sort((a,b)=>b.pts-a.pts||a.id-b.id)[0];
    if(leader?.name!==name||leader.pts!==pts)return;
    const note=label.nextElementSibling;note.replaceChildren();boxPlayer(note,leader,side);note.append(` · ${pts} PTS`);
  }
  function history(team,boxes){
    const box=card('onThisDay','This day in history');
    const date=add(box.firstChild,'input');date.type='date';date.id='historyDate';date.value=selectedDate;date.setAttribute('aria-label','Find games on this month and day before this year');
    const entries=add(box,'div');entries.id='historyList';
    function draw(){
      selectedDate=date.value;entries.replaceChildren();
      if(!selectedDate){add(entries,'p','Choose a date to see past games.');return}
      const games=team.history.filter(g=>g[0].slice(5)===selectedDate.slice(5)&&g[0].slice(0,4)<selectedDate.slice(0,4));
      const wins=games.filter(g=>g[2]>g[3]).length;
      if(games.length)add(entries,'p',`${wins}–${games.length-wins} on this date in earlier years`);
      list(entries,games,4,(el,[day,opponent,pts,against,name,score,gid])=>{
        const label=line(el,opponent,name?`${name} · ${score} PTS`:'Team score only',`${pts>against?'W':'L'} ${pts}–${against}`,day.slice(0,4),null,pts-against);
        if(gid!=null){
          const [side,rival]=boxes.get(gid)||[];
          if(rival){label.replaceChildren();boxTeam(label,{...rival,name:opponent})}
          const result=label.parentElement.nextElementSibling.firstChild,text=result.textContent;
          result.replaceChildren();evidenceLink(result,text,`#team=college:${college.value}&game=${gid}`);
          loggedLeader(label,side,name,score);
        }
      },'No games on this date in earlier years of the archive. Try another date.');
    }
    date.oninput=draw;draw();
  }
  // Values stay within a league. College totals are embedded; NBA needs the season's games.
  const fields=new Map(),opponents=new Map();
  function leagueField(games){
    const league=pro?'nba':'college';
    if(!fields.has(league))fields.set(league,teamField({pro,year,schools,clubs,peers:data.home.peers,conferences:data.home.conferences,games}));
    return fields.get(league);
  }
  let returnPeer;
  function peerComparison(code,field){
    if(!pro&&!data.home.peers)return;
    const league=pro?'nba':'college',values=new Map(field.teams.map(t=>[t.id,t])),team=values.get(code);
    const panel=add(root,'details');panel.id='peerTable';panel.className='panel';
    add(panel,'summary',`Compare teams · ${league==='nba'?'NBA':'College'} ranks & percentiles`);
    // Only Back returns to the entry marked below; choosing the team again does not reopen the panel.
    if(returnPeer?.code===code&&returnPeer.league===league){
      if(historyState()?.peer)panel.open=true;else returnPeer=null;
    }
    panel.ontoggle=()=>{
      if(!panel.open)return;
      panel.ontoggle=null;
      const label=add(panel,'label','Compare with'),select=add(label,'select');select.id='peerChoice';
      add(select,'option','This team only').value='';
      for(const [id,{name}] of values)if(id!==code)add(select,'option',name).value=id;
      if(opponents.get(league)!==code)select.value=opponents.get(league)||'';
      const table=add(panel,'table'),group=peerGroup(label,field,draw);table.setAttribute('aria-label','Compare teams');
      function draw(){
        table.replaceChildren();
        const teams=select.value?[team,values.get(select.value)]:[team];
        const head=table.createTHead().insertRow();
        add(head,'th','Metric').scope='col';
        for(const t of teams){
          const cell=add(head,'th');cell.scope='col';
          const link=evidenceLink(cell,t.name,'#team='+league+':'+t.id);
          if(t.id!==code)link.onclick=e=>{
            if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
            returnPeer={code,league,y:scrollY};
            try{window.history.replaceState({...historyState(),peer:true},'')}catch{}
          };
        }
        const body=table.createTBody();
        for(const [i,{label}] of field.metrics.slice(0,5).entries()){
          const row=body.insertRow();add(row,'th',label.replace(' rating','')).scope='row';
          for(const t of teams){
            const v=t.values[i];
            add(row.insertCell(),'b',Number.isFinite(v)?(i===1?signed(v):one(v)):'—');
          }
        }
        group(table,teams);
      }
      select.onchange=()=>{opponents.set(league,select.value);draw()};draw();
      if(returnPeer?.code===code&&returnPeer.league===league){
        table.querySelector('th:last-child a')?.focus({preventScroll:true});scrollTo(0,returnPeer.y);returnPeer=null;
      }
    };
  }
  function boxPlayer(parent,p,side){
    const record=pro?byId.get(p.id):null;
    if(pro?!record:!data.home.peers[side.id]){parent.textContent=p.name;return}
    const button=add(parent,'button',p.name);
    button.onclick=async()=>{
      if(pro){await labProfile(record.player_id,button);return}
      button.disabled=true;
      try{
        const team=await load(side.id);
        if(!button.isConnected)return;
        if(!refocus(button))return;
        const found=team.roster.find(r=>r[SC.athlete_id]===p.id);
        if(found)detail(found);else button.textContent=p.name+' · No season profile';
      }catch{button.textContent=p.name+' · Retry'}finally{button.disabled=false}
    };
  }
  function boxTeam(parent,side){
    const known=pro?clubs.some(t=>t.team===side.id):data.home.peers[side.id];
    return evidenceLink(parent,side.name,known&&`#team=${pro?'nba':'college'}:${side.id}`);
  }
  let returnGame;
  function recentForm(games,boxes,published,listed){
    const finals=games.filter(([day,,p,a])=>day&&Number.isFinite(p)&&Number.isFinite(a));
    const rows=finals.slice(0,10);
    const key=pro?'nba:'+nba.value:'college:'+college.value;
    const base='#team='+key+'&game=';
    const recent=historyState()?.recent;
    let requested=location.hash.startsWith(base)?location.hash.slice(base.length):'';
    const alias=pro&&window.nbaSeasons[year]?.aliases?.[requested];
    if(typeof alias==='string'&&games.some(g=>g[6]===alias)){
      requested=alias;
      try{window.history.replaceState(historyState(),'',base+alias)}catch{}
    }
    const form=card('form','Recent form','Latest first');
    if(requested){
      const match=games.find(g=>g[6]!=null&&String(g[6])===requested);
      const box=add(form,'div');box.id='linkedGame';box.tabIndex=-1;
      if(match){
        const [day,opp,p,a]=match;
        const score=add(box,'strong',`${day} · `),rival=boxes.get(requested)?.[1];
        if(rival)boxTeam(score,{...rival,name:opp});else score.append(opp);
        score.append(` · ${p>a?'W':'L'} ${p}–${a}`);
        add(box,'p',`Game ${requested} · ${season}`);
        gameBoxes.show(box,boxes.get(requested),{gid:requested,day,year,league:pro?'nba':'college',player:boxPlayer,team:boxTeam});
      }else add(box,'p','Game unavailable for this team and season.');
      const back=add(box,'a','Back to team');back.href='#team='+key;
      if(returnGame?.hash===location.hash)back.onclick=e=>{e.preventDefault();window.history.back()};
      if(!keepScroll)requestAnimationFrame(()=>{
        if(!box.isConnected||tab!==-1||keepScroll)return;
        if(document.activeElement===document.body||document.activeElement===heading)box.focus({preventScroll:true});
        box.scrollIntoView({block:'start'});
      });
    }
    let latestTitle,earlier;
    if(rows.length>=5){
      const parts=[rows.slice(0,5),rows.slice(5)];
      const [last,before]=parts.map(five=>{
        if(five.length<5)return null;
        const total=i=>five.reduce((sum,r)=>sum+r[i],0);
        return {wins:five.filter(r=>r[2]>r[3]).length,scored:total(2)/5,allowed:total(3)/5,margin:(total(2)-total(3))/5};
      });
      const title=add(form,'h3','What changed?');title.id='whatChanged';title.tabIndex=-1;
      add(form,'small','Average scoring margin · points per game');
      const box=add(form,'div');box.className='margins';
      const margins=[last.margin,before?.margin,before?last.margin-before.margin:null];
      ['Last 5','Prior 5','Change'].forEach((title,i)=>{
        const cell=add(box,'div');add(cell,'small',title);
        const number=add(cell,'b',signed(margins[i]));
        if(i===2&&margins[i]<0)number.className='negative';
      });
      // Fixed by completed seasons (sql/margin_range.sql). College has one range for a team's first games and one for later.
      const stages=(data.home.ranges||[]).filter(([league])=>league===(pro?'nba':'college'));
      const usual=stages.filter(([,from])=>from<=finals.length).at(-1),next=stages.find(([,from])=>from>finals.length);
      let typical='';
      if(before&&usual){
        const [,from,points,first,last]=usual;
        typical=`Typical range${next?` in a team’s first ${next[1]-1} games`:stages.length>1?` after ${from-1} games`:''}: 8 in 10 changes are within ±${one(points)} points (${seasonLabel(first)} to ${seasonLabel(last)}). `+
          `This change is ${Math.abs(margins[2].toFixed(1))<=points?'inside':'outside'} it.`;
        add(form,'small',typical).id='changeRange';
      }
      const scale=pro?gameBoxes.ratingScale(finals,boxes,published,release.ratingsThrough||release.nbaThrough):[1,1];
      const tools=gameBoxes.change(form,rows,boxes,{scale,nba:pro,player:boxPlayer,jump:i=>{
        const target=i?earlier.firstChild:latestTitle;
        if(i)earlier.open=true;
        target.focus({preventScroll:true});target.scrollIntoView({block:'center'});
      }});
      const copy=add(tools,'button','Copy report');copy.id='copyReport';
      const report=add(form,'div');report.hidden=true;
      const text=add(report,'textarea');text.id='reportText';text.readOnly=true;text.rows=10;text.setAttribute('aria-label','Report text');
      const note=add(report,'small');note.id='reportNote';note.setAttribute('role','status');
      copy.onclick=()=>{
        const numbers=[...$('changeTable').querySelectorAll('tbody:not([hidden]) tr')]
          .map(r=>r.cells.length===1?r.textContent:`${r.cells[0].textContent}: ${[...r.cells].slice(1).map(c=>c.textContent).join(' | ')}`);
        const list=parts.flatMap((five,i)=>five.length?['',`${i?'Prior':'Last'} ${five.length}: ${five.at(-1)[0]} to ${five[0][0]}`,
          ...five.map(([day,opp,p,a])=>`${day} ${opp} ${p>a?'W':'L'} ${p}–${a}`)]:[]);
        const cutoff=pro?release.nbaThrough+(release.ratingsThrough?`, ratings through ${release.ratingsThrough}`:''):release.collegeThrough;
        text.value=[`${heading.textContent} · ${season} · What changed?`,`Measure: last 5 | prior 5${parts[1].length<5?` (${parts[1].length} played)`:''} | change`,
          `Scoring margin per game: ${margins.map(signed).join(' | ')}`,...(typical?[typical]:[]),...numbers,$('changeNote').textContent+' '+$('changeDetail').textContent,...list,'',
          `Snapshot: finals through ${cutoff}. These numbers do not update.`,
          `Live page (always shows the latest games, so its numbers change): ${siteLink('#team='+key)}`].join('\n');
        report.hidden=false;
        copyText(text,note,location.protocol==='file:'?'Add the #team part to your dashboard address.':'');
      };
      const split=add(form,'div');split.className='formSplit';
      for(const text of ['Games','W–L','Scored','Allowed'])add(split,'small',text);
      for(const [label,s] of [['Last 5',last],['Prior 5',before]]){
        if(s)for(const text of [label,`${s.wins}–${5-s.wins}`,one(s.scored),one(s.allowed)])add(split,'span',text);
      }
      const field=data.home.field?.[pro?'nba':'college'];
      if(field?.every(Number.isFinite)){
        for(const text of ['Field','—',...field.map(one)])add(split,'span',text);
        add(form,'small','Field: all recorded team games this season.').style.display='block';
      }
      add(form,'small','Point margin · oldest → newest');
      const strip=add(form,'div');strip.className='gameStrip';
      const peak=Math.max(1,...rows.map(r=>Math.abs(r[2]-r[3])));
      for(const [day,opp,p,a] of [...rows].reverse()){
        const delta=p-a,mark=add(strip,'span',(delta>0?'+':'')+delta);
        mark.title=`${day} · ${opp} · ${p}–${a}`;
        mark.setAttribute('role','img');mark.setAttribute('aria-label',`${mark.title} · margin ${delta}`);
        mark.className=delta<0?'negative':'positive';
        add(mark,'i').style.height=24*Math.abs(delta)/peak+'px';
      }
      latestTitle=add(form,'h3','Last 5 games');latestTitle.tabIndex=-1;
    }else add(form,'p',!finals.length?listed?`No box score yet this season. ESPN lists a ${listed} record.`:'No games yet this season.':`${rows.length} finals this season · 5 needed for a window, 10 to compare.`);
    function result(target,[day,opp,p,a,name,pts,gid],i){
      const [side,opponent]=boxes.get(gid)||[];
      const note=i<5&&side?.played.length?'Top scorers':pro?'':name&&pts!=null?`${name} · ${pts} PTS`:'Team score only';
      const label=line(target,opp,note,`${p>a?'W':'L'} ${p}–${a}`,day,null,p-a);
      if(i>=5&&!pro)loggedLeader(label,side,name,pts);
      if(gid!=null){
        const score=label.parentElement.nextElementSibling.firstElementChild;
        const link=add(score,'a',score.textContent);link.href=base+gid;
        score.replaceChildren(link);
        if(opponent){
          label.replaceChildren();
          const rival=boxTeam(label,{...opponent,name:opp});
          if(rival)rival.onclick=e=>{
            if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
            try{window.history.replaceState({...historyState(),recent:{game:link.hash,y:scrollY}},'')}catch{}
          };
          if(rival&&recent?.game===link.hash){
            if(i>=5)target.open=true;
            requestAnimationFrame(()=>{if(rival.isConnected){rival.focus({preventScroll:true});scrollTo(0,recent.y)}});
            try{window.history.replaceState({...historyState(),recent:null},'')}catch{}
          }
        }
        link.onclick=e=>{
          if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey)returnGame={hash:link.hash,y:scrollY};
        };
        if(!requested&&returnGame?.hash===link.hash){
          const {y}=returnGame;returnGame=null;
          if(i>=5)target.open=true;
          requestAnimationFrame(()=>{if(link.isConnected){link.focus({preventScroll:true});scrollTo(0,y)}});
        }
        link.setAttribute('aria-label',`${link.textContent} · ${opp} · ${day} · game link`);
        if(i<5&&side)gameBoxes.leaders(target,side,boxPlayer);
      }
    }
    let target=form;
    rows.forEach((row,i)=>{
      if(i===5){target=earlier=add(form,'details');add(target,'summary',`Prior ${rows.length-5} games`)}
      result(target,row,i);
    });
    if(finals.length>10){
      const more=add(form,'details');more.id='seasonResults';
      add(more,'summary',`Rest of season · ${finals.length-10} earlier games`);
      const remaining=finals.slice(10);
      more.ontoggle=()=>{
        if(!more.open)return;
        more.ontoggle=null;remaining.forEach((r,i)=>result(more,r,i+10));
      };
      if(remaining.some(r=>base+r[6]===recent?.game||!requested&&base+r[6]===returnGame?.hash))more.open=true;
    }
  }
  function programRecord(record){
    const panel=card('programHistory','Program history','Completed seasons');
    const request=new RegExp(`^#team=college:${college.value}&through=(\\d{4})&span=([1-9]\\d{0,2})$`).exec(location.hash);
    if(!record){add(panel,'p','No linked historical standings.');if(request)panel.dataset.requested='true';return}
    const box=add(panel,'details');box.id='programRecord';
    add(box,'summary','Records, final AP ranks & NCAA wins');
    const controls=add(box,'div');controls.className='row';
    const end=add(add(controls,'label','Through '),'select');end.id='recordEnd';
    const span=add(add(controls,'label','Last X seasons '),'input');span.id='recordSpan';
    const {seasons,tournament,bounds:[low,high]}=record;
    const first=seasons.at(-1)[0];
    for(let y=release.completed;y>=first;y--)add(end,'option',seasonLabel(y)).value=y;
    Object.assign(span,{type:'number',min:1,max:release.completed-first+1,value:Math.min(10,release.completed-first+1)});
    span.style.width='5.25rem';
    const link=add(controls,'button','Copy history link');link.id='recordLink';
    const csv=add(controls,'button','Season CSV');csv.id='recordCSV';
    link.onclick=()=>{shareTeam(`#team=college:${college.value}&through=${end.value}&span=${span.value}`,revision);$('teamShare').scrollIntoView({block:'nearest'})};
    const body=add(box,'div');
    function draw(){
      body.replaceChildren();
      link.disabled=csv.disabled=!span.value||!span.validity.valid;
      if(link.disabled){add(body,'p',`Choose 1–${span.max} seasons.`);return}
      const last=+end.value,start=last-Number(span.value)+1;
      const inside=([y])=>y>=start&&y<=last;
      const period=seasons.filter(inside),games=tournament.filter(inside);
      csv.disabled=!period.length;
      csv.onclick=()=>downloadCSV(`Program-${college.value}-${start}-${last}`,
        ['Team ID','Ending season','Wins','Losses','Final AP','Observed NCAA games','Observed NCAA wins'],
        period.map(row=>{
          const linked=games.filter(g=>g[0]===row[0]);
          return [college.value,...row,linked.length||null,linked.length?linked.filter(g=>g[3]>g[4]).length:null];
        }));
      const w=period.reduce((s,r)=>s+r[1],0),l=period.reduce((s,r)=>s+r[2],0);
      line(body,'Overall record',`${seasonLabel(start)} through ${seasonLabel(last)} · ${period.length}/${span.value} seasons recorded`,period.length?`${w}–${l}`:'—',w+l?percent(100*w/(w+l)):'—');
      const finishes=period.filter(r=>r[3]!=null);
      line(body,'Final AP finishes','No. 1 / top 10 / top 25',finishes.length?[1,10,25].map(n=>finishes.filter(r=>r[3]<=n).length).join(' / '):'—');
      add(body,'small','Final polls only, not weekly peaks. Missing ranks may reflect shorter polls, unranked teams or gaps.');
      const years=add(body,'details');add(years,'summary','Season records');
      for(const [y,w,l,ap] of period)line(years,seasonLabel(y),'Final AP '+(ap==null?'—':'#'+ap),`${w}–${l}`);
      const leaders=add(body,'div');leaders.id='programLeaders';
      add(leaders,'h3','Season scoring leaders');
      add(leaders,'small','Team PPG leaders · 10+ positive-minute appearances · game logs from 2004–05');
      const tid=+college.value,shown=record.leaders.filter(inside),even=evenPlaces(shown.map(r=>r[4]));
      list(leaders,shown,5,(el,[y,pid,name,gp,ppg])=>{
        const label=line(el,name,seasonLabel(y),even(ppg)+' PPG',`${gp} GP`);
        const button=document.createElement('button');button.textContent=name;label.replaceWith(button);
        button.onclick=async()=>{
          button.disabled=true;
          const key=`scout-${y}`;
          try{
            if(!bundles[key])await fetchBundle(key);
            if(!button.isConnected||tab!==-1||!box.open)return;
            const matches=bundles[key].filter(r=>r[SC.athlete_id]===pid&&r[SC.team_id]===tid&&r[SC.season]===y);
            if(matches.length!==1){button.textContent=name+' · unavailable';return}
            detail(matches[0]);button.textContent=name;
          }catch{button.textContent='Retry · '+name}
          finally{button.disabled=false}
        };
      },'No qualifying logs in this period.');
      const wins=games.filter(r=>r[3]>r[4]);
      const overlap=Math.max(0,Math.min(high,last)-Math.max(low,start)+1);
      const note=`NCAA archive: ${seasonLabel(low)} to ${seasonLabel(high)} · ${overlap}/${span.value} seasons within archive dates. Linked games only; missing games do not establish nonparticipation.`;
      if(!games.length){add(body,'p',(overlap?'No linked NCAA games':'Outside NCAA archive')+' · '+note);return}
      line(body,'NCAA tournament',note,`${wins.length} wins`,`${games.length} games in ${new Set(games.map(g=>g[0])).size} seasons`);
      if(!wins.length){add(body,'p','No wins in linked games.');return}
      add(body,'h3','Observed NCAA wins');
      const undated=wins.filter(g=>!g[1]).length;
      add(body,'small',`No round or pregame rank data. ${undated} undated wins; setting either date excludes them. Filters apply only to the wins list and its CSV.`);
      const filters=add(body,'div');filters.className='row filters';
      const order=add(add(filters,'label','Sort wins'),'select');order.id='winOrder';
      for(const [key,label] of [['recent','Newest first'],['oldest','Oldest first'],['margin','Largest margin'],['close','Smallest margin']])add(order,'option',label).value=key;
      const input=(id,label,type)=>Object.assign(add(add(filters,'label',label),'input'),{id,type});
      const min=input('winMargin','Min. margin','number');min.min=1;min.style.width='5.625rem';
      const from=input('winFrom','From','date'),to=input('winTo','Through date','date');
      const download=add(filters,'button','Wins CSV');download.id='winCSV';
      const results=add(body,'div');results.id='tournamentWins';
      const margin=g=>g[3]-g[4];
      const byDate=(a,b)=>a[0]-b[0]||(a[1]||'').localeCompare(b[1]||'');
      function showWins(){
        results.replaceChildren();download.disabled=true;
        if(!min.validity.valid){add(results,'p','Enter a whole margin of at least 1.');return}
        const lo=from.value,hi=to.value;
        if(!from.validity.valid||!to.validity.valid||lo&&hi&&lo>hi){add(results,'p','Choose a valid date range.');return}
        const rows=wins.filter(g=>margin(g)>=Number(min.value)&&(!lo&&!hi||g[1]&&(!lo||g[1]>=lo)&&(!hi||g[1]<=hi)));
        const sorts={recent:(a,b)=>byDate(b,a),oldest:byDate,margin:(a,b)=>margin(b)-margin(a)||byDate(a,b),close:(a,b)=>margin(a)-margin(b)||byDate(a,b)};
        rows.sort(sorts[order.value]);
        add(results,'small',`${rows.length} of ${wins.length} observed wins`);
        list(results,rows,6,(el,[y,date,opp,p,a])=>line(el,opp,`${seasonLabel(y)} · ${date||'Date unknown'}`,`${p}–${a}`,`+${p-a}`),'No wins match these filters.');
        download.disabled=!rows.length;
        download.onclick=()=>downloadCSV(`NCAA-wins-${tid}-${start}-${last}`,
          ['Team ID','Ending season','Date','Opponent','Points','Allowed','Margin'],rows.map(g=>[tid,...g,margin(g)]));
      }
      order.onchange=min.oninput=from.oninput=to.oninput=showWins;showWins();
    }
    for(const n of [5,10,25,'All']){
      const button=add(controls,'button',String(n));
      button.onclick=()=>{span.value=n==='All'?+end.value-first+1:Math.min(+span.max,n);draw()};
    }
    end.onchange=span.oninput=draw;box.ontoggle=()=>{if(box.open)draw()};
    if(request){
      panel.dataset.requested='true';
      if(+request[1]>=first&&+request[1]<=release.completed&&+request[2]<=+span.max){
        end.value=request[1];span.value=request[2];box.open=true;
        requestAnimationFrame(()=>{if(box.isConnected&&tab===-1)box.querySelector('summary').focus()});
      }else $('teamWarning').textContent='Requested history window unavailable for this program.';
    }
  }
  function conferenceLink(name){
    const link=add($('homeConf'),'a',name+' standings');
    link.href=`#standings=${pro?'nba':'college'}:${standingsSlug(name)}`;conferenceLogo(link,year,name);
  }
  function schoolPage(team,id){
    const m=team.metrics,net=m.off-m.defense;
    conferenceLink(team.conference);
    const field=leagueField();
    strip([['Record',`${m.wins}–${m.gp-m.wins}`,`${m.gp} games`],['Net rating',signed(net),'Raw · per 100 poss.',net],['Offense',one(m.off),'PTS / 100'],['Defense',one(m.defense),'Allowed / 100'],['Pace',one(m.pace),'Poss. / 40'],['Avg. margin',signed(m.margin),'PTS / game']]);
    teamRankings({strip:root.lastElementChild,pro,selected:college.value,field});
    peerComparison(String(id),field);
    const boxes=gameBoxes.college(team.boxes);
    recentForm(team.history.filter(([day])=>day>=`${year-1}-07-01`&&day<`${year}-07-01`),boxes,null,m.listed);
    const roster=team.roster;
    const rotation=card('collegeLeaders','Scoring & workload','Select for game splits');
    const shares=gameBoxes.workload(rotation,boxes,m.gp);
    list(rotation,roster,9,(el,r)=>{
      const label=line(el,r[SC.name],`${r[SC.gp]} GP · ${one(r[SC.mpg])} MPG · ${percent(r[SC.usage_pct])} usage`,one(r[SC.ppg])+' PPG',`${percent(r[SC.ts_pct])} TS`);
      shares(label.parentElement,r[SC.athlete_id]);
      const button=document.createElement('button');button.textContent=label.textContent;button.onclick=()=>detail(r);label.replaceWith(button);
    },'No player box scores available.');
    history(team,boxes);
    programRecord(team.record);
    const alumni=team.alumni.map(i=>byLocal.get(i)).filter(Boolean).sort((a,b)=>b.ppg-a.ppg);
    list(card('alumni','In the NBA',`${alumni.length} linked · ${season}`),alumni,5,(el,p)=>{
      const name=line(el,p.name,null,one(p.ppg)+' PPG',`${percent(p.ts_pct)} TS`,p.player_id);
      const club=add(name.parentElement,'small');
      evidenceLink(club,p.team,clubs.some(t=>t.team===p.team)&&`#team=nba:${p.team}`);
      club.append(`${p.team_count>1?' +':''} · ${p.games} GP`);
      nbaLab.decorate(name,p.player_id,year,true);
    },'No linked NBA appearances this season.');
    list(card('departures','Transfers out','Most recent first'),team.moves,5,(el,[pid,y,dest,tid,before,after,playerName,logo])=>{
      const change=after!=null&&before!=null?after-before:null;
      const name=line(el,playerName,`→ ${dest} · ${y-1}–${String(y).slice(-2)}`,one(after)+' PPG',change==null?'':signed(change)+' vs prior year',pid,change);
      if(y===year&&data.home.peers[tid]){
        const note=name.nextElementSibling;note.textContent='→ ';
        evidenceLink(note,dest,`#team=college:${tid}`);note.append(` · ${season}`);
      }
      collegeLogo(name,y,tid,logo);
    },'No consecutive-season school changes found.');
    const profile=card('possession','Possession breakdown',`${m.sample} rated games`);
    line(profile,'Offensive rebound rate','Share of available offensive rebounds',percent(m.orb));
    line(profile,'Turnovers','Per 100 estimated possessions',one(m.tov));
    const close=team.history.filter(g=>+g[0].slice(0,4)+Number(+g[0].slice(5,7)>6)===year&&Math.abs(g[2]-g[3])<=5);
    const w=close.filter(g=>g[2]>g[3]).length;
    line(profile,'Close finishes','Final margin of five or fewer',`${w}–${close.length-w}`,'W–L');
    add(profile,'p','Net rating is points scored minus points allowed per 100 estimated possessions. Rank is among listed programs, without adjustment for schedule.');
    add(root,'p','Game history includes dated scores back to 1949–50 where available. Earlier scores may lack player boxes. A shared scoring lead shows one player. NBA alumni require a linked college season; + includes multiple NBA teams. Transfers are observed school changes in consecutive playing seasons, not portal entries. Select any linked player for their career.').className='homeFoot';
  }
  function proPage(team,d){
    const code=team.team;
    const groups=d.groups.filter(g=>g[0]===code&&g[5]>0&&Number.isFinite(g[8])).map(g=>({ids:g[1].split('-').filter(Boolean).map(Number),size:g[2],min:g[4],poss:g[5],off:g[6],def:g[7],net:g[8]})).sort((a,b)=>b.min-a.min);
    const units=groups.filter(g=>g.size===5),pairs=groups.filter(g=>g.size===2);
    const total=(arr,key)=>arr.reduce((sum,r)=>sum+r[key],0);
    const weighted=arr=>arr.reduce((s,g)=>s+g.net*g.poss,0)/total(arr,'poss');
    function unit(el,g,...stats){
      const label=line(el,'',...stats);
      nbaLab.members(label,g.ids,year);
    }
    const load=total(units,'min');
    const index=nbaGamesIndex.index(d);
    const finals=index.byTeam.get(code)||[];
    const margin=finals.length===team.games&&finals.every(g=>Number.isFinite(g[5])&&Number.isFinite(g[6]))?finals.reduce((s,g)=>s+g[5]-g[6],0)/finals.length:null;
    const expected=expectedNBARecord(team,finals),games=`${team.games} games`;
    strip([[expected?`Record · ${games}`:'Record',`${team.wins}–${team.games-team.wins}`,expected||games],['Net rating',signed(team.net_rating),'Per 100 poss.',team.net_rating],['Offense',one(team.off_rating),'PTS / 100'],['Defense',one(team.def_rating),'Allowed / 100'],['Pace',one(team.pace),'Poss. / 48'],['Avg. margin',signed(margin),'PTS / game']]);
    if(expected)root.lastElementChild.firstElementChild.lastElementChild.style.letterSpacing='-0.045em';
    const field=leagueField(d.games);
    teamRankings({strip:root.lastElementChild,pro,selected:code,field});
    peerComparison(code,field);
    const boxes=gameBoxes.nba(d,index,code,clubs,byId);
    recentForm([...(index.byTeam.get(code)||[])].sort((a,b)=>b[2].localeCompare(a[2]))
      .map(([gid,,day,opp,host,p,a])=>[day,(host?'vs ':'@ ')+opp,p,a,null,null,gid]),boxes,[team.off_rating,team.def_rating]);
    const logs=new Map();
    for(const row of index.logsByTeam.get(code)||[]){
      const id=row[2];if(!logs.has(id))logs.set(id,{id,sec:0,pts:0,fga:0,fta:0,gp:0});
      const p=logs.get(id);p.gp++;p.sec+=row[3];p.pts+=row[4];p.fga+=row[11];p.fta+=row[15];
    }
    const roster=[...logs.values()].sort((a,b)=>b.sec-a.sec);
    const shots=card('shotLoad','Scoring & workload','Team games · most points first');
    const shares=gameBoxes.workload(shots,boxes,team.games);
    const points=total(roster,'pts');
    list(shots,[...roster].sort((a,b)=>b.pts-a.pts),9,(el,p)=>{
      const player=byId.get(p.id),share=100*p.pts/points,ts=50*p.pts/(p.fga+.44*p.fta);
      const name=line(el,player?.name||`NBA #${p.id}`,`${p.gp} GP · ${one(p.sec/60/p.gp)} MPG`,one(p.pts/p.gp)+' PPG',`${percent(ts)} TS`,player?.player_id);
      if(player)nbaLab.decorate(name,player.player_id,year,true);
      shares(name.parentElement,p.id);
      const bar=add(name.parentElement,'div');bar.className='teamMeter';add(bar,'i').style.width=share+'%';
    },'No logged appearances.');
    const lineups=card('units','Five-man units','Net rating');
    if(load>0)add(lineups,'small',`Top 3 units · ${percent(100*total(units.slice(0,3),'min')/load)} of listed minutes`);
    const order=add(lineups.firstChild,'select');order.setAttribute('aria-label','Rank five-man lineups');
    for(const v of ['Most minutes','Best net · 50+ poss.','Worst net · 50+ poss.'])add(order,'option',v);
    const output=add(lineups,'div');
    function draw(){
      output.replaceChildren();const i=order.selectedIndex;
      const rows=i?units.filter(g=>g.poss>=50).sort((a,b)=>(i===1?1:-1)*(b.net-a.net)):units;
      list(output,rows,4,(el,g)=>unit(el,g,`${fmt(g.min)} min · ${g.poss} poss.`,signed(g.net),`${one(g.off)} OFF / ${one(g.def)} DEF`,null,g.net),'No qualifying units.');
    }
    order.onchange=draw;draw();
    const rotation=card('rotation','Player lineup splits','Net gap');rotation.dataset.team=code;
    const splits=roster.map(p=>{
      const withP=units.filter(g=>g.ids.includes(p.id)),without=units.filter(g=>!g.ids.includes(p.id));
      return {...p,on:weighted(withP),off:weighted(without),a:total(withP,'poss'),b:total(without,'poss')};
    }).filter(p=>p.a>=100&&p.b>=100).sort((a,b)=>(b.on-b.off)-(a.on-a.off));
    list(rotation,splits,6,(el,p)=>{
      const player=byId.get(p.id),gap=p.on-p.off;
      const name=line(el,player?.name||`NBA #${p.id}`,`With ${signed(p.on)} · without ${signed(p.off)}`,signed(gap),`${p.a} / ${p.b} poss.`,player?.player_id,gap);
      if(player)nbaLab.decorate(name,player.player_id,year,true);
    },'Not enough shared possessions to compare.');
    add(rotation,'p','Possession-weighted net rating in listed five-man groups with vs. without the player. At least 100 possessions each way. Not an isolated measure of player impact.');
    const tandems=card('tandems','Two-player combinations','Net vs. team');
    list(tandems,pairs.filter(g=>g.poss>=200).sort((a,b)=>b.net-a.net),5,(el,g)=>{
      const lift=g.net-team.net_rating;
      unit(el,g,`${g.poss} poss. · ${signed(g.net)} net`,signed(lift),'vs. team',null,lift);
    },'No pairs at 200 shared possessions.');
    add(tandems,'p','Ranked by net rating with both players on the floor. Minimum 200 shared possessions.');
    if(expected)add(root,'small','Expected shows the record suggested by points scored and allowed in these games.').className='homeFoot';
    add(root,'p',`Scoring bars show each player’s share of points in team game logs. TS% = points ÷ 2(FGA + 0.44 × FTA). Ratings through ${release.ratingsThrough||release.nbaThrough}; groups through ${release.contextThrough||release.nbaThrough}. Only published groups are included; minute shares are not shares of all team minutes. Source: NBA Stats via hoopR and ESPN.`).className='homeFoot';
  }
  const siteLink=hash=>(location.protocol==='file:'?'':location.origin+location.pathname)+hash;
  async function copyText(field,note,hint,token=revision){
    note.textContent=hint;
    try{
      await navigator.clipboard.writeText(field.value);
      if(token===revision)note.textContent='Copied. '+hint;
    }catch{
      if(token!==revision)return;
      field.select();note.textContent='Copy the selected text. '+hint;
    }
  }
  function shareTeam(hash,token){
    $('teamLink').value=siteLink(hash);$('teamShare').hidden=false;
    return copyText($('teamLink'),$('shareNote'),location.protocol==='file:'?'Append this fragment to your dashboard address.':'Opens the latest team view, not a snapshot.',token);
  }
  function followLinks(code){
    const box=$('teamLinks'),links=teamLinks[code]||[];
    box.replaceChildren();box.hidden=!links.length;
    for(const [kind,label,url] of links){
      const a=add(box,'a',kind==='publication'?`News: ${label}`:label);
      a.href=url;a.target='_blank';a.rel='noopener noreferrer';
      a.setAttribute('aria-label',`${a.textContent} (external site, opens in a new tab)`);
    }
  }
  async function render(retry){
    const token=++revision;
    const fromLink=!!followedLink&&followedLink===location.hash;followedLink=null;
    const backNav=popped&&!fromLink;popped=false;
    const backFocus=backNav?historyState()?.teamFocus:null;
    if(!restoring&&retry!==true)standing=null;
    const teamKey=pro?'nba:'+nba.value:'college:'+college.value,table=standing;
    const hash=table?standingsHash(table):'#team='+teamKey;
    $('teamShare').hidden=true;
    if(table)$('copyLink').before($('copyTeam'));else $('jumpChange').after($('copyTeam'));
    if(!restoring)$('teamWarning').textContent='';
    recordView(hash);
    const game=!table&&location.hash.startsWith(hash+'&game=');
    $('copyTeam').onclick=()=>shareTeam(table||game?location.hash:hash,token);
    $('copyTeam').textContent=table?'Copy standings link':game?'Copy game link':'Copy team link';
    if(!table){
      remember(teamKey,chosen);
      // A reload or Back is not a new choice, so it must not save the default team or undo Clear saved data.
      try{window.history.replaceState({...historyState(),shown:true},'')}catch{}
    }
    college.hidden=pro;nba.hidden=!pro;
    $('homeSchool').setAttribute('aria-pressed',!pro);$('homePro').setAttribute('aria-pressed',pro);
    const club=clubs.find(t=>t.team===nba.value),id=+college.value;
    heading.className='homeHeading';heading.textContent=table?'Standings':pro?club.name:college.selectedOptions[0].text;
    pageTitle(heading.textContent);
    $('kicker').textContent=`${pro?'NBA':'College'} / ${season}${year===active?' · In progress':''} · Finals through ${pro?release.nbaThrough:release.collegeThrough}${pro&&release.ratingsThrough?' · Ratings through '+release.ratingsThrough:''}`;
    $('homeConf').replaceChildren();followLinks(pro&&!table?club.team:null);
    if(table){if(table.season!==year)$('kicker').textContent=`${pro?'NBA':'College'} / ${seasonLabel(table.season)} · Final`}
    else if(pro){
      conferenceLink(nbaConference(club.team,year));
      if(club.logo){const image=document.createElement('img');image.src=club.logo;image.alt='';image.className='club';heading.prepend(image)}
    }else collegeLogo(heading,year,id);
    $('customizeTeam').hidden=true;$('customizeTeam').open=false;
    const control=table&&root.contains(document.activeElement)?document.activeElement.id:'';
    const status=$('teamStatus');status.textContent='';
    delete root.dataset.error;
    root.textContent=table?'Loading standings…':'Loading team data…';
    const canFocus=document.activeElement===document.body||document.activeElement===heading;
    let moved=false;
    const onFocus=()=>{moved=true};
    if(canFocus&&(fromLink||backNav))document.addEventListener('focusin',onFocus,true);
    let payload;
    try{payload=await (table?standingsData(table):pro?nbaLab.load(year):load(id))}
    catch{
      if(token===revision&&tab===-1){
        startupState.fail();
        root.dataset.error='1';
        root.textContent='Team data could not be loaded. ';status.textContent=root.textContent;
        add(root,'button','Retry').onclick=()=>{render(true);saveSoon()};
      }
      return;
    }finally{document.removeEventListener('focusin',onFocus,true)}
    if(token!==revision||tab!==-1)return;
    const finishFocus=isStandings=>{
      if(!canFocus||moved||(document.activeElement!==document.body&&document.activeElement!==heading))return;
      if(fromLink){
        if(!isStandings&&(game||$('programRecord')?.closest('[data-requested]')))return;
        heading.tabIndex=-1;heading.focus({preventScroll:true});
        return;
      }
      if(!backNav)return;
      if(backFocus){
        const [boxId,idx,href]=backFocus,box=$(boxId),links=box?[...box.querySelectorAll('a')]:[];
        const target=(links[idx]?.hash===href?links[idx]:links.find(a=>a.hash===href))||(boxId==='linkedGame'?box:null);
        if(target){target.focus({preventScroll:true});return}
      }
      if(!isStandings&&game)$('linkedGame')?.focus({preventScroll:true});
    };
    root.replaceChildren();
    if(table){
      const field=table.season===year?leagueField(payload?.games):pastField(table,payload?.games);
      heading.textContent=standingsView(root,{state:table,field,games:payload,selected:pro?nba.value:college.value,player:boxPlayer});
      pageTitle(heading.textContent);
      if(table.slug!=='all')conferenceLogo(heading,table.season,heading.textContent.replace(/ (standings|player leaders)$/,''));
      if(control&&document.activeElement===document.body)$(control)?.focus({preventScroll:true});
      finishFocus(true);
      startupState.ready();status.textContent=heading.textContent+' loaded';return;
    }
    if(pro)proPage(club,payload);else schoolPage(payload,id);
    teamLayout(root,pro?'nba':'college');
    finishFocus(false);
    startupState.ready();status.textContent=heading.textContent+' loaded';
  }
  return {render,restoreTeam,load,copyText,siteLink};
}
