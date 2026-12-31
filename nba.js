const nbaEast=new Set('ATL BOS BKN CHA CHH CHI CLE DET IND MIA MIL NJN NYK ORL PHI TOR WAS'.split(' '));
const nbaWest=new Set('DAL DEN GSW HOU LAC LAL MEM MIN NOK NOP OKC PHX POR SAC SAS SEA UTA VAN'.split(' '));
function nbaConference(team,season){
  if(season<1997)return '';
  // The New Orleans Hornets moved west for 2004–05. Seasons use ending years.
  if(team==='NOH')return season<2005?'Eastern Conference':'Western Conference';
  return nbaEast.has(team)?'Eastern Conference':nbaWest.has(team)?'Western Conference':'';
}
function createNBALab(){
  if(!data.nba)return {decorate(){}};
  $('nba').hidden=false;
  let gapIndex=new Map();
  function gapNote(r){
    const g=gapIndex.get(`${r.season}:${r.nba_id}`);
    return g?`Reported: ${fmt(g.games)} GP, ${fmt(g.points)} PTS. Logged: ${fmt(g.gp)} GP, ${fmt(g.pts)} PTS.`:'';
  }
  const $n=id=>$('nba'+id), val=id=>$n(id).value, year=()=>+val('Year'), mode=()=>val('Mode');
  const bags=window.nbaSeasons={}, loading=new Map(), unpack=([keys,list])=>list.map(row=>Object.fromEntries(keys.map((k,i)=>[k,row[i]])));
  function load(y){
    if(bags[y])return Promise.resolve(bags[y]);
    if(!loading.has(y)&&hasCompressed(`nba-${y}`))loading.set(y,loadCompressed(`nba-${y}`,`window.nbaSeasons[${y}]=`,
      d=>['games','logs','groups','zones'].every(k=>Array.isArray(d?.[k]))&&d.games.length)
      .then(d=>bags[y]=d).finally(()=>loading.delete(y)));
    if(!loading.has(y))loading.set(y,new Promise((ok,fail)=>{
      const s=add(document.head,'script');s.onload=()=>{loading.delete(y);bags[y]?ok(bags[y]):fail()};
      s.onerror=()=>{loading.delete(y);s.remove();fail()};s.src=sidecarURL(`nba-${y}.js`);
    }));return loading.get(y);
  }
  const {derive,divide,label,common,menus}=nbaMetrics;
  const players=unpack(data.nba.players),teams=unpack(data.nba.teams);
  const byId=new Map(),byLocal=new Map(),byTeam=new Map();
  function indexRows(records){
  for(const r of records){
    if('player_id' in r){
      const key=`${r.season}:${r.player_id}`;
      byLocal.set(key,byLocal.has(key)||!r.nba_id?null:r);
      const nbaKey=`${r.season}:${r.nba_id}`;
      if(r.nba_id)byId.set(nbaKey,byId.has(nbaKey)?null:r);
    }
    else byTeam.set(`${r.season}:${r.team}`,r);
    derive(r,active);
  }
  }
  indexRows([...players,...teams]);
  function addHistory(history,gaps){
    gapIndex=new Map(gaps.map(g=>[`${g.season}:${g.nba_id}`,g]));
    const priorPlayers=unpack([data.nba.players[0],history.players]);
    const priorTeams=unpack([data.nba.teams[0],history.teams]);
    indexRows([...priorPlayers,...priorTeams]);
    players.push(...priorPlayers);teams.push(...priorTeams);
    const years=[...new Set(players.map(p=>p.season))].sort((a,b)=>b-a);
    choices('Year',years.map(y=>[y,seasonLabel(y)]));
  }

  function choices(id,items,selected){
    const el=$n(id);el.replaceChildren();for(const [v,text] of items)add(el,'option',text).value=v;
    if(selected!=null&&[...el.options].some(o=>o.value===String(selected)))el.value=selected;
  }
  const years=[...new Set(players.map(p=>p.season))].sort((a,b)=>b-a);
  choices('Year',years.map(y=>[y,`${y-1}–${String(y).slice(2)}`]));
  let list=[],listed=[],pool=[],columns=[],sortKey='',desc=true,offset=0,revision=0,pinned=[],percentiles=new Map();
  const pageSize=25;
  function image(el,r,face){
    const src=face?r.photo:r.logo;
    if(!src&&!face)return;
    const a=document.createElement(src?'img':'span');a.className=face?'portrait':'club';
    if(src){a.alt='';a.src=src;a.title=`${r.season-1}–${String(r.season).slice(-2)} · ${face?r.name:r.team}`}
    else{a.textContent=r.name.split(' ').slice(0,2).map(s=>s[0]).join('');a.title='No verified photo for this season';a.setAttribute('aria-hidden','true')}
    el.prepend(a);
  }
  function decorate(el,id,season,face,name,team){
    const key=`${season}:${id}`, player=byLocal.get(key);
    if(player){image(el,player,face);return}
    const art=data.players?.[2], pair=art?.marks[key];
    if(pair)image(el,{name,team,season,photo:art.paths[pair[0]],logo:art.paths[pair[1]]},face);
  }
  let started,pinMode=mode();
  const usualGames=()=>startingMinimum(20,players.filter(p=>p.season===year()).map(p=>p.games));
  function resetView(minGames=usualGames()){
    started=String(minGames);
    const type=mode(),isGroup=type==='lineups';
    if(type!==pinMode){pinned=[];pinMode=type;compare()}
    $n('Min').value=type==='players'?minGames:0;$n('Minutes').value=isGroup?50:0;$n('Search').value='';
    $('minLab').hidden=type==='teams';for(const id of ['sizeLab','withLab','withoutLab'])$(id).hidden=!isGroup;
    choices('Set',Object.keys(menus[type]).map(k=>[k,k]));
    const axes=[...new Set(Object.values(menus[type]).join(' ').split(' '))].map(k=>[k,label[k]]);
    choices('X',axes,type==='players'?'usage_pct':'off_rating');choices('Y',axes,type==='players'?'ts_pct':'def_rating');
    switchSeason();
  }
  function switchSeason(){
    const historical=year()<1997;
    if(historical&&mode()!=='lineups'){$n('X').value='games';$n('Y').value='ppg'}
    else if(mode()!=='lineups'&&val('X')==='games'&&val('Y')==='ppg'){$n('X').value=mode()==='players'?'usage_pct':'off_rating';$n('Y').value=mode()==='players'?'ts_pct':'def_rating'}
    choices('Team',[['','All teams'],...(historical?[]:[['Eastern Conference','Eastern Conference'],['Western Conference','Western Conference']]),...teams.filter(t=>t.season===year()).map(t=>t.team).sort().map(t=>[t,t])]);
    $n('Search').value='';$n('With').value='';$n('Without').value='';pageLinks.nbaFilters();resetSort();
  }
  function resetSort(){sortKey=menus[mode()][val('Set')].split(' ')[0];desc=true;render()}
  function groups(d,y,sizeFilter=+val('Size'),club){
    return d.groups.filter(g=>g[2]===sizeFilter&&(!club||g[0]===club)).map(([team,members,size,games,minutes,poss,off_rating,def_rating,net_rating,pace,efg_pct,ts_pct])=>{
      const ids=members.split('-').filter(Boolean),name=ids.map(id=>byId.get(`${y}:${id}`)?.name||`NBA #${id}`).join(' · ');
      return {team,name,season:y,logo:byTeam.get(`${y}:${team}`)?.logo,ids,size,games,minutes,poss,off_rating,def_rating,net_rating,pace,efg_pct,ts_pct};
    });
  }
  function rank(k){
    if(!percentiles.has(k)){
      const flip=k==='def_rating'||k.startsWith('turnovers');
      const vs=pool.map(r=>r[k]).filter(Number.isFinite).sort((a,b)=>flip?b-a:a-b),map=new Map();
      for(let i=0,j;i<vs.length;i=j){j=i+1;while(j<vs.length&&vs[j]===vs[i])j++;
        map.set(vs[i],vs.length===1?50:Math.round(50*(i+j-1)/(vs.length-1)))}
      percentiles.set(k,map);
    }return percentiles.get(k);
  }
  const get=(r,k)=>val('Show')==='pct'?rank(k).get(r[k])??null:r[k];
  const teamText=r=>r.team+(r.team_count>1?' +':'');
  function sortRows(){
    [sortKey,desc]=pageLinks.nbaSort(sortKey,desc,columns);
    const k=sortKey;
    // Two players can share a name, so start from the listed order, not the last sort.
    list=[...listed].sort((a,b)=>{const x=k==='name'||k==='team'?a[k]:get(a,k),y=k==='name'||k==='team'?b[k]:get(b,k);
      if(x==null||y==null)return Number(x==null)-Number(y==null);
      return (desc?-1:1)*(typeof x==='string'?x.localeCompare(y):x-y)||a.name.localeCompare(b.name)});
    offset=0;table();leaders();
  }
  // Only the last lineup slice needs to remain expanded in memory.
  let lineupSlice, memberFilter;
  function heading(){
    document.querySelector('h1').textContent={players:'NBA players',teams:'NBA teams',lineups:'NBA lineups'}[mode()];
    $('kicker').textContent=`NBA Lab  /  ${$n('Year').selectedOptions[0].text}  /  Regular season${year()===active?' · In progress':''}`;
  }
  let drawable=true; // False while a season loads or after it failed: `list` still holds the table before.
  async function render(){
    const rev=++revision,type=mode(),y=year(),team=val('Team'),q=fold(val('Search').trim());
    heading();delete $n('Table').dataset.error;
    const matchesTeam=r=>!team||team===r.team||team===nbaConference(r.team,y);
    let src=type==='players'?players:teams;
    if(type==='lineups'){
      $('export').disabled=$('copyLink').hidden=true;$n('Table').replaceChildren();$n('Page').textContent='Loading…';
      const size=val('Size');
      if(lineupSlice?.year!==y || lineupSlice.size!==size){
        drawable=false;list=listed=pool=[];$n('Pages').hidden=true;$n('Chart').replaceChildren();$n('Ranks').replaceChildren();$n('Ranks').removeAttribute('aria-labelledby');for(const id of ['PlotTitle','Hover','Count'])$n(id).textContent='';
        try{
          const seasonData=await load(y);
          if(rev!==revision)return;
          lineupSlice={year:y,size,rows:groups(seasonData,y)};
        }catch{
          if(rev===revision){
            $n('Page').textContent='';
            $n('Table').dataset.error='1';$n('Table').textContent='Could not load this season. Keep the season files beside the dashboard. ';
            add($n('Table'),'button','Retry').onclick=()=>{render();saveSoon()};
          }
          return;
        }
      }
      src=lineupSlice.rows;
      if(memberFilter?.rows!==src || memberFilter.team!==team){
        const ids=new Set(src.filter(matchesTeam).flatMap(r=>r.ids));
        const opts=[...ids].map(id=>[id,byId.get(`${y}:${id}`)?.name||id]).sort((a,b)=>a[1].localeCompare(b[1]));
        for(const key of ['With','Without'])choices(key,[['','Any player'],...opts],val(key));
        memberFilter={rows:src,team};
      }
      if(tabs[tab]===$('nba'))pageLinks.nbaMembers();
    }
    drawable=true;
    const minGames=Math.max(0,+val('Min')),minMinutes=Math.max(0,+val('Minutes'));
    // Clubs yet to play have no figures to rank.
    pool=src.filter(r=>r.season===y&&(type!=='teams'||r.games>0)&&r.games>=minGames&&(r.minutes??0)>=minMinutes);
    percentiles=new Map();
    list=listed=pool.filter(r=>matchesTeam(r)&&fold(`${r.name} ${r.team} ${r.country||''}`).includes(q)&&
      (!r.ids||((!val('With')||r.ids.includes(val('With')))&&(!val('Without')||!r.ids.includes(val('Without'))))));
    columns=menus[type][val('Set')].split(' ');
    $n('Caption').textContent=val('Set')+(val('Show')==='pct'?' · Percentile ranks':'');
    if(team){
      conferenceLogo($n('Caption'),y,nbaConference(team,y)||team);
      if(y===data.home?.year){
        const hash=clubHash(team,y)||`#standings=nba:${standingsSlug(team)}`;
        $n('Caption').append(' · ');evidenceLink($n('Caption'),team,hash);
      }
    }
    $n('Count').textContent=`${fmt(list.length)} shown · ${fmt(pool.length)} qualifying`;
    $n('Note').textContent=type==='lineups'?'Membership filters apply to reported groups, not all stints. Available from 2007–08.':
      type==='teams'?'Select a team for its shot mix, game results and record with or without a player.':
      `Select a player for shot mix, game logs and comparison. + includes other teams. Photos: ${players.filter(p=>p.season===y&&p.photo).length} of ${players.filter(p=>p.season===y).length} this season. Initials indicate unavailable images.`;
    if(y<1997)$n('Note').textContent='Historical NBA · regular-season totals and scores. Partial player logs; some box scores differ from the results archive. Missing stats shown as —. Multi-team rows show combined totals and the last listed club. Lineups and shot zones unavailable. Sources: Sumitro Datta, FiveThirtyEight and Eoin A. Moore.';
    if(y===active){
      $n('Note').textContent=cutoffs()+' '+$n('Note').textContent;
      if(type==='players'&&val('Set')==='Per 100 possessions')$n('Note').textContent='This season’s per-100 rates are on each player’s Advanced stats card. '+$n('Note').textContent;
    }
    $('export').disabled=!list.length;
    sortRows();plot();compare();
  }
  function headers(){return [mode()==='teams'?'Team':mode()==='players'?'Player':'Lineup','Club',...columns.map(k=>label[k])]}
  function csv(){return [['Season',...headers().map((s,i)=>i>=2&&val('Show')==='pct'?s+' percentile':s)],list.map(r=>[r.season,r.name,teamText(r),...columns.map(k=>get(r,k))])]}
  function clubHash(team,season){
    return season===data.home?.year&&byTeam.has(`${season}:${team}`)&&`#team=nba:${team}`;
  }
  function clubLabel(parent,r,prefix='',suffix=''){
    parent.append(prefix);
    evidenceLink(parent,r.team,clubHash(r.team,r.season));
    parent.append(suffix);
  }
  function table(){
    const root=$n('Table');root.replaceChildren();root.scrollTop=0;$n('Pages').hidden=list.length<=pageSize;
    const minimums=[[val('Min'),'game'],[val('Minutes'),'minute']].filter(([n])=>+n>0).map(([n,unit])=>`${fmt(+n)} ${unit}${+n===1?'':'s'}`);
    if(!list.length&&byTeam.get(`${year()}:${val('Team')}`)?.games===0){add(root,'p','No games yet this season.').className='loading';return}
    if(!pool.length&&minimums.length&&!(mode()==='lineups'&&year()<2008)){
      belowMinimum(root,`No ${mode().slice(0,-1)} has ${minimums.join(' and ')} this season.`,'Remove the minimum',()=>{$n('Min').value=$n('Minutes').value=0;render()});return;
    }
    if(!list.length){add(root,'p',mode()==='lineups'&&year()<2008?'No lineup data before 2007–08.':'No results. Try fewer filters.').className='loading';return}
    const t=add(root,'table'),h=add(add(t,'thead'),'tr');t.setAttribute('aria-labelledby','nbaCaption');
    headers().forEach((text,i)=>{const k=['name','team',...columns][i],th=add(h,'th');
      th.scope='col';th.setAttribute('aria-sort',sortKey===k?(desc?'descending':'ascending'):'none');
      add(th,'button',text+(sortKey===k?(desc?' ↓':' ↑'):'')).onclick=()=>{desc=k===sortKey?!desc:i>1;sortKey=k;sortRows();root.querySelectorAll('thead button')[i]?.focus({preventScroll:true})}});
    const body=add(t,'tbody');
    const shown=list.slice(offset,offset+pageSize),even=columns.map(k=>evenPlaces(shown.map(r=>get(r,k))));
    for(const r of shown){
      const row=add(body,'tr'),name=add(add(row,'td'),'button',r.name);name.onclick=()=>card(r);
      if(r.nba_id)image(name,r,true);
      const note=gapNote(r);
      if(note){const badge=add(name.parentElement,'small','Log gap');badge.title=note;badge.style.display='block';name.setAttribute('aria-label',r.name+'. '+note)}
      if(mode()==='teams')conferenceLogo(name,r.season,nbaConference(r.team,r.season));
      const club=add(row,'td');clubLabel(club,r,'',r.team_count>1?' +':'');image(club,r,false);
      for(const [i,k] of columns.entries()){const v=get(r,k),cell=add(row,'td',even[i](v));if(v!=null){const p=rank(k).get(r[k]);cell.title=`${label[k]}: ${fmt(r[k])} · Percentile ${p}`;
        if(p>=90||p<=10)cell.style.background=p>=90?'var(--high)':'var(--low)'}}
    }
    $n('Page').textContent=`${1+offset/pageSize} / ${Math.ceil(list.length/pageSize)}`;$n('Prev').disabled=!offset;$n('Next').disabled=offset+pageSize>=list.length;
  }
  function leaders(){
    const root=$n('Ranks');root.replaceChildren();const k=label[sortKey]?sortKey:columns[0];
    const title=add(root,'div',`${label[k]}  /  ${desc||k!==sortKey?'Highest':'Lowest'}${val('Show')==='pct'?' percentile':''}`);title.className='eyebrow';title.id='nbaRanksTitle';root.setAttribute('aria-labelledby','nbaRanksTitle');
    const ranked=list.filter(r=>get(r,k)!=null);if(k!==sortKey)ranked.sort((a,b)=>get(b,k)-get(a,k));
    const top=ranked.slice(0,ranksLimit()),even=evenPlaces(top.map(r=>get(r,k)));
    for(const r of top){const btn=add(root,'button',r.name);image(btn,r,!!r.nba_id);add(btn,'b',even(get(r,k)));btn.onclick=()=>card(r)}
    if(!ranked.length)add(root,'p','No qualifying values.');
    add(root,'small','Select a name for detail. Sort a metric to change the ranking.');
  }
  function ranksLimit(){return mode()==='lineups'?3:5}
  function plot(resize=false){
    if(!drawable)return;
    const root=$n('Chart'),x=val('X'),y=val('Y'),points=list.filter(r=>Number.isFinite(get(r,x))&&Number.isFinite(get(r,y)));
    const old=resize===true&&root.querySelector('svg');
    if(!old){
      root.replaceChildren();$n('PlotTitle').textContent=`${label[y]} vs ${label[x]}`;$n('Hover').textContent=`${points.length} ${points.length===1?'point':'points'} · hover or select`;
    }
    if(!points.length){if(!old)add(root,'p','No paired values. Try different axes or a later season.').className='loading';return}
    const w=Math.max(300,root.clientWidth),h=w<450?240:273;
    function svg(parent,tag,attrs,text){const el=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);if(text!=null)el.textContent=text;parent?.append(el);return el}
    const s=svg(old?null:root,'svg',{viewBox:`0 0 ${w} ${h}`,role:'img','aria-label':$n('PlotTitle').textContent});
    const txt=(x,y,msg,anchor='middle')=>svg(s,'text',{x,y,'text-anchor':anchor,'font-size':11,fill:'#456170'},msg);
    function scale(k,horizontal){
      const vals=points.map(r=>get(r,k)),a=Math.min(...vals),b=Math.max(...vals),pad=Math.max(.5,(b-a)*.06),lo=a-pad,hi=b+pad;
      const pos=v=>horizontal?58+(w-88)*(v-lo)/(hi-lo):h-46-(h-65)*(v-lo)/(hi-lo);
      for(let j=0;j<=4;j++){const v=lo+(hi-lo)*j/4,p=pos(v),msg=fmt(Math.round(v*10)/10);
        svg(s,'line',{x1:horizontal?p:58,x2:horizontal?p:w-30,y1:horizontal?19:p,y2:horizontal?h-46:p,stroke:'#e1e9eb'});
        if(horizontal)txt(p,h-28,msg);else txt(50,p+4,msg,'end')}
      const mean=pos(vals.reduce((a,b)=>a+b,0)/vals.length);
      svg(s,'line',{x1:horizontal?mean:58,x2:horizontal?mean:w-30,y1:horizontal?19:mean,y2:horizontal?h-46:mean,stroke:'var(--line)','stroke-dasharray':'4 4'});
      return pos;
    }
    const sx=scale(x,true),sy=scale(y,false);txt(w/2,h-5,label[x]);txt(12,11,label[y],'start');
    const values=r=>` · ${label[x]} ${fmt(get(r,x))} · ${label[y]} ${fmt(get(r,y))}`;
    for(const r of points){const cx=sx(get(r,x)),cy=sy(get(r,y)),msg=r.name+values(r);
      const mark=svg(s,'circle',{cx,cy,r:points.length<60?5:3.8,fill:'#007d6c','fill-opacity':.75,stroke:'white','stroke-width':.6});
      svg(mark,'title',{},msg);mark.onmouseenter=()=>$n('Hover').textContent=msg;mark.onclick=()=>card(r);
      if(points.length<=8)txt(cx,cy-9,r.nba_id?r.name.split(' ').at(-1):r.team).setAttribute('pointer-events','none');
    }
    if(old){old.replaceWith(s);return}
    const text=add(root,'details');add(text,'summary','Chart points as text');
    text.ontoggle=()=>{
      if(!text.open)return;
      text.ontoggle=null;
      const items=add(text,'ul');
      for(const r of points){
        const item=add(items,'li'),btn=add(item,'button',r.name),msg=r.name+values(r);
        btn.onfocus=()=>$n('Hover').textContent=msg;
        btn.onclick=()=>card(r);
        item.append(values(r));
      }
    };
  }
  function grid(root,headers,rows,title){
    const wrap=add(root,'div');wrap.className='scroller';const t=add(wrap,'table'),tr=add(add(t,'thead'),'tr'),body=add(t,'tbody');
    if(title)t.setAttribute('aria-label',title);
    const words=headers.map((_,i)=>isWords(rows.map(r=>r[i])));headers.forEach((h,i)=>{const th=add(tr,'th',h);th.scope='col';th.classList.toggle('text',words[i])});
    // Rows that start with a metric mix units within a column.
    const even=headers.map((h,i)=>headers[0]==='Metric'?fmt:evenPlaces(rows.map(r=>r[i])));
    rows.forEach(row=>{const tr=add(body,'tr');row.forEach((v,i)=>add(tr,'td',even[i](v)).classList.toggle('text',words[i])) });return body;
  }
  function compare(){
    const root=$n('Pins');root.replaceChildren();root.hidden=!pinned.length;if(!pinned.length)return;
    const title=add(root,'div');title.className='row';add(title,'h2','Compare seasons · values');
    add(title,'button','Clear').onclick=()=>{pinned=[];compare();focusInView($n('Mode'))};
    const keys=Object.keys(label).filter(k=>pinned.some(r=>r[k]!=null));
    pinned.forEach((r,i)=>{const btn=add(root,'button',`${r.name} · ${seasonLabel(r.season)}  ×`);image(btn,r,!!r.nba_id);btn.onclick=()=>{pinned=pinned.filter(p=>p!==r);compare();focusInView(root.querySelectorAll(':scope > button')[Math.min(i,pinned.length-1)]||$n('Mode'))}});
    const body=grid(root,['Metric',...pinned.map(r=>`${r.name} · ${seasonLabel(r.season)}`)],keys.map(k=>[label[k],...pinned.map(r=>r[k])]),'Compare seasons · values');
    pinned.forEach((r,i)=>{
      if(r.season!==data.home?.year)return;
      const cell=body.parentElement.tHead.rows[0].cells[i+1];cell.replaceChildren();
      if(r.nba_id&&r.player_id)careerButton(cell,r);
      else evidenceLink(cell,r.name,!r.nba_id&&clubHash(r.team,r.season));
      cell.append(` · ${seasonLabel(r.season)}`);
    });
  }
  function cutoffs(){
    return `Finals through ${release.nbaThrough}. Ratings and possessions through ${release.ratingsThrough}. Lineups and shot zones through ${release.contextThrough}; some tracking can end a day earlier.${release.roundedDay?` ${release.roundedDay} minutes rounded.`:''}`;
  }
  function seasonDetail(r,open){
    const el=$('seasonDetail');el.replaceChildren();
    const head=add(el,'div');head.className='row';
    add(head,'h2',`${r.name} · ${seasonLabel(r.season)}`).id='seasonTitle';
    add(head,'button','Close ×').onclick=()=>el.close();
    clubLabel(add(el,'p'),r,'NBA regular season · ',` · ${r.games} games${r.team_count>1?' · All '+r.team_count+' teams combined':''}`);
    if(r.season===active)add(el,'p','In progress. '+cutoffs());
    if(gapNote(r))add(el,'p','Log gap · '+gapNote(r));
    function metrics(root,keys){
      const stats=add(root,'div');stats.className='labStats';
      for(const k of keys.split(' ')){
        const item=add(stats,'div');add(item,'small',label[k]);add(item,'b',fmt(r[k]));
      }
    }
    metrics(el,'minutes mpg '+common.Efficiency);
    add(el,'p','— means the source lacks this stat or a usable denominator. Tracking averages use tracked games only.');
    for(const group of ['Per 36 minutes','Per 100 possessions','Tracking']){
      const section=add(el,'details');add(section,'summary',group);
      if(group==='Per 100 possessions'&&r.season===active){
        const note=add(section,'p','Loading possession coverage…');
        section.ontoggle=async()=>{
          if(!section.open)return;
          section.ontoggle=null;
          try{
            const d=await load(r.season);
            if(!d.per100?.includes(r.nba_id)){
              note.textContent='Per 100 unavailable: totals and possessions cover different dates.';
            }else{
              note.remove();
              r={...r};
              derive(r);
            }
            metrics(section,menus.players[group]);
          }catch{
            note.textContent='Season file unavailable. Close and reopen the card to retry.';
          }
        };
      }else metrics(section,menus.players[group]);
    }
    const actions=add(el,'div');actions.className='row';
    for(const [name,key] of [['Game log','games'],['Shot mix','shots'],['Teammate splits','mates']]){
      add(actions,'button',name).onclick=()=>{el.close();open(key)};
    }
    add(el,'button','Open in NBA Lab').onclick=()=>{el.close();open()};
    showDialog(el);el.scrollTop=0;
  }
  function careerButton(parent,p){
    const button=add(parent,'button',p.name);button.onclick=()=>labProfile(p.player_id,button);
  }
  function members(parent,ids,y){
    ids.forEach((id,i)=>{
      if(i)parent.append(' · ');
      const p=byId.get(`${y}:${id}`);
      if(!p?.player_id){parent.append(p?.name||`NBA #${id}`);return}
      careerButton(parent,p);
    });
  }
  function lineupHeatmap(el,r){
    const panel=add(el,'details');panel.id='unitHeat';
    add(panel,'summary','Five-player lineup heatmap');
    panel.ontoggle=async()=>{
      if(!panel.open||panel.childElementCount>1)return;
      const note=add(panel,'p','Loading lineups…');
      let d;
      try{d=await load(r.season)}catch{note.textContent='Season file unavailable.';return}
      const units=groups(d,r.season,5,r.team).filter(g=>g.poss>=50).sort((a,b)=>b.poss-a.poss);
      note.textContent=`${units.length} reported units with ≥50 possessions${r.season===active?' through '+release.contextThrough:''}. Green = better, orange = worse relative to the column median. Lower defense is better. Not individual impact.`;
      if(!units.length)return;
      const keys=['off_rating','def_rating','net_rating'];
      const body=grid(panel,['Unit','Poss',...keys.map(k=>label[k])],units.map(g=>[g.name,g.poss,...keys.map(k=>g[k])]),'Five-player lineup heatmap');
      if(r.season===data.home?.year)units.forEach((g,i)=>{
        const cell=body.rows[i].cells[0];cell.replaceChildren();members(cell,g.ids,r.season);
      });
      keys.forEach((k,i)=>{
        const values=units.map(g=>g[k]).filter(Number.isFinite).sort((a,b)=>a-b);
        const n=values.length,mid=(values[Math.floor((n-1)/2)]+values[Math.floor(n/2)])/2;
        const range=Math.max(mid-values[0],values[n-1]-mid);
        if(!range)return;
        units.forEach((g,j)=>{
          if(!Number.isFinite(g[k]))return;
          const score=(g[k]-mid)/range*(k==='def_rating'?-1:1);
          body.rows[j].cells[i+2].style.background=`rgba(${score>=0?'0,150,110':'230,110,40'},${Math.abs(score)*.4})`;
        });
      });
    };
  }
  function card(r,back,backLabel,destination){
    const el=$n('Card');el.replaceChildren();const head=add(el,'div');head.className='row';
    const h=add(head,'h2');h.id='nbaCardTitle';
    evidenceLink(h,r.name,!r.nba_id&&!r.ids&&clubHash(r.team,r.season));
    image(h,r,!!r.nba_id);
    if(back)add(head,'button',backLabel).onclick=()=>{el.close();back()};
    add(head,'button','Close ×').onclick=()=>el.close();
    const meta=add(el,'p');
    clubLabel(meta,r,`${seasonLabel(r.season)} · `,` · ${r.games} games${r.team_count>1?' · All '+r.team_count+' teams combined':''}${r.country?' · '+r.country:''}`);
    if(r.nba_id)image(meta,r,false);
    if(gapNote(r))add(el,'p','Log gap · '+gapNote(r));
    const stats=add(el,'div');stats.className='labStats';
    const fields=[...new Set([...columns,...(r.nba_id?['ppg','rpg','apg','usage_pct','ts_pct','net_rating','height_in','wingspan_in']:[])])];
    for(const k of fields){const item=add(stats,'div'),p=rank(k).get(r[k]);add(item,'small',label[k]);add(item,'b',fmt(r[k]));
      if(p!=null){add(item,'small',`P${p}`);add(item,'i').style.width=p+'%'}}
    add(el,'small',`P = percentile among ${fmt(pool.length)} qualifiers with available values ranked. Dashed plot lines show means.`);
    if(r.nba_id){
      const peers=add(el,'details');peers.id='peerStats';
      add(peers,'summary','Compare with qualifying players');
      add(peers,'p',`${seasonLabel(r.season)} · ≥${val('Min')||0} GP, ≥${val('Minutes')||0} minutes. League mean includes this player. One vote per player with a value, before team or search filters.`);
      grid(peers,['Metric','Player','Mean','N'],fields.map(k=>{
        const values=pool.map(p=>p[k]).filter(Number.isFinite);
        return [label[k],r[k],divide(values.reduce((a,b)=>a+b,0),values.length),values.length];
      }),'Compare with qualifying players');
    }
    if(!r.nba_id&&!r.ids&&r.season>=2008)lineupHeatmap(el,r);
    const buttons=add(el,'div');buttons.className='row';buttons.style.marginTop='14px';
    if(!r.ids){
      add(buttons,'button','Compare season +').onclick=()=>{if(!pinned.includes(r)){if(pinned.length===3)pinned.shift();pinned.push(r)}el.close();compare();$n('Pins').scrollIntoView({block:'center'});focusInView($n('Pins').querySelectorAll(':scope > button')[pinned.indexOf(r)])};
      if(r.nba_id)add(buttons,'button','Career chart').onclick=()=>{el.close();if(!ids.includes(r.player_id)){if(ids.length>=3)ids.shift();ids.push(r.player_id)}$('level').value='NBA';$('games').value=0;tabs[0].click()};
      if(r.nba_id&&r.player_id){
        const career=add(buttons,'button','Career profile');
        career.onclick=()=>labProfile(r.player_id,career);
      }
      const go=add(buttons,'button','Games & splits');go.dataset.games='';
      const detail=add(el,'div');detail.id='nbaGames';const zones=add(el,'div');
      zones.id='shotMix';zones.tabIndex=-1;
      const visible=()=>el.open&&detail.isConnected;
      let zonesDone=false,gamesFailed=false;
      const drawZones=(d,focus)=>{if(zonesDone)return;zonesDone=true;zones.replaceChildren();shotMix(zones,d,r);if(focus)zones.focus()};
      const loadGames=async()=>{
        gamesFailed=false;detail.textContent='Loading…';
        try{
          const d=await load(r.season);
          if(!visible())return;
          gameLog(detail,d,r);drawZones(d);
          const controls=detail.querySelectorAll('select');
          controls[destination==='mates'?2:0]?.focus();
          detail.scrollIntoView({block:'start'});
        }catch{
          if(!visible())return;
          gamesFailed=true;detail.textContent='Game logs unavailable. Check the season file. ';
          add(detail,'button','Retry').onclick=loadGames;
        }
      };
      const loadZones=async()=>{
        try{
          const d=await load(r.season);
          if(!visible())return;
          drawZones(d,destination==='shots'||zones.contains(document.activeElement));
          if(gamesFailed){gamesFailed=false;gameLog(detail,d,r)}
        }catch{
          if(!visible())return;
          zones.textContent='Zone data unavailable. ';
          add(zones,'button','Retry').onclick=loadZones;
        }
      };
      go.onclick=loadGames;
      if(destination==='games'||destination==='mates')loadGames();
      loadZones();
    }else{
      add(el,'p','Group statistics cover shared minutes. They are not estimates of individual impact.');
      for(const id of r.ids){const p=byId.get(`${r.season}:${id}`);if(p){const a=add(buttons,'button',p.name);image(a,p,true);a.onclick=()=>{el.close();$n('Mode').value='players';resetView();$n('Min').value=0;$n('Search').value=p.name;render()}}}
    }
    showDialog(el);el.scrollTop=0;
  }
  function shotMix(root,d,r){
    add(root,'h3','Shot mix');const counts=new Map();let total=0;
    for(const [id,t,z,m,a] of d.zones){if(r.nba_id?id!==r.nba_id:t!==r.team)continue;
      const c=counts.get(z)||[0,0];counts.set(z,[c[0]+m,c[1]+a]);total+=a}
    if(!total){add(root,'p','No linked attempts.');return}
    const rows=[];
    for(const z of ['0–3 ft','4–9 ft','10–15 ft','16+ ft 2','Corner 3','Other 3']){const [m,a]=counts.get(z)||[0,0];rows.push([z,m,a,divide(100*m,a),100*a/total,''])}
    const body=grid(root,['Range','Made','FGA','FG%','Share %','Mix'],rows,'Shot mix');
    rows.forEach((row,i)=>add(body.rows[i].lastChild,'i').style.cssText=`display:block;background:#008675;height:8px;width:${row[4]*1.4}px;border-radius:4px`);
    add(root,'small',`${fmt(total)} linked attempts vs ${fmt(r.fga)} season FGA. Shot-event coverage and locations vary by season. Corner threes estimated from coordinates.`);
  }
  const {index:gameIndex,sideKey}=nbaGamesIndex;
  function rolling(target,subset,expanded){
    const panel=add(target,'details');panel.id='rolling';
    add(panel,'summary','Rolling scoring · 5 and 10 games');
    function show(){
      if(!panel.open||panel.childElementCount>1)return;
      const games=[...subset].reverse(),dates=games.map(([g])=>g[2]);
      const series=[5,10].map(n=>({name:`${n}-game PPG`,points:games.map((_,i)=>{
        const window=games.slice(Math.max(0,i+1-n),i+1).map(([,a])=>a[4]);
        const avg=window.length===n&&window.every(Number.isFinite)?window.reduce((a,b)=>a+b,0)/n:null;
        return [i,avg,dates[i]];
      })}));
      add(panel,'p',`${games.length} logged appearances, oldest first. Trailing means require a full window with points. Venue and window filters apply; teammate splits do not.`);
      const chart=add(panel,'div');
      ledgerViews.trend(series,dates.map((_,i)=>String(i+1)),false,chart,'Rolling points per game by appearance');
      for(const [i,s] of series.entries())add(panel,'b',s.name+'  ').style.color=colors[i];
      grid(panel,['Date','5 GP','10 GP'],dates.map((date,i)=>[date,...series.map(s=>s.points[i][1])]),'Rolling scoring · 5 and 10 games');
    }
    panel.ontoggle=show;
    if(expanded){panel.open=true;show()}
  }
  function gameLog(root,d,r){
    root.replaceChildren();
    const index=gameIndex(d);
    const lines=r.nba_id
      ?(index.byPlayer.get(r.nba_id)||[]).map(a=>[index.games.get(sideKey(a)),a])
      :(index.byTeam.get(r.team)||[]).map(g=>[g,null]);
    lines.sort(([a],[b])=>b[2].localeCompare(a[2]));
    const mates=new Set();
    for(const [game] of lines){
      for(const [,,id] of index.sides.get(sideKey(game))||[])if(id!==r.nba_id)mates.add(id);
    }
    const controls=add(root,'div');controls.className='row';
    function field(title,items){const l=add(controls,'label',title),s=add(l,'select');for(const [v,k] of items)add(s,'option',k).value=v;s.onchange=draw;return s}
    const last=field('Window',[[0,'Full season'],[5,'Last 5'],[10,'Last 10'],[20,'Last 20']]);
    const venue=field('Venue',[['','All'],['1','Home'],['0','Away']]);
    const who=field('Split by appearance',[['','All teammates'],...[...mates.keys()].map(id=>[id,byId.get(`${r.season}:${id}`)?.name||String(id)]).sort((a,b)=>a[1].localeCompare(b[1]))]);
    const target=add(root,'div');
    function draw(){
      const expanded=target.querySelector('#rolling')?.open;
      target.replaceChildren();const subset=lines.filter(([g])=>!venue.value||g[4]===+venue.value).slice(0,+last.value||lines.length);
      const splits=new Map();
      if(who.value)for(const [game] of subset){
        splits.set(game,nbaGamesIndex.participation(game,index.sides.get(sideKey(game))||[],+who.value));
      }
      const participation=game=>splits.get(game);
      const sides=who.value?['With','Without'].map(label=>[label,subset.filter(([g])=>participation(g)===label)]):[['Window',subset]];
      if(who.value){
        const unknown=subset.length-sides[0][1].length-sides[1][1].length;
        add(target,'p',`${unknown} unknown excluded. Without is inferred only when at least five player logs account for the team score. Missing scoreless appearances may still be undetected.`);
      }
      function summary([key,items]){const n=items.length,avg=f=>{const vs=items.map(([g,a])=>f(g,a)).filter(Number.isFinite);return divide(vs.reduce((sum,v)=>sum+v,0),vs.length)};
        return [key,n,items.filter(([g])=>g[5]>g[6]).length,avg((g,a)=>a?a[4]:g[5]),...(r.nba_id?[avg((g,a)=>a[5]),avg((g,a)=>a[6])]:[]),avg(g=>g[5]-g[6])]}
      grid(target,['Games','GP','W','PPG',...(r.nba_id?['RPG','APG']:[]),'Team margin'],sides.map(summary),'Games & splits summary');
      if(r.nba_id)rolling(target,subset,expanded);
      else if(!who.value){
        const {count,raw,adjusted}=nbaGamesIndex.schedule(subset,index,r.team);
        add(target,'p',`Schedule-adjusted margin: ${fmt(adjusted)} points/game · raw ${fmt(raw)} on the same ${count} of ${subset.length} games. Adds each opponent’s season average margin excluding head-to-head games (minimum five other results). One pass, no venue adjustment; descriptive only.`).id='scheduleMargin';
      }
      const pts=lines.reduce((s,[g,a])=>s+(a?a[4]:g[5]),0),different=lines.length!==r.games||pts!==r.points;
      const check=add(target,'p',`${different?'Source discrepancy: ':''}${lines.length} logged games vs ${r.games} reported · ${fmt(pts)} logged points vs ${fmt(r.points)} reported. ${different?'Splits use logs; rankings use season totals. ':''}With/without means appeared for the same team in that game, not shared minutes. Venue is the designated side.`);
      if(different)check.style.color='var(--warn)';
      const body=grid(target,['Date','Team','Opponent','Result',...(r.nba_id?['MIN','PTS','REB','AST','STL','BLK','TO','FG','3P','FT','+/−']:[]),...(who.value?['Split']:[])],subset.map(([g,a])=>[g[2],g[1],(g[4]?'vs ':'@ ')+g[3],`${g[5]>g[6]?'W':'L'} ${g[5]}–${g[6]}`,...(a?[divide(a[3],60),...a.slice(4,10),...[10,12,14].map(i=>a[i]==null||a[i+1]==null?'—':`${a[i]}/${a[i+1]}`),a[16]]:[]),...(who.value?[participation(g)]:[])]),'Game log');
      if(r.season===data.home?.year)subset.forEach(([[id,team,,opp]],i)=>{
        const cells=body.rows[i].cells,home=clubHash(team,r.season),away=clubHash(opp,r.season);
        const game=home&&index.games.has(`${id}:${opp}`)&&`${home}&game=${id}`;
        [game,home,away,game].forEach((hash,j)=>{
          const cell=cells[j],text=cell.textContent;cell.replaceChildren();evidenceLink(cell,text,hash);
        });
      });
    }draw();
  }
  $n('Mode').onchange=()=>resetView();$n('Year').onchange=()=>{
    // Each season starts at its own minimum unless the visitor typed one.
    if(mode()==='players'&&val('Min')===started)$n('Min').value=started=String(usualGames());
    switchSeason();
  };$n('Set').onchange=resetSort;
  for(const id of ['Min','Minutes','Search','Team','Size','With','Without','Show'])$n(id).oninput=render;
  for(const id of ['X','Y'])$n(id).onchange=plot;
  $n('Prev').onclick=()=>{offset-=pageSize;table();if($n('Prev').disabled)$n('Next').focus({preventScroll:true})};$n('Next').onclick=()=>{offset+=pageSize;table();if($n('Next').disabled)$n('Prev').focus({preventScroll:true})};
  $n('Reset').onclick=()=>{$n('Year').selectedIndex=0;$n('Mode').selectedIndex=0;$n('Show').selectedIndex=0;pinned=[];resetView()};
  let initialized=false;
  function enter({record,back,backLabel,destination}={}){
    if(restoring&&returningToEvidence()){
      heading();$('export').disabled=!list.length;pageLinks.clear();requestAnimationFrame(()=>pageLinks.nbaSort(sortKey,desc,columns));return;
    }
    if(record){
      initialized=true;
      $n('Mode').value='players';$n('Year').value=record.season;
      resetView(record.games<20?0:20);
      card(record,back,backLabel,destination);
    }else if(pageLinks.nbaStart()||!initialized){initialized=true;resetView()}else render();
  }
  const lookup=(id,y)=>byLocal.get(`${y}:${id}`);
  const lookupNBA=(id,y)=>byId.get(`${y}:${id}`);
  return {usualGames,addHistory,lookup,lookupNBA,clubHash,members,seasonDetail,decorate,csv,load,players,teams,resize:()=>plot(true),render:enter};
}
