// Standings, league rankings and player leaders share one table. Team ranks come from teamField.
const standingsSlug=name=>name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
// Archive abbreviations and ESPN names for the same conference, checked by each season's membership.
// ESPN's “Metro Conference” is the MAAC. The archive's “Metro” is an older, separate league.
const conferenceNames={'atlantic-10-conference':'a-10','atlantic-sun-conference':'a-sun','atlantic-coast-conference':'acc','america-east-conference':'ameast',
  'coastal-athletic-association':'caa','conference-usa':'cusa','metro-conference':'maac','mid-american-conference':'mac','mid-eastern-athletic-conference':'meac',
  'missouri-valley-conference':'mvc','mountain-west-conference':'mwc','northeast-conference':'nec','ohio-valley-conference':'ovc','southeastern-conference':'sec',
  'southwestern-athletic-conference':'swac','west-coast-conference':'wcc','american-conference':'american','aac':'american',
  // Names used only in earlier seasons.
  'metro-atlantic-athletic-conference':'maac','western-athletic-conference':'wac','mid-continent-conference':'mid-cont','pac-10':'pac-12','great-west':'gwc',
  'division-i-independents':'ind','atlantic-10-east':'a-10-east','atlantic-10-west':'a-10-west','mid-american-east':'mac-east','mid-american-west':'mac-west',
  'ohio-valley-east':'ovc-east','ohio-valley-west':'ovc-west','conference-usa-east':'cusa-east','conference-usa-west':'cusa-west',
  'asun-conference-east':'a-sun-east','asun-conference-west':'a-sun-west','patriot-league-south':'patriot-south',
  'mid-eastern-athletic-north':'meac-northern','mid-eastern-athletic-south':'meac-southern',
  // ESPN gave these 2020–21 divisions bare names.
  'east':'sun-belt-east','west':'sun-belt-west','north':'patriot-north','central':'patriot-central'};
function findConference(names,slug){
  const short=s=>conferenceNames[s]||s.replace(/-(conference|league)$/,'');
  return names.find(n=>standingsSlug(n)===slug)||names.find(n=>short(standingsSlug(n))===short(slug));
}
function standingsSeasons(league){
  const year=data.home.year;
  // NBA conferences are mapped from 1996–97. College uses published records from the season archive.
  if(league==='nba')return Array.from({length:year-1996},(_,i)=>year-i);
  return [year,...(data.archive||[]).filter(y=>y<year).sort((a,b)=>b-a)];
}
function parseStandings(hash){
  const q=new URLSearchParams(hash.slice(1)),match=/^(nba|college):([a-z0-9-]+)$/.exec(q.get('standings')||'');
  if(!match)return null;
  const [,league,slug]=match,season=Number(q.get('season')||data.home.year),sort=q.get('sort')||'';
  if(!standingsSeasons(league).includes(season)||!/^(-?[a-z]+)?$/.test(sort))return null;
  const players=q.get('view')==='players'&&season===data.home.year;
  return {league,slug,season,sort,players,total:q.get('per')==='total',conference:q.get('games')==='conference'&&conferenceScope({league,season,players}),
    page:q.get('page')==='team'?'team':Math.max(1,parseInt(q.get('page'))||1),find:q.get('find')||''};
}
// In 2022–26, net rating over five conference games correlated .64 with the rest of the schedule, against .42 over one.
const minConferenceGames=5;
// Only this season's college file separates conference games. NBA Stats rates whole seasons only.
const conferenceScope=s=>s.league==='college'&&s.season===data.home.year&&!s.players;
function standingsHash(s){
  return `#standings=${s.league}:${s.slug}`+(s.season!==data.home.year?`&season=${s.season}`:'')+(s.players?'&view=players':'')+
    (s.players&&s.total?'&per=total':'')+(s.conference&&conferenceScope(s)?'&games=conference':'')+(s.sort?`&sort=${s.sort}`:'')+(s.page!==1?`&page=${s.page}`:'')+(s.find?`&find=${encodeURIComponent(s.find)}`:'');
}
async function standingsData({league,season,players}){
  if(league==='nba')return nbaLab.load(season);
  const ready=()=>players?collegeYears[season]?.totals?.length:collegeYears[season]?.teams?.length;
  if(season===data.home.year&&!players||ready())return;
  await new Promise((ok,fail)=>{
    const script=add(document.head,'script');
    script.onload=script.onerror=()=>{script.remove();if(ready())ok();else{delete collegeYears[season];fail()}};
    script.src=sidecarURL(`college-${season}.js`);
  });
}
function pastField({league,season},games){
  if(league==='college')return {teams:collegeYears[season].teams.map(([,name,conference,w,l,cw,cl,scored,allowed,srs,sos,ap])=>({
    id:name,name,conference,games:w+l,wins:w,record:`${w}–${l}`,conf:cw==null||cl==null?null:[cw,cl],scored,allowed,
    values:[w+l?100*w/(w+l):null,null,null,null,null,scored==null||allowed==null?null:scored-allowed].map(exact),srs,sos,ap}))};
  const clubs=new Map();
  for(const [,team,,,,p,a] of games){
    if(!clubs.has(team))clubs.set(team,{team,games:0,wins:0,name:(data.home.clubs||[]).find(c=>c[0]===team&&c[2]<=season&&c[3]>=season)?.[1]||team});
    const club=clubs.get(team);club.games++;club.wins+=p>a;
  }
  return teamField({pro:true,year:season,clubs:[...clubs.values()],games});
}
// Totals from game logs. A traded player has one row per team.
function leaderRows(pro,field,games){
  const teams=new Map(field.teams.map(t=>[t.id,t]));
  let rows;
  if(pro){
    const players=new Map(),names=new Map(nbaLab.players.filter(p=>p.season===data.home.year).map(p=>[p.nba_id,p.name]));
    for(const g of games.logs){
      const key=g[1]+':'+g[2];
      if(!players.has(key))players.set(key,{team:g[1],id:g[2],name:names.get(g[2])||`NBA #${g[2]}`,gp:0,min:0,pts:0,reb:0,ast:0,stl:0,blk:0,pm:0});
      const p=players.get(key);p.gp++;p.min+=g[3]/60;
      ['pts','reb','ast','stl','blk'].forEach((k,i)=>{p[k]+=g[4+i]});
      p.pm=g[16]==null||p.pm==null?null:p.pm+g[16];
    }
    rows=[...players.values()];
  }else rows=collegeYears[data.home.year].totals.map(([team,id,name,gp,min,pts,reb,ast,stl,blk])=>({team:String(team),id,name,gp,min,pts,reb,ast,stl,blk}));
  return rows.filter(p=>teams.has(p.team)).map(p=>({...p,key:p.team+':'+p.id,club:teams.get(p.team),conference:teams.get(p.team).conference}));
}
// A team's row from the games in its conference record. Rates divide totals from the same rated games.
function conferenceGames(t){
  const [pts,against,rated=0,ratedPts,ratedAgainst,poss,paced=0,pace=null]=data.home.confGames?.[t.id]||[],played=t.conf[0]+t.conf[1];
  const per=(v,n)=>v!=null&&n?v/n:null,gap=(a,b)=>a==null||b==null?null:a-b;
  const off=per(ratedPts,poss/100),def=per(ratedAgainst,poss/100),scored=per(pts,played),allowed=per(against,played);
  return {...t,all:t,played,rated,paced,scored,allowed,values:[t.values[0],gap(off,def),off,def,pace,gap(scored,allowed)].map(exact)};
}
function standingsView(root,{state,field,games,selected,player}){
  const pro=state.league==='nba',year=data.home.year,past=state.season!==year,season=seasonLabel(state.season);
  const names=[...new Set(field.teams.map(t=>t.conference).filter(Boolean))].sort();
  const match=state.slug==='all'?null:findConference(names,state.slug),missing=state.slug!=='all'&&!match;
  const everyone=pro?'NBA':data.home.collegeLabel||'NCAA Division I',title=match||everyone;
  state.slug=match?standingsSlug(match):'all';
  const through=past?'Final':pro?release.nbaThrough:release.collegeThrough;
  const finite=Number.isFinite,share=r=>r&&r[0]+r[1]?r[0]/(r[0]+r[1]):null,record=r=>r?`${r[0]}–${r[1]}`:'—';
  const one=v=>finite(v)?v.toFixed(1):'—',signed=v=>finite(v)?(v>0?'+':'')+v.toFixed(1):'—';
  const go=change=>{location.hash=standingsHash({...state,page:1,find:'',...change})};
  const metric=i=>t=>t.values[i];
  const league=t=>{const r=field.metrics[1].rank(t.values[1]);return r?`#${r.rank} of ${r.of}`:'Unranked'};
  const conference={key:'conference',title:'Conference',text:r=>r.conference||'—',
    href:r=>r.conference&&standingsHash({...state,slug:standingsSlug(r.conference),page:1,find:''})};
  const idle=t=>!past&&t.games===0;
  let columns,usual,own,rows;
  if(state.players){
    const value=key=>p=>p[key]==null?null:state.total?p[key]:p[key]/p.gp;
    const number=v=>!finite(v)?'—':state.total?Math.round(v).toLocaleString('en-US'):v.toFixed(1);
    const stat=(key,title)=>({key,title,value:value(key),text:p=>number(value(key)(p))});
    columns=[{key:'player',title:'Player',text:p=>p.name,cell:(cell,p)=>player(cell,p,{id:pro?p.team:+p.team})},
      {key:'team',title:'Team',text:p=>p.club.name,href:p=>`#team=${state.league}:${p.team}`},...(match?[]:[conference]),
      {key:'gp',title:'GP',value:p=>p.gp,text:p=>String(p.gp)},
      stat('min','MIN'),stat('pts','PTS'),stat('reb','REB'),stat('ast','AST'),stat('stl','STL'),stat('blk','BLK')];
    if(pro)columns.push({key:'pm',title:'+/−',value:value('pm'),text:p=>(value('pm')(p)>0?'+':'')+number(value('pm')(p))});
    usual='pts';rows=leaderRows(pro,field,games);
    if(!state.total)rows=rows.filter(p=>p.gp>=(pro?.7:.75)*p.club.games);
  }else{
    // A former club code, such as SEA, has no current team page. Archive schools have no team ID.
    const page=t=>!past||pro&&nbaLab.teams.some(c=>c.season===year&&c.team===t.id)?`#team=${state.league}:${t.id}`:null;
    columns=[{key:'team',title:'Team',text:t=>t.name,href:page},...(match?[]:[conference]),
      // Before a team's first conference game its record sorts as .500. Overall record separates ties. A team yet to play has no place.
      {key:'conf',title:'Conf.',value:t=>t.conf&&!idle(t)?(share(t.conf)??.5)*1e6+(share([t.wins,t.games-t.wins])??0):null,
        text:t=>record(t.conf),note:t=>t.published&&`ESPN: ${t.published}`},
      {key:'win',title:'Overall',value:metric(0),text:t=>t.record}];
    if(!past||pro)columns.push({key:'last',title:'Last 10',value:t=>share(t.last),text:t=>record(t.last)});
    columns.push({key:'scored',title:'PTS',value:t=>t.scored,text:t=>one(t.scored)},
      {key:'allowed',title:'Allowed',lower:true,value:t=>t.allowed,text:t=>one(t.allowed)},
      {key:'margin',title:'Margin',value:metric(5),text:t=>signed(t.values[5])});
    if(!past)columns.push({key:'net',title:pro?'Net':'Raw net',value:metric(1),text:t=>signed(t.values[1]),note:match&&league},
      {key:'off',title:'Offense',value:metric(2),text:t=>one(t.values[2])},
      {key:'def',title:'Defense',lower:true,value:metric(3),text:t=>one(t.values[3])},
      {key:'pace',title:'Pace',value:metric(4),text:t=>one(t.values[4])});
    else if(!pro)columns.push({key:'srs',title:'SRS',value:t=>t.srs,text:t=>signed(t.srs)},{key:'sos',title:'SOS',value:t=>t.sos,text:t=>signed(t.sos)},
      {key:'ap',title:'Final AP',lower:true,value:t=>t.ap,text:t=>t.ap==null?'—':String(t.ap)});
    usual=match&&!pro?'conf':'win';rows=field.teams;
    if(state.conference){
      rows=rows.map(conferenceGames);
      const games={scored:'played',allowed:'played',margin:'played',net:'rated',off:'rated',def:'rated',pace:'paced'};
      for(const c of columns)if(games[c.key]){
        c.sample=t=>t[games[c.key]];
        c.note=t=>`All ${c.text(t.all)}`+(c.key==='pace'&&t.paced<t.rated?` · ${t.paced} of ${t.played} games`:'');
      }
      columns.splice(columns.findIndex(c=>c.key==='last'),1,{key:'games',title:'Conf. GP',value:t=>t.played,text:t=>String(t.played),
        note:t=>t.rated<t.played&&`${t.rated} rated`});
    }
  }
  for(const c of columns)if(c.value){const value=c.value;c.value=r=>exact(value(r))}
  rows=rows.filter(r=>!match||r.conference===match);
  if(!state.players)own=rows.find(t=>t.id===selected);
  let reverse=state.sort.startsWith('-'),key=state.sort.replace('-','')||usual;
  if(!columns.some(c=>c.key===key)){key=usual;reverse=false;state.sort=''}

  const panel=add(root,'article');panel.id='standingsView';panel.className='panel';
  const bar=add(panel,'div');bar.className='row';
  function choice(id,name,items,value,change){
    const select=add(add(bar,'label',name+' '),'select');select.id=id;
    for(const [v,text] of items)add(select,'option',text).value=v;
    select.value=value;select.onchange=()=>change(select.value);
  }
  choice('standingsConference','Conference',[['all','All '+everyone],...names.map(n=>[standingsSlug(n),n])],state.slug,slug=>go({slug}));
  choice('standingsSeason','Season',standingsSeasons(state.league).map(y=>[y,seasonLabel(y)]),state.season,v=>{
    const current=pro?names:Object.keys(data.home.conferences||{});
    go({season:+v,players:state.players&&+v===year,sort:'',slug:+v!==year||findConference(current,state.slug)?state.slug:'all'});
  });
  if(!past)choice('standingsShow','Show',[['teams','Teams'],...(pro?[]:[['conference','Conf. games']]),['players','Player leaders']],state.players?'players':state.conference?'conference':'teams',
    v=>go({players:v==='players',conference:v==='conference',...(state.players||v==='players'?{sort:''}:{find:state.find})}));
  if(state.players)choice('standingsPer','Values',[['game','Per game'],['total','Totals']],state.total?'total':'game',v=>go({total:v==='total',find:state.find}));
  const find=add(add(bar,'label','Find '),'input');find.type='search';find.id='standingsFind';find.value=state.find;find.placeholder=state.players?'Player or team':'Team';
  const jump=own&&add(bar,'button','Show '+own.name),csv=add(bar,'button','CSV');csv.id='standingsCSV';
  const home=!past&&field.teams.find(t=>t.id===selected);
  if(home)add(bar,'a','Back to '+home.name).href=`#team=${state.league}:${home.id}`;

  if(missing)add(panel,'p',`That conference is not listed under the same name in ${season}. Showing every team.`).id='standingsMissing';
  if(state.players&&!rows.length)add(panel,'p','No player box scores yet this season.').id='standingsEmpty';
  if(state.conference&&rows.some(t=>t.played<minConferenceGames)){
    const count=n=>rows.filter(t=>t.played>=n).length;
    add(panel,'p',count(1)?`${count(1)} of ${rows.length} teams have played a conference game; ${count(minConferenceGames)||'none'} have played five. Teams need five to be ranked by these figures.`:
      'No team here has played a conference game yet.').id='standingsSample';
  }
  const scroll=add(panel,'div');scroll.className='standingsScroll';scroll.tabIndex=0;scroll.setAttribute('role','region');
  scroll.setAttribute('aria-label',title+(state.players?' player leaders':' standings')+', scrolls sideways');
  const table=add(scroll,'table');table.id='standings';table.classList.toggle('conferenceOnly',!!state.conference);add(table,'caption',`${state.conference?'Conference games only · ':''}${season} · ${past?'final':'through '+through}`);
  const head=table.createTHead().insertRow(),body=table.createTBody();
  add(head,'th','#').scope='col';
  for(const [i,c] of columns.entries()){
    const th=add(head,'th');th.scope='col';th.dataset.key=c.key;if(!i)th.className='name';
    add(th,'button',c.title).onclick=()=>{reverse=c.key===key&&!reverse;key=c.key;state.sort=(reverse?'-':'')+key;state.page=1;draw()};
  }
  // Keep focused controls clear of the fixed headings and name column.
  new ResizeObserver(()=>{const name=head.cells[1];scroll.style.scrollPadding=`${name.offsetHeight}px 0 0 ${name.offsetWidth}px`}).observe(head.cells[1]);
  // Browsers skip this when a sliver still shows. Keyboard only, so a click never moves the table.
  scroll.addEventListener('focusin',({target})=>{
    if(target.matches(':focus-visible')&&!target.closest('.name'))target.scrollIntoView({block:'nearest',inline:'nearest'});
  });
  const pages=add(panel,'div');pages.className='row';pages.id='standingsPages';
  const size=50,first=add(pages,'button','First'),prev=add(pages,'button','Previous'),status=add(pages,'span'),next=add(pages,'button','Next'),last=add(pages,'button','Last');
  status.setAttribute('role','status');
  let shown=[],place;
  function draw(){
    const column=columns.find(c=>c.key===key),byName=(a,b)=>a.name.localeCompare(b.name)||String(a.key??a.id).localeCompare(String(b.key??b.id));
    const best=(a,b)=>column.lower?a-b:b-a,value=r=>column.value(r),known=r=>!!column.value&&finite(value(r)),ranked=r=>known(r)&&!idle(r)&&!(column.sample?.(r)<minConferenceGames),q=fold(state.find.trim());
    const places=new Map();
    rows.filter(ranked).map(value).sort(best).forEach((v,i)=>{if(!places.has(v))places.set(v,i+1)});
    place=r=>ranked(r)?places.get(value(r)):null;
    // Small samples, then missing values, stay last in either direction. Search never changes a rank.
    shown=rows.filter(r=>!q||fold(`${r.name} ${r.club?.name||''} ${r.id}`).includes(q)).sort((a,b)=>!column.value?
      (reverse?-1:1)*(column.text(a).localeCompare(column.text(b))||byName(a,b)):
      ranked(b)-ranked(a)||known(b)-known(a)||known(a)&&(reverse?-1:1)*(best(value(a),value(b))||byName(a,b))||byName(a,b));
    const count=Math.max(1,Math.ceil(shown.length/size)),toOwn=state.page==='team';
    if(toOwn)state.page=1+Math.floor(Math.max(0,shown.indexOf(own))/size);
    state.page=Math.min(state.page,count);
    for(const th of head.children){
      if(th.dataset.key!==key){th.removeAttribute('aria-sort');continue}
      th.setAttribute('aria-sort',(!column.value||!!column.lower)!==reverse?'ascending':'descending');
    }
    body.replaceChildren();
    const start=(state.page-1)*size;
    for(const r of shown.slice(start,start+size)){
      const row=body.insertRow();row.dataset.team=state.players?r.team:r.id;
      if(state.players)row.dataset.player=r.id;
      if(own&&r===own)row.setAttribute('aria-current','true');
      add(row,'td',place(r)??'—');
      columns.forEach((c,i)=>{
        const cell=add(row,i?'td':'th');cell.dataset.key=c.key;
        if(!i){cell.scope='row';cell.className='name'}
        const href=c.href?.(r),note=c.note&&c.note(r);
        if(c.cell)c.cell(cell,r);else if(href){
          const link=add(cell,'a',c.text(r));link.href=href;
          link.onclick=e=>{if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey)keepPlace(link)};
        }else add(cell,'span',c.text(r));
        if(note)add(cell,'small',note);
      });
    }
    pages.hidden=shown.length<=size&&!state.find;
    status.textContent=shown.length?`${start+1}–${Math.min(start+size,shown.length)} of ${shown.length}`:'No matches';
    first.disabled=prev.disabled=state.page===1;next.disabled=last.disabled=state.page===count;csv.disabled=!shown.length;
    const hash=standingsHash(state),kept=window.history.state;
    try{window.history.replaceState(location.hash===hash?kept:{...kept,list:undefined},'',location.href.split('#')[0]+hash)}catch{}
    returnToList('standings');
    if(toOwn)requestAnimationFrame(()=>body.querySelector('[aria-current]')?.scrollIntoView({block:'center'}));
  }
  function turn(button,page){
    state.page=page;draw();scroll.scrollTop=0;scroll.scrollIntoView({block:'nearest'});
    if(button.disabled)(page===1?next:prev).focus({preventScroll:true});
  }
  first.onclick=()=>turn(first,1);prev.onclick=()=>turn(prev,state.page-1);next.onclick=()=>turn(next,state.page+1);last.onclick=()=>turn(last,Math.ceil(shown.length/size));
  find.oninput=()=>{state.find=find.value;state.page=1;draw()};
  if(jump)jump.onclick=()=>{state.find=find.value='';state.page='team';draw();body.querySelector('[aria-current] a')?.focus()};
  draw();

  const notes=add(panel,'div');notes.id='standingsNotes';
  const say=text=>add(notes,'p',text);
  if(state.players){
    say(`${rows.length} players. ${state.total?'Totals include everyone.':`Per-game leaders need games in at least ${pro?70:75}% of their team's games.`} A player who changed teams has a separate row for each.`);
    say(`From game logs through ${through}. ${pro?'+/− is the score change with the player on the floor, not individual impact.':'Brief appearances ESPN lists as 0 minutes count, so games played can be higher than on player profiles. College +/− is not shown because the source does not include it.'}`);
  }else{
    const waiting=rows.filter(idle).length;
    say(`${rows.length} teams.${waiting===rows.length?' No games yet this season.':waiting?` ${waiting} ${waiting===1?'has':'have'} not played yet and ${waiting===1?'is':'are'} listed last, without a rank.`:''} Default order is ${match&&!pro?'conference win %, then overall win %':'overall win %'}. Official tiebreakers are not applied.`);
    if(past)say(pro?'Records come from regular-season game logs. Past ratings are in NBA Lab.':'Published records from Sports Reference. SRS = schedule-adjusted rating. SOS = schedule strength. A dash means the source has no value.');
    else{
      say(pro?'Conference record counts games against teams in the same conference.':'Conference records leave out conference tournaments and early-season events, as ESPN\'s do. A team with no conference games yet is placed at .500.');
      if(state.conference)say('Points, margin, ratings and pace cover the games in the conference record. “All” is the same figure over every game. Ratings need box scores from both teams: “rated” counts those games when some are missing, and a dash means none. Teams with fewer than five such games are listed last, without a rank.');
      if(rows.some(t=>t.published))say('“ESPN” marks a conference record that differs from the one ESPN publishes. ESPN may not have updated yet.');
      say(`Finals through ${through}. Ratings through ${pro?release.ratingsThrough||through:through}. Net, offense and defense are points per 100 possessions${pro?'':', not adjusted for schedule strength'}; pace is possessions per ${pro?48:40} minutes, fastest first. “#” ranks ${match?'this conference':'the whole league'} by the selected column. Equal values share a rank.`);
    }
  }
  csv.onclick=()=>{
    const raw=c=>r=>c.value&&!['conf','win','last'].includes(c.key)?c.value(r):c.text(r),column=columns.find(c=>c.key===key),sampled=columns.filter(c=>c.sample);
    downloadCSV(`${title}-${state.players?'leaders':state.conference?'standings-conference-games':'standings'}-${state.season}`,
      ['Season','Rank',state.players?'Player ID':'Team ID',...columns.map(c=>c.title),...(state.players?['Team ID','Values']:[]),...(state.conference?['Games','Rated games','Pace games',...sampled.map(c=>'All games '+c.title)]:[]),'Ranked by','Through'],
      shown.map(r=>[season,place(r),r.id,...columns.map(c=>raw(c)(r)),...(state.players?[r.team,state.total?'Totals':'Per game']:[]),...(state.conference?['Conference only',r.rated,r.paced,...sampled.map(c=>c.value(r.all))]:[]),column.title,through]));
  };
  return title+(state.players?' player leaders':' standings');
}
