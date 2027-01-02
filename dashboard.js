const $=id=>document.getElementById(id), people=new Map(),colors=['var(--series1)','var(--series2)','var(--series3)'];
const fmt=x=>x==null?'—':typeof x==='number'?x.toLocaleString('en-US',{maximumFractionDigits:2,useGrouping:!(x>=1900&&x<=2100)}):String(x);
// One number of decimals for a whole column, so its decimal points line up. Exports keep the raw values.
function evenPlaces(values){
 const most=Math.max(0,...values.map(v=>typeof v==='number'?(String(+v.toFixed(2)).split('.')[1]||'').length:0));
 return v=>typeof v==='number'&&most?v.toLocaleString('en-US',{minimumFractionDigits:most,maximumFractionDigits:most}):fmt(v);
}
// Names, schools and dates sit left; numbers sit right.
const isWords=values=>values.some(v=>typeof v==='string'&&/\p{L}|^\d{4}[-–]/u.test(v));
const fold=s=>String(s).toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replace(/[đð]/g,'d');
function add(parent,tag,text=''){let el=document.createElement(tag);el.textContent=text;parent.append(el);return el}
function options(id,vs){$(id).replaceChildren();for(const v of new Set(vs))add($(id),'option',v)}
// Keep keyboard focus inside the viewport without jumping the page for pointer clicks.
// A screen reader's press counts as a key. It looks like a mouse, but its mousedown counts no clicks.
let keyboardFocus=false,lastPointer=-Infinity;
document.addEventListener('keydown',e=>{if(!e.metaKey&&!e.ctrlKey&&!e.altKey)keyboardFocus=true},true);
for(const t of ['pointerdown','touchstart'])
 document.addEventListener(t,e=>{keyboardFocus=false;lastPointer=e.timeStamp},{capture:true,passive:true});
document.addEventListener('mousedown',e=>{if(e.isTrusted&&!e.detail)keyboardFocus=true},true);
// Other browsers send only a click. A label repeats a pointer's click at once, and that one is not a key.
document.addEventListener('click',e=>{if(e.isTrusted&&!e.detail&&e.timeStamp-lastPointer>1000)keyboardFocus=true},true);
function focusInView(el){
 if(!el)return;
 el.focus({preventScroll:true});
 if(!keyboardFocus)return;
 const r=el.getBoundingClientRect();
 if(r.width&&r.height&&(r.top<0||r.bottom>innerHeight||r.left<0||r.right>innerWidth))
  el.scrollIntoView({block:'center',inline:'nearest'});
}
// Marks identify conferences, not the artwork worn during a particular season.
function conferenceLogo(el,season,name){
 if(!name||!data.conferenceLogos)return;
 let key=name.replace(/ - (North|South|East|West)$/,'');
 if(key==='ASUN Conference')key='Atlantic Sun Conference';
 if(key==='SEC')key='Southeastern Conference';
 if(key==='American Athletic Conference')key='American Conference';
 if(key==='Coastal Athletic Association'&&season<2024)key='Colonial Athletic Association';
 if(key==='Pac-12 Conference'&&season<2012)return;
 if(!Object.hasOwn(data.conferenceLogos,key))key+=' Conference';
 if(!Object.hasOwn(data.conferenceLogos,key))return;
 const img=document.createElement('img');img.className='conference-logo';img.alt='';
 img.width=28;img.height=24;img.style.cssText='object-fit:contain;vertical-align:middle;margin-right:6px';
 img.title=`${key} · ESPN conference mark, not season-specific`;img.src=data.conferenceLogos[key];el.prepend(img);
}
const nbaLab=createNBALab();
let board=[];
// Ledger indices are part of the export contract, independent of navigation order.
const tabs=['compare','scout','recruiting','transfers','quality','nba','archive','methods'].map($);
let ids=[127998,71877],tab=0,rows=[],head=[],sort=-1,dir=-1,page=0;
const {collegeThrough,nbaThrough}=release;
// Two dates take a line each. Phones then drop “through” so neither line wraps.
function drawStamp(college,nba){
 const stamp=$('stamp');stamp.textContent='';
 for(const [name,day] of college===nba?[['Finals',nba]]:[['College',college],['NBA',nba]])if(day){
  const line=add(stamp,'span',name+' ');add(line,'span','through ');add(line,'time',day);
 }
}
drawStamp(collegeThrough,nbaThrough);
const dates=$('sourceDates');
add(dates,'strong',active?`${seasonLabel(active)} · In progress`:'Completed seasons');
for(const [label,day] of [['College finals',release.collegeThrough],['NBA finals',release.nbaThrough],['Ratings',release.ratingsThrough]]){
  if(day)add(dates,'span',`${label} through ${day}`);
}
add(dates,'small',`Built ${release.built.slice(0,16).replace('T',' ')} UTC · Build time is not a feed refresh.`);
if(active)$('overlayCredit').textContent=` · ${seasonLabel(active)}: ESPN team marks and NBA headshots.`;
$('offlineDownloads').hidden=location.protocol!=='file:';
options('provider',data.recruiting[1].map(r=>r[0]));options('year',data.recruiting[1].map(r=>r[1]));
for(const y of data.scoutYears)add($('season'),'option',seasonLabel(y)).value=y;
function conferences(){
 $('minimum').min=$year()===active?1:10;
 $('minimum').value=scoutMinimum();
 options('conf',['All conferences',...new Set(board.filter(r=>r[SC.season]===$year()&&r[SC.conference]).map(r=>r[SC.conference]).sort())])}
function $year(){return Number($('season').value)}
// The name a player goes by now, then the one in his earlier seasons if it was different.
const names=id=>{const rows=people.get(id);return [...new Set([rows.at(-1)[1],rows[0][1]])]};
function search(){const q=fold($('search').value.trim()),hits=$('hits');hits.replaceChildren();if(!q)return;
 for(const [id,list] of people){if(!ids.includes(id)&&(names(id).some(n=>fold(n).includes(q))||String(id)===q)){const [name,then]=names(id);
 const btn=add(hits,'button',`${name}${then?` (also ${then})`:''} · ${id} · ${list[0][4]}`);btn.onclick=()=>{if(ids.length>=3)ids.shift();ids.push(id);$('search').value='';search();render();focusInView($('search'))};if(hits.children.length===7)break}}
 if(!hits.children.length)add(hits,'p','No matches outside selection')}

function summary(title,items){const box=$('summary');box.replaceChildren();const label=add(box,'div',title);label.className='eyebrow';label.id='summaryTitle';box.setAttribute('aria-labelledby','summaryTitle');const max=Math.max(1,...items.map(a=>Math.abs(a[1]||0)));
 for(const [i,[label,value,sub,row]] of items.entries()){
   const group=add(box,'div'),line=add(group,'div'),name=add(line,'b'),note=add(group,'small');
   line.className='stat';add(line,'strong',fmt(value));
   if(tab===1){
     scoutBoard.playerName(name,row);
     evidenceLink(note,row[SC.school],scoutBoard.schoolHash(row));note.append(sub);
   }else if(!tab){
     careerButton(name,ids[i],label);note.textContent=sub;
     if(row)careerClub(note,row[0],row[2],row[3],row[4]);
   }else{name.textContent=label;note.textContent=sub}
   if(!tab){const rail=add(group,'div');rail.className='rail';add(rail,'i').style.cssText=`width:${100*(value||0)/max}%;background:${colors[i]}`}}
 if(!items.length)add(box,'p','Try a different selection.')}
const collegeArt = new Map((data.collegeLogos||[]).map(([season,team,path])=>[`${season}:${team}`,path]));
let olderArt;
function loadOlderArt(){
 return olderArt??=fetchBundle('logos').then(()=>{
  for(const [season,team,path] of bundles.logos)collegeArt.set(`${season}:${team}`,path);
 }).catch(err=>{olderArt=null;throw err});
}
function collegeLogo(el,season,team,src=collegeArt.get(`${season}:${team}`)){
 if(!src){
  // Earlier seasons load once, then fill in only the cells still on screen.
  if(team&&season<release.year&&!bundles.logos)loadOlderArt().then(()=>{if(el.isConnected)collegeLogo(el,season,team)},()=>{});
  return;
 }
 const logo=document.createElement('img');logo.className='club';logo.alt='';logo.title=`${el.textContent.split(' · ')[0]} · ${season-1}–${String(season).slice(-2)}`;logo.src=src;el.prepend(logo);
}
function detail(r){$('who').textContent=r[SC.name];$('school').textContent='';const school=add($('school'),'span',r[SC.school]);$('school').append(` · ${seasonLabel(r[SC.season])} · `);conferenceLogo(add($('school'),'span',r[SC.conference]||'Unassigned'),r[SC.season],r[SC.conference]);$('school').append(` · hoopR ${r[SC.athlete_id]}`);collegeLogo(school,r[SC.season],r[SC.team_id]);$('detail').replaceChildren();
 scoutBoard.action(r);
 for(const [k,i] of Object.entries({'Points / game':5,'Minutes / game':6,'Rebounds / game':19,'Assists / game':20,'Last five PPG':17,[`Previous ${r[SC.gp]>5?Math.min(10,r[SC.gp]-5):'ten'} PPG`]:18,'Role change':14,'Rate change':15,'Score-checked games':16,'Total games':4,'Usage %':8,'Points / 100':11})){const a=add($('detail'),'div');add(a,'small',k);add(a,'b',fmt(r[i]))}showDialog($('modal'))}
// The usual minimum once anyone has played that many games. Before then, half the most games played.
function startingMinimum(usual,games){
 const most=Math.max(0,...games);
 return most<usual?Math.ceil(most/2):usual;
}
const scoutMinimum=()=>$year()===active?startingMinimum(5,board.map(r=>r[SC.gp])):15;
// When nobody meets a minimum, say so and offer the one fix.
function belowMinimum(root,text,action,lower){
 root.replaceChildren();const p=add(root,'p',text+' ');p.className='loading';
 add(p,'button',action).onclick=()=>{lower();focusInView(root.querySelector('button'))};
}
let listed,ordered;
function drawTable(){
 pageLinks.table();
 // Sort the rows as first listed, so ties never depend on earlier clicks.
 if(rows!==ordered)listed=rows;
 rows=ordered=sort<0?listed:[...listed].sort((a,b)=>a[sort]==null?Number(b[sort]!=null):b[sort]==null?-1:dir*(typeof a[sort]==='number'?a[sort]-b[sort]:String(a[sort]).localeCompare(String(b[sort]))));
 page=Math.min(listPage()??page,Math.max(0,Math.ceil(rows.length/30)-1));
 const preset=tab===0?$('columns').value:'all';
 ledgerViews.table({head,rows,sort,dir,page,tab,preset},i=>{
   dir=sort===i?-dir:-1;sort=i;page=0;drawTable();
 });
 const low=$('minimum').min,games=Math.max(+low,+$('minimum').value);
 if(tab===1&&games>+low&&!board.some(r=>r[SC.gp]>=games))
  belowMinimum($('lines'),`No player has ${games} games this season.`,`Lower the minimum to ${low}`,()=>{$('minimum').value=low;render()});
 returnToList('lines','summary','pairResult');
}
const sidecarAttempts=new Map();
function sidecarURL(file){
  if(location.protocol==='file:')return file;
  const attempt=(sidecarAttempts.get(file)||0)+1;
  sidecarAttempts.set(file,attempt);
  return `${file}?build=${encodeURIComponent(release.built)}&try=${attempt}`;
}
// Player files write “Iowa St.” where the season archive writes “Iowa State”.
const schoolIds=new Map(Object.entries(data.collegeIds||{}).map(([name,id])=>[name.replace(/ St\.$/,' State'),id]));
const collegeYears=window.collegeYears={}, fetchingYears=new Map();
const archiveColumns={teams:['Season','School','Conference','W','L','Conf W','Conf L','PPG','Allowed','SRS','SOS','Final AP'],games:['Season','Date','School','PTS','Opponent','Opp PTS','Stage'],leaders:['Season','Player','School','Stat','Value'],players:['Season','Player','School','GP','PTS','PPG','RPG','APG','Source']};
if(data.archive){
 archiveColumns.gaps=['Season','Date','School','Team score','Player sum','Issue','Game ID','Team ID'];
 const link=add(dates,'button',`Review ${seasonLabel(release.year)} college scoring gaps`);
 link.id='collegeGapLink';
 link.onclick=()=>openCollegeGaps(release.year);
 $('archive').hidden=false;
 for(const y of data.archive)add($('archiveYear'),'option',`${y-1}–${String(y).slice(-2)}`).value=y;
 for(const [name,id] of [...schoolIds].sort((a,b)=>a[0].localeCompare(b[0])))add($('archiveTeam'),'option',name).value=id;
 for(const key of ['archiveYear','archiveMode','archiveTeam','archiveFind'])$(key).oninput=render;
 $('archiveNBA').onclick=()=>{archiveTarget=$('archiveYear').value;$('nba').click()};
}
// Only a school name matched to a team ID, and only when the season's file has a result for it.
function schoolGames([year,school]){
 if(schoolIds.has(school)&&collegeYears[year].games.some(g=>g[2]===school||g[4]===school))
  return `#view=archive${year===data.archive[0]?'':'&archiveYear='+year}&archiveMode=games&archiveTeam=${schoolIds.get(school)}`;
}
function openCollegeGaps(year){
 $('archiveYear').value=year;$('archiveMode').value='gaps';$('archiveFind').value='';
 $('archive').click();
}
function renderArchive(){
 const year=+$('archiveYear').value,mode=$('archiveMode'),q=fold($('archiveFind').value.trim());
 document.querySelector('h1').textContent='College history';$('kicker').textContent='Season archive / '+$('archiveYear').selectedOptions[0].text;
 mode.querySelector('[value=leaders]').disabled=year>2007;
 if(year>2007&&mode.value==='leaders')mode.value='teams';
 const hasCoverage=data.coverage.some(r=>r[0]===year);
 mode.querySelector('[value=gaps]').disabled=!hasCoverage;
 if(!hasCoverage&&mode.value==='gaps')mode.value='teams';
 const picked=$('archiveTeam');picked.parentElement.hidden=mode.value!=='games';
 const school=mode.value==='games'&&picked.value?picked.selectedOptions[0].text:'';
 $('title').textContent=(school&&school+' · ')+mode.selectedOptions[0].text;
 const note={teams:'Select a linked school for its game results. '+(year===active?'In progress · paired team boxes only.':'Published overall and conference records. SRS = schedule-adjusted rating. SOS = schedule strength. AP = final poll rank.'),games:'Available scores only, not a complete schedule. First team is not necessarily home. A dash indicates a missing date or stage.',leaders:'Published national leaderboards only. A player can appear in multiple categories.',players:year<2008?'Partial coverage: North Carolina, published leaders and available hoopR records starting in 2002–03. Leaders only = listed metrics, not a full stat line.':'Linked college player seasons. Use Scouting for independent box scores.'};
 note.gaps='One row per team and game. Compare the team score with points from positive-minute player logs with IDs. Missing rows are not zero. A mismatch does not establish which source is correct.';
 $('archiveInfo').textContent=note[mode.value];
 $('note').textContent='CSV files list the ending year. Sources: Sports Reference, J. Trono’s NCAA archive, March Machine Learning Mania, hoopR and Pathways. Missing information is not zero.';
 if(!collegeYears[year]){
   delete $('lines').dataset.error;
   $('lines').textContent='Loading season…';$('count').textContent='';$('export').disabled=$('pages').hidden=true;
   if(!fetchingYears.has(year)){
     const script=add(document.head,'script');fetchingYears.set(year,script);
     script.onload=script.onerror=()=>{
       fetchingYears.delete(year);script.remove();
       const item=collegeYears[year];
       if(!Object.keys(archiveColumns).every(k=>Array.isArray(item?.[k])&&item[k].every(r=>Array.isArray(r)&&r[0]===year))
          ||!item.teams.length||!item.games.length)delete collegeYears[year];
       if(tabs[tab]?.id!=='archive'||+$('archiveYear').value!==year)return;
       if(collegeYears[year])render();else {
         $('lines').dataset.error='1';
         $('lines').textContent='Season file unavailable. ';
         add($('lines'),'button','Retry').onclick=()=>{render();saveSoon()};
       }};
     script.src=sidecarURL(`college-${year}.js`);
   }return;
 }
 head=archiveColumns[mode.value];rows=collegeYears[year][mode.value].filter(r=>(!school||r[2]===school||r[4]===school)&&(!q||fold(r.join(' ')).includes(q)));drawTable();
}
for(const y of data.nbaGapSeasons||[]){
  add($('gapSeason'),'option',`NBA gaps · ${y-1}–${String(y).slice(-2)}`).value=y;
}
$('gapSeason').onchange=render;
$('gapSearch').oninput=render;
function renderGaps(){
  const season=$('gapSeason').value,q=fold($('gapSearch').value.trim());
  $('kicker').textContent='Source comparison / NBA';
  document.querySelector('h1').textContent='NBA player discrepancies';
  $('title').textContent='Season totals vs. logged games';
  $('note').textContent='Rankings use reported totals. Splits use logs. A dash means no matching logs, not zero. Differences do not establish which source is correct.';
  head=['Player','Season','Club','Reported GP','Logged GP','Reported PTS','Logged PTS','NBA ID'];
  rows=bundles.gaps.filter(g=>(season==='all'||g.season===+season)&&fold(`${g.name} ${g.team}`).includes(q))
    .map(g=>[g.name,g.season,g.team,g.games,g.gp,g.points,g.pts,g.nba_id]);
  drawTable();
}
const homePage=createTeamHome();
const scoutBoard=createScoutBoard();
$('home').hidden=!homePage;
$('home').onclick=()=>{if(!restoring)saveScroll();pageLinks.clear();tab=-1;render()};
let resizeChart, archiveTarget, viewRevision=0;
const bundles=window.researchData=Object.create(null), pending=new Map();
const hasCompressed=name=>location.protocol!=='file:'&&release.bundles.includes(name+'.bin');
async function loadCompressed(name,prefix,valid){
  // Fetch data, not a multi-megabyte executable script. The offline path below
  // still uses classic scripts because file:// cannot reliably fetch siblings.
  async function download(compressed){
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),45000);
    try{
      const response=await fetch(sidecarURL(name+(compressed?'.bin':'.js')),{signal:controller.signal,cache:'no-store'});
      if(!response.ok)throw Error('Request failed: '+name);
      let records;
      if(compressed){
        const stream=response.body.pipeThrough(new DecompressionStream('gzip'));
        records=await new Response(stream).json();
      }else{
        const text=(await response.text()).trim();
        if(!text.startsWith(prefix)||!text.endsWith(';'))throw Error('Invalid file: '+name);
        records=JSON.parse(text.slice(prefix.length,-1));
      }
      if(!valid(records))throw Error('Invalid data: '+name);
      return records;
    }finally{clearTimeout(timer)}
  }
  if(typeof DecompressionStream==='function'){
    try{return await download(true)}catch{/* Try the uncompressed data once. */}
  }
  return download(false);
}
const validBundle={
  careers:d=>d?.[0]?.[0]==='player_id'&&Array.isArray(d[1])&&d[1].length,
  pro:d=>Array.isArray(d?.players)&&Array.isArray(d.teams)
};
function fetchBundle(key){
  if(hasCompressed('bundle-'+key)){
    if(!pending.has(key))pending.set(key,loadCompressed('bundle-'+key,`window.researchData["${key}"]=`,validBundle[key]).then(records=>{bundles[key]=records})
      .catch(()=>{throw Error(key)}).finally(()=>pending.delete(key)));
    return pending.get(key);
  }
  if(!pending.has(key))pending.set(key,new Promise((resolve,reject)=>{
    const script=add(document.head,'script');
    script.onload=()=>bundles[key]?resolve():reject(new Error(key));
    script.onerror=()=>reject(new Error(key));
    script.src=sidecarURL(`bundle-${key}.js`);
  }).finally(()=>pending.delete(key)));
  return pending.get(key);
}
let proReady=false;
const labBundles=['pro','gaps'];
let labTarget, seasonStatus;
function preparePro(){
  if(!proReady){nbaLab.addHistory(bundles.pro,bundles.gaps);proReady=true}
}
function showDownloads(){
  const box=$('portable');
  box.hidden=tab!==4||location.protocol!=='file:'||!data.portable;
  if(box.hidden||box.querySelector('a'))return;
  const links=box.querySelector('div');
  for(const name of ['teams.sqlite','nba.sqlite','college.sqlite','teams.duckdb','teams.csv','games.csv','teams.parquet','games.parquet','example.sql']){
    const bytes=data.portable[name];
    if(!Number.isFinite(bytes))continue;
    const link=add(links,'a',`${name} · ${fmt(bytes)} B`);
    link.href='../portable-review/'+name;link.download=name;
  }
  add(links,'a','Release details and checksums').href='../portable-review/manifest.json';
}
function recruitDetail(){
  const panel=$('recruitDetail'),picker=$('classBand'),status=$('classCounts'),box=$('classRows');
  panel.hidden=tab!==2||!release.bundles.includes('bundle-recruits.js');
  if(tab!==2)return;
  const provider=$('provider').value,year=+$('year').value,band=picker.value;
  const groups=data.recruiting[1].filter(r=>r[0]===provider&&r[1]===year);
  const peer=$('peerProvider'),prior=peer.value,comparison=$('peerCounts');
  const alternatives=new Set(data.recruiting[1].filter(r=>r[1]===year&&r[0]!==provider).map(r=>r[0]));
  peer.replaceChildren();peer.disabled=!groups.length||!alternatives.size;
  add(peer,'option',peer.disabled?'No comparable list':'One list only').value='';
  for(const name of alternatives)add(peer,'option',name);
  if(!peer.disabled&&alternatives.has(prior))peer.value=prior;
  comparison.hidden=true;comparison.textContent='';
  options('classBand',groups.map(r=>r[2]));
  if(groups.some(r=>r[2]===band))picker.value=band;
  pageLinks.recruiting();
  if(panel.hidden||!panel.open)return;
  box.replaceChildren();$('classDownload').disabled=true;
  if(!groups.length){status.textContent='No completed cohort for this provider and year.';return}
  if(!bundles.recruits){
    status.textContent='Loading cohort…';
    fetchBundle('recruits').then(recruitDetail,()=>{
      status.textContent='Recruit details unavailable. ';
      add(status,'button','Retry').onclick=recruitDetail;
    });return;
  }
  const selected=picker.value;
  const members=bundles.recruits.filter(r=>r[0]===provider&&r[1]===year&&r[2]===selected);
  const drafted=members.filter(r=>r[7]!=null).length,nba=members.filter(r=>r[8]>0).length;
  const totals=groups.find(r=>r[2]===selected);
  if(totals[3]!==members.length||totals[4]!==drafted||totals[5]!==nba){status.textContent='Cohort totals differ. Reload the matching release.';return}
  status.textContent=`${provider} · ${year} · ${members.length} recruits · ${drafted} drafted · ${nba} NBA appearances (players)`;
  const other=peer.value,ranks=new Map(),extra=[];
  if(other){
    for(const [source,cohort,range,rank,id] of bundles.recruits){
      if(source!==other||cohort!==year||id==null)continue;
      if(ranks.has(id)){status.textContent='Ambiguous peer ranking. Check the source list.';return}
      ranks.set(id,{range,rank});
    }
    const shared=members.filter(r=>ranks.has(r[4]));
    const same=shared.filter(r=>ranks.get(r[4]).range===selected);
    comparison.hidden=false;
    comparison.textContent=`${shared.length} of ${members.length} linked to ${other} ranks 1–100. `+
      (shared.length?`${same.length} of ${shared.length} linked players in the same band. `:'')+
      `Difference = ${other} rank minus ${provider} rank. Not linked does not mean unranked. Outcomes use the full ${provider} band.`;
    extra.push('Peer provider','Peer rank','Rank difference');
  }
  const table=add(box,'table'),title=table.createTHead().insertRow();table.setAttribute('aria-label','Ranked recruits');
  for(const col of ['Rank','Player',...(other?['Peer rank','Difference']:[]),'Draft','NBA seasons','NBA GP','NBA PPG','Schools'])add(title,'th',col).scope='col';
  const body=table.createTBody();
  const exported=[];
  for(const member of members){
    const [,,,rank,id,name,path,draft,seasons,gp,pts]=member;
    const peerRank=ranks.get(id)?.rank,difference=peerRank==null?null:peerRank-rank;
    const row=body.insertRow();
    for(const value of [rank,name,...(other?[peerRank??'Not linked',difference]:[]),draft,seasons,gp,gp&&pts!=null?(pts/gp).toFixed(2):null,path])add(row,'td',fmt(value));
    exported.push(other?[...member,other,peerRank,difference]:member);
  }
  // A recruit ID alone does not imply that the career ledger has a row.
  function linkCareers(){
    if(!table.isConnected)return;
    const available=data.players?people:new Set(bundles.directory.players.map(r=>r[0]));
    members.forEach((member,i)=>{
      const id=member[4];
      if(id==null||!available.has(id))return;
      const cell=body.rows[i].cells[1];cell.replaceChildren();
      const button=add(cell,'button',member[5]);button.onclick=()=>labProfile(id,button);
    });
  }
  if(data.players||bundles.directory)linkCareers();
  else fetchBundle('directory').then(linkCareers,()=>{
    if(table.isConnected)add(status,'button','Retry career links').onclick=recruitDetail;
  });
  $('classDownload').disabled=false;
  $('classDownload').onclick=()=>downloadCSV('Recruits-'+year+'-'+selected,
    ['Provider','Class','Band','Rank','Player ID','Name','Schools','Draft year','NBA seasons','NBA GP','NBA points',...extra],exported);
}
$('recruitDetail').ontoggle=$('classBand').onchange=$('peerProvider').onchange=recruitDetail;
function careerButton(parent,id,name){
  const button=add(parent,'button',name);
  button.setAttribute('aria-haspopup','dialog');button.onclick=()=>profile(id);
}
const collegeByName=new Map();
for(const [tid,name] of data.home?.schools||[])collegeByName.set(name,collegeByName.has(name)?null:tid);
function collegeId(year,team){
  const tid=year===data.home?.year&&collegeByName.get(team);
  return tid&&data.home.peers?.[tid]?tid:null;
}
function careerClub(parent,id,year,level,team){
  const record=level==='NBA'&&nbaLab.lookup?.(id,year);
  const tid=level==='College'&&collegeId(year,team);
  evidenceLink(parent,fmt(team),level==='NBA'?record&&record.team===team&&nbaLab.clubHash(team,year):tid&&`#team=college:${tid}`);
}
function playerMatrix(lists){
  const panel=$('playerMatrix'),picker=$('pairSeason'),result=$('pairResult');
  panel.hidden=lists.length<2;
  if(panel.hidden)return;
  const selected=picker.value;
  const groups=new Map();
  lists.forEach((list,i)=>{
    for(const row of list){
      const key=`${row[3]}:${row[2]}`;
      if(!groups.has(key))groups.set(key,lists.map(()=>[]));
      groups.get(key)[i].push(row);
    }
  });
  picker.replaceChildren();
  for(const [key,matches] of [...groups].filter(([,m])=>m.every(t=>t.length===1)).sort((a,b)=>b[1][0][0][2]-a[1][0][0][2])){
    const [,,year,level]=matches[0][0];
    add(picker,'option',`${level} · ${seasonLabel(year)}`).value=key;
  }
  if([...picker.options].some(o=>o.value===selected))picker.value=selected;
  picker.disabled=!picker.options.length;
  picker.onchange=()=>{
    result.replaceChildren();
    if(picker.disabled){add(result,'p','No shared single-record season at this level and minimum GP.');return}
    const rows=groups.get(picker.value).map(m=>m[0]);
    const table=add(result,'table'),title=table.createTHead().insertRow();table.setAttribute('aria-label','Side-by-side player stats');
    add(title,'th','Metric').scope='col';
    for(const [id,name] of rows){
      const cell=add(title,'th');cell.scope='col';careerButton(cell,id,name);
    }
    const body=table.createTBody();
    for(const [i,k] of ['Team','GP','PPG','RPG','APG','eFG %','TS %'].entries()){
      const tr=body.insertRow();add(tr,'th',k).scope='row';
      for(const r of rows){
        const cell=add(tr,'td');
        if(i)cell.textContent=fmt(r[i+4]);else careerClub(cell,r[0],r[2],r[3],r[4]);
      }
    }
    if(rows.some(r=>r[11]))add(result,'small','Scoring discrepancy: see the season ledger.');
    if(rows[0][2]===active)add(result,'p',`In progress · finals through ${rows[0][3]==='NBA'?release.nbaThrough:release.collegeThrough}`);
  };
  picker.onchange();
}
function indexCareers(){
  if(data.players)return;
  data.players=bundles.careers;
  for(const row of data.players[1]){
    if(!people.has(row[0]))people.set(row[0],[]);
    people.get(row[0]).push(row);
  }
  pageLinks.careers(data.players[3]);
}
// Disabling a button while it loads drops focus. Return it, so closing the profile lands back here.
// False means the reader has moved on, so nothing should open.
function refocus(button){
  button.disabled=false;
  if(document.activeElement===document.body)focusInView(button);
  return document.activeElement===button;
}
async function labProfile(id,button){
  button.disabled=true;
  try{
    if(!bundles.careers)await fetchBundle('careers');
    if(!button.isConnected||!button.getClientRects().length)return;
    indexCareers();
    if(!people.has(id)){button.textContent='No linked career';return}
    if(refocus(button))profile(id);
  }catch{button.textContent='Retry career profile'}
  finally{button.disabled=false}
}
let profileFrom=-1; // The table button that opened it.
function profile(id,direct=false){
  const dialog=$('profile'),career=people.get(id);
  dialog.replaceChildren();
  const top=add(dialog,'div');top.className='row';
  add(top,'h2',names(id)[0]).id='profileTitle';
  add(top,'button','Close ×').onclick=pageLinks.dismiss;
  add(dialog,'p',`Pathways ID ${id} · All recorded seasons, regardless of comparison filters`);
  let prior;
  for(const row of career){
    const [,,year,level,team,games,ppg,rpg,apg]=row;
    const item=add(dialog,'article');
    careerClub(add(item,'b',`${seasonLabel(year)} · ${level} · `),id,year,level,team);
    add(item,'p',`${fmt(games)} GP · ${fmt(ppg)} PPG · ${fmt(rpg)} RPG · ${fmt(apg)} APG`);
    if(level==='College'){
      if(prior&&prior[2]+1===year&&prior[4]!==team&&prior[5]>0&&games>0)
        add(item,'p',`School change: ${prior[4]} → ${team}`);
      prior=row;
    }
    if(row[11])add(item,'small','Scoring and shooting totals differ.');
    if(year===active)add(item,'p',`Provisional · finals through ${level==='NBA'?release.nbaThrough:release.collegeThrough}`);
    if(level==='NBA'&&data.nba){seasonAction(item,id,year,false,true);seasonAction(item,id,year,true,true)}
    if(level==='College'&&homePage){
      const tid=collegeId(year,team),aids=tid?pageLinks.athleteIds(id,year):[];
      if(aids.length){
        const suffix=`${names(id)[0]} · ${seasonLabel(year)}`;
        const button=add(item,'button','');
        const setLabel=label=>{button.textContent=label;button.setAttribute('aria-label',`${label}: ${suffix}`)};
        button.className='seasonAction';
        setLabel('Game log');
        button.onclick=async()=>{
          button.disabled=true;
          try{
            const school=await homePage.load(tid);
            if(!button.isConnected||!$('profile').open)return;
            if(!refocus(button))return;
            const matches=(school.roster||[]).filter(r=>aids.includes(r[SC.athlete_id]));
            if(matches.length!==1){setLabel('Game log unavailable');return}
            setLabel('Game log');
            detail(matches[0]);
            const log=$('filmLog');if(log)log.open=true;
          }catch{if(button.isConnected)setLabel('Game log · Retry')}
          finally{button.disabled=false}
        };
      }
    }
  }
  add(dialog,'small','Source: Pathways season ledger. NBA regular-season totals and appearance logs may differ. School changes compare consecutive playing seasons, not portal entries. — means unavailable.');
  const opener=document.activeElement;
  profileFrom=$('lines').contains(opener)?[...$('lines').querySelectorAll('button')].indexOf(opener):-1;
  showDialog(dialog);dialog.scrollTop=0;pageLinks.opened(id,direct,opener);
}
function seasonAction(cell,id,year,advanced,fromProfile=false,gapName=null){
  const name=gapName??names(id)[0],title=advanced?'Advanced stats':'Open in NBA Lab';
  const button=add(cell,'button',gapName??title);
  button.className='seasonAction';
  button.setAttribute('aria-label',`${title}: ${name} · ${seasonLabel(year)}`);
  const key=`${id}:${year}`;
  const attr=advanced?'data-advanced':'data-season-link';
  button.setAttribute(attr,key);
  button.onclick=async()=>{
    const revision=++viewRevision;
    seasonStatus?.remove();
    const status=seasonStatus=add(cell,'small','Loading…');
    status.setAttribute('role','status');
    const current=()=>revision===viewRevision&&button.isConnected&&(!fromProfile||$('profile').open);
    try{
      await Promise.all(labBundles.filter(key=>!bundles[key]).map(fetchBundle));
      if(!current())return;
      preparePro();
    }catch{
      if(!current())return;
      status.textContent='NBA data unavailable. ';
      add(status,'button','Retry').onclick=()=>button.click();
      return;
    }
    const record=gapName?nbaLab.lookupNBA(id,year):nbaLab.lookup(id,year);
    if(!record){status.textContent='No unique NBA link for this season.';return}
    status.remove();
    if(fromProfile&&!advanced)$('profile').close();
    // Lab filters and pins are independent.
    const saved={ids,sort,dir,page,x:scrollX,y:scrollY,left:$('lines').scrollLeft,top:$('lines').scrollTop,from:profileFrom};
    const back=()=>{
      ids=saved.ids;
      $(gapName?'quality':'compare').click();
      ({sort,dir,page}=saved);
      drawTable();
      $('lines').scrollTo(saved.left,saved.top);
      scrollTo(saved.x,saved.y);
      const focus=fromProfile?$('lines').querySelectorAll('button')[saved.from]??$(`profile-${id}`):$('lines').querySelector(`[${attr}="${key}"]`);
      focus?.focus({preventScroll:true});
    };
    const open=destination=>{
      if(fromProfile)$('profile').close();
      const fromLab=$('nbaCard').open;
      if(fromLab)$('nbaCard').close();
      labTarget={record,destination,back:fromLab?null:back,backLabel:gapName?'Back to coverage':'Back to comparison'};
      $('nba').click();
    };
    if(advanced)nbaLab.seasonDetail(record,open);else open();
  };
}
const heads={compare:['Player','Season','Level','Team','GP','PPG','RPG','APG','eFG %','TS %'],
 scout:['Player','School','Conference','Year','GP','PPG','MPG','TS %','Usage %','SOS','SD','Pts/100','Δ form'],
 recruiting:['Provider','Class','Rank','Recruits','Drafted','NBA','Draft %','NBA %','Seasons','NBA PPG'],
 transfers:['Season','Movers','Matched','Raw Δ','Matched Δ','RPG Δ','APG Δ'],
 quality:['Season','Team games','Player games','Appearances','Team gaps','Player gaps','Score gaps','Change %','Alert']};
function pageTitle(name){document.title=name+' · Second Break'}
function render(){
 if(tab!==-1)pageTitle(tabs[tab].textContent);
 // Methods and Data coverage are links; the rest are buttons.
 tabs.forEach(t=>{if(t.matches('button'))t.setAttribute('aria-pressed',t===tabs[tab])});
 $('paths').setAttribute('aria-pressed',tab===2||tab===3);
 const revision=++viewRevision;
 page=0;sort=-1;resizeChart=null;
 const section=tabs[tab]?.id, status=$('loadStatus');
 head=heads[section]||[];
 pageLinks.buttons(section);
 if(section!=='nba')archiveTarget=null;
 const required=section==='compare'?['careers']:section==='nba'?labBundles:section==='scout'?[`scout-${$year()}`]:section==='quality'&&$('gapSeason').value?['gaps']:[];
 if(section==='compare'&&bundles.careers)indexCareers();
 if(section==='compare'&&pageLinks.needsHistory())required.push('pro');
 const missing=required.filter(key=>!bundles[key]);
 status.hidden=true;delete status.dataset.error;
 $('definitions').hidden=section!=='methods';
 $('methods').setAttribute('aria-current',section==='methods'?'page':section==='quality');
 dates.hidden=section!=='methods'&&section!=='quality';
 if(section==='methods'||missing.length){
   $('teamHome').hidden=$('nbaLab').hidden=$('pathways').hidden=$('export').hidden=true;
   $('home').setAttribute('aria-pressed','false');
   document.querySelector('h1').textContent=tabs[tab].textContent;
   $('kicker').textContent='Research';
   if(section==='methods')return;
   status.hidden=false;status.textContent='Loading research data…';
   Promise.all(missing.map(fetchBundle)).then(()=>{if(revision===viewRevision)render()},err=>{
     if(revision!==viewRevision)return;
     status.dataset.error='1';
     status.textContent=err.message==='careers'?'Player data didn’t load. Check your connection and retry. ':`Could not load bundle-${err.message}.js. Check dashboard files. `;
     add(status,'button','Retry').onclick=()=>{render();saveSoon()};
   });
   return;
 }
 if(section==='nba')preparePro();
 if(section==='compare')pageLinks.players();
 if(section==='scout'&&board!==bundles[required[0]]){
   data.scout=board=bundles[required[0]];
   conferences();
 }
 $('home').setAttribute('aria-pressed',tab===-1);$('teamHome').hidden=tab!==-1;$('export').hidden=tab===-1;
 if(tab===-1){$('pathways').hidden=$('nbaLab').hidden=true;homePage.render();return}
 const historyTab=tabs[tab].id==='archive';
 $('archiveFilters').hidden=$('archiveInfo').hidden=!historyTab;
 const showingGaps=tab===4 && !!$('gapSeason').value;
 $('gapFilters').hidden=tab!==4;
 $('pathViews').hidden=tab!==2&&tab!==3;
 showDownloads();
 $('gapLabel').hidden=!showingGaps;
 const layout=document.querySelector('#pathways .layout');
 layout.hidden=historyTab||showingGaps;
 // Scouting reads results first, then the chart.
 (tab===1?$('note'):$('lines').parentElement).before(layout);
 const lab=tabs[tab].id==='nba';$('pathways').hidden=lab;$('nbaLab').hidden=!lab;
 if(lab){
   nbaLab.render(labTarget);labTarget=undefined;
   if(archiveTarget){
     $('nbaMode').value='players';$('nbaYear').value=archiveTarget;archiveTarget=null;
     $('nbaMode').dispatchEvent(new Event('change'));
   }
   return;
 }const picks=$('picks');picks.replaceChildren();['players','board','recruits'].forEach((id,i)=>$(id).hidden=i!==tab);
 $('comparisonTools').hidden=tab!==0;
 recruitDetail();
 transferList(tab===3);
 if(!tab){
   $('profiles').replaceChildren();
   for(const id of ids){
     const button=add($('profiles'),'button','Profile: '+names(id)[0]);
     button.id=`profile-${id}`;button.onclick=()=>profile(id);
   }
 }
 if(historyTab){renderArchive();return}
 if(showingGaps){renderGaps();return}
 const titles=['Player comparison','College scouting board','Recruiting outcomes','Transfer performance','Coverage monitor'];document.querySelector('h1').textContent=titles[tab];
 $('kicker').textContent=['Career paths  /  '+fmt(people.size)+' players','Independent game logs','Five-year follow-up','Consecutive seasons','Source comparison'][tab];
 $('title').textContent=['Season ledger','Player seasons','Rank groups','Change by origin season','Season audit'][tab];
 $('note').textContent=['CSV files list the ending year. † Reported scoring and shooting totals differ by more than one point. Adding a fourth player replaces the first.','Select a name for role and scoring detail. Surge: final five games ≥5 PPG above prior ten, averaging ≥20 minutes in the final five. SOS = opponent win %, excluding focal games. Usage and points per 100 are estimates from score-checked games. SD = scoring standard deviation.','Preferred top 100. Missing links count as no observed outcome. NBA PPG is game-weighted.','Movers played 10+ games with known PPG in both seasons; matched change subtracts the average change for stayers in the same origin season, class, 5-PPG band and 10-game band. Not causal.','Gaps count team sides, not unique games. Alerts flag changes above 15% in observed games, not necessarily errors.'][tab];
 if(tab===1&&$year()===active){
   $('kicker').textContent=`${seasonLabel(active)} / In progress · ESPN & hoopR`;
   $('note').textContent=`Available finals through ${release.collegeThrough}. Missing minutes are excluded. `+$('note').textContent;
 }
 if(tab===0&&active)$('note').textContent=`${seasonLabel(active)} is in progress. College averages use positive-minute box scores. `+$('note').textContent;
 const series=[];let labels=[],leaders;
 function legend(name,i,remove){const a=add(picks,remove?'button':'span',name+(remove?'  ×':''));if(remove)a.onclick=remove;const dot=add(a,'i');dot.className='dot';dot.style.setProperty('--c',colors[i]);a.prepend(dot)}
 if(!tab){const metric=$('metric').value,k=data.players[0].indexOf(metric);$('heading').textContent=$('metric').selectedOptions[0].text+' by season';$('unit').textContent=metric.toUpperCase().replace('_PCT',' %');
 const list=ids.map(id=>people.get(id).filter(r=>(!$('level').value||r[3]===$('level').value)&&(+r[5]>=+$('games').value)));
 playerMatrix(list);
 labels=[...new Set(list.flat().map(r=>r[2]))].sort();const stats=[];
 ids.forEach((id,i)=>{const name=names(id)[0];legend(name,i,()=>{ids=ids.filter(n=>n!==id);search();render();focusInView(picks.querySelectorAll('button')[Math.min(i,ids.length-1)]||$('search'))});series.push({name,points:list[i].map(r=>[labels.indexOf(r[2]),r[k],`${seasonLabel(r[2])} · ${r[4]}`])});const peak=list[i].filter(r=>r[k]!=null).sort((a,b)=>b[k]-a[k])[0];stats.push([name,peak?.[k],peak?`${seasonLabel(peak[2])} · ${peak[3]} · `:'No qualifying value',peak])});summary('Peak season  /  '+$('unit').textContent,stats);
 rows=list.flat().map(r=>[names(r[0])[0]+(r[11]?' †':''),...r.slice(2,11),r[0]])
 }else{
 let cols;
 if(tab===1){scoutBoard.update();let q=fold($('find').value.trim());rows=scoutBoard.filter(board.filter(r=>r[SC.season]===$year()&&r[SC.gp]>=Math.max(+$('minimum').min,+$('minimum').value)&&(!$('conf').selectedIndex||r[SC.conference]===$('conf').value)&&(!$('surge').checked||r[SC.surge])&&fold(r[SC.name]+' '+r[SC.school]).includes(q)));$('heading').textContent='Scoring leaders';$('unit').textContent='TOP 6 · PPG';cols=[];leaders=rows.slice(0,6);summary('Top scorers',rows.slice(0,3).map(r=>[r[SC.name],r[SC.ppg],' · '+r[SC.gp]+' games',r]))}
 if(tab===2){rows=data.recruiting[1].filter(r=>r[0]===$('provider').value&&r[1]==$('year').value);labels=rows.map(r=>r[2]);cols=[6,7];$('heading').textContent='Outcomes by rank';$('unit').textContent='PERCENT';const sum=i=>rows.reduce((a,r)=>a+r[i],0);summary('Class totals',[['Recruits',sum(3),'Observed records'],['Drafted',sum(4),'First five drafts'],['NBA',sum(5),'At least one appearance']])}
 if(tab===3){rows=[...data.moves[1]].reverse();cols=[3,4];$('heading').textContent='Scoring change';$('unit').textContent='PPG';summary('Latest origin season',rows.slice(-1).flatMap(r=>[['Movers',r[1],seasonLabel(r[0])+' season'],['Raw change',r[3],'Points per game'],['Matched change',r[4],r[2]+' matched movers']]))}
 if(tab===4){rows=[...(data.coverage||[])].reverse();cols=[4,5,6];$('heading').textContent='Coverage gaps';$('unit').textContent='TEAM SIDES';summary('Coverage',[[ 'Seasons',rows.length,'Observed feeds'],['Appearances',rows.reduce((a,r)=>a+r[3],0),'Positive minutes'],['Volume alerts',rows.filter(r=>r[8]).length,'Year-over-year change >15%']])}
 if(tab>2)labels=rows.map(r=>r[0]);cols.forEach((k,i)=>{legend(head[k],i);series.push({name:head[k],points:rows.slice(0,labels.length).map((r,j)=>[j,r[k],r[0]])})})}
 resizeChart=resize=>{if(tab===1){ledgerViews.leaders(leaders);scoutBoard.plot(resize===true)}else ledgerViews.trend(series,labels,tab!==0)};resizeChart();drawTable()}
const viewNames=tabs.map(b=>b.id||b.textContent.toLowerCase());
let restoring=false,scrollTimer,restoreY=null,startY=0,keepScroll=false;
function historyState(){try{return history.state}catch{return null}}
try{history.scrollRestoration='manual'}catch{}
const pageLinks=createPageLinks();
const scrollFailed=()=>!$('startupRetry').hidden||!!$('loadStatus').dataset.error||
  (tab===-1?!!$('teamContent').dataset.error:tabs[tab]?.id==='nba'?!!$('nbaTable').dataset.error:tabs[tab]?.id==='archive'&&!!$('lines').dataset.error);
const scrollLoading=()=>!scrollFailed()&&(document.body.classList.contains('booting')||!$('loadStatus').hidden||
  (tab===-1?!$('teamContent').childElementCount:tabs[tab]?.id==='nba'?!$('nbaTable').childElementCount:tabs[tab]?.id==='archive'&&!$('lines').childElementCount));
function saveScroll(){
  clearTimeout(scrollTimer);
  const y=Math.floor(scrollY);
  if(restoreY!=null||scrollFailed()||historyState()?.y===y)return;
  if(scrollLoading()){saveSoon();return}
  try{history.replaceState({...historyState(),y},'')}catch{}
}
// A page can open part-way down without a scroll event, so its place is saved once it is drawn.
function saveSoon(){clearTimeout(scrollTimer);scrollTimer=setTimeout(saveScroll,150)}
const stopRestore=()=>{restoreY=null;scrollObserver.disconnect()};
function applyScroll(){
  if(restoreY==null||scrollLoading())return;
  if(document.documentElement.scrollHeight-innerHeight<restoreY)return;
  const y=restoreY;stopRestore();scrollTo(0,y);
}
const scrollObserver=new ResizeObserver(applyScroll);
function armScroll(){
  stopRestore();
  const savedY=historyState()?.y;
  keepScroll=Number.isFinite(savedY);
  if(!keepScroll){if(!returningToEvidence())scrollTo(0,0);saveSoon();return}
  if(returningToEvidence())return;
  restoreY=savedY;startY=scrollY;
  scrollObserver.observe(document.querySelector('main'));
  requestAnimationFrame(applyScroll);
}
for(const t of ['wheel','touchstart','pointerdown','keydown'])addEventListener(t,stopRestore,{passive:true,capture:true});
addEventListener('scroll',()=>{if(restoreY!=null){if(!scrollLoading()&&scrollY>0&&Math.abs(scrollY-startY)>2&&Math.abs(scrollY-restoreY)>2)stopRestore()}else saveSoon()},{passive:true});
addEventListener('pagehide',saveScroll);
document.addEventListener('click',e=>{if(e.target.closest('a[href]'))saveScroll()},true);
// Keep keyboard focus clear of sticky table headers and sticky first columns.
document.addEventListener('focusin',({target})=>{
  if(!target.matches?.(':focus-visible'))return;
  const box=target.closest('#lines,.scroller,.standingsScroll,.boxScroll,#scoutCompare,#filmLog .filmRows');
  const cell=box&&target.closest('thead th,tbody td,tbody th,tfoot td,tfoot th');
  if(!cell)return;
  const table=cell.closest('table'),row=cell.parentElement,head=table?.tHead,inHead=row.parentElement===head;
  const headSticky=head?.rows[0]?.cells[0]&&getComputedStyle(head.rows[0].cells[0]).position==='sticky';
  const stickyCol=[...row.cells].find(c=>{const s=getComputedStyle(c);return s.position==='sticky'&&s.left!=='auto'});
  const hr=!inHead&&headSticky&&box.scrollHeight>box.clientHeight?head.getBoundingClientRect():null;
  const sr=stickyCol&&box.scrollWidth>box.clientWidth?stickyCol.getBoundingClientRect():null;
  if(hr)box.style.setProperty('--sticky-top',Math.ceil(hr.height)+1+'px');
  if(sr)box.style.setProperty('--sticky-left',Math.ceil(sr.width)+1+'px');
  target.scrollIntoView({block:'nearest',inline:'nearest'});
  const r=target.getBoundingClientRect();
  if(hr){const top=head.getBoundingClientRect().bottom;if(r.top<top)box.scrollTop-=top-r.top}
  if(sr&&!stickyCol.contains(target)){
    const left=stickyCol.getBoundingClientRect().right,right=box.getBoundingClientRect().right;
    if(r.left<left)box.scrollLeft-=left-r.left;
    else if(r.right>right)box.scrollLeft+=r.right-right;
  }
});
function recordView(hash){
  if(restoring||location.hash===hash)return;
  saveScroll();stopRestore();keepScroll=false;
  const target=location.href.split('#')[0]+hash;
  try{window.history.pushState(null,'',target);saveSoon()}catch{} // Some offline viewers disable history.
}
const dialogStack=[];
function showDialog(dialog){
  const i=dialogStack.indexOf(dialog);
  if(i>=0)dialogStack.splice(i,1);
  dialogStack.push(dialog);
  dialog.showModal();
}
function closeDialogs(){
  const open=[...dialogStack.splice(0).reverse(),...document.querySelectorAll('dialog[open]')];
  for(const d of new Set(open)){d.inert=false;if(d.open)d.close()}
}
function restoreView(keepDialogs=false){
  restoring=true;
  if(!keepDialogs)armScroll();
  try{
    if(!keepDialogs)closeDialogs();
    const view=pageLinks.restore();
    if(view>=0&&!tabs[view].hidden){
      const starting=document.body.classList.contains('booting');
      tabs[view].click();startupState.ready();
      if(starting)resizeChart?.(); // It was drawn behind the loading screen, where it has no width.
    }
    else if(homePage){homePage.restoreTeam(location.hash);$('home').click()}
    else{render();startupState.ready()}
    pageLinks.resume();
  }finally{restoring=false}
}
addEventListener('popstate',()=>{
  stopRestore();
  if(pageLinks.back())return;
  const left=tabs[tab];restoreView();
  if(left?.matches('a')&&left!==tabs[tab])left.focus({preventScroll:true});
  // A school's games replace the table its link was in. Back returns to the link instead.
  if(left===$('archive')&&left===tabs[tab]&&!historyState()?.list){$('title').tabIndex=-1;$('title').focus()}
});
tabs.forEach((b,i)=>b.onclick=e=>{
  if(b.matches('a')){
    if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
    e.preventDefault();
  }
  if(!restoring){pageLinks.clear();listReturn=null}
  if(tab!==i)recordView('#view='+viewNames[i]);
  tab=i;
  render();
  if(b.matches('a')){const heading=document.querySelector('h1');heading.tabIndex=-1;heading.focus()}
});
$('paths').onclick=()=>$('pathViews').querySelector('button').click();
$('search').oninput=search;$('search').onkeydown=e=>{if(e.key==='Escape')$('hits').replaceChildren();if(e.key==='Enter')$('hits').querySelector('button')?.click()};
const searchWrap=$('searchWrap');
$('hits').onkeydown=e=>{if(e.key==='Escape'){$('hits').replaceChildren();focusInView($('search'))}};
searchWrap.addEventListener('focusout',e=>{if(e.relatedTarget&&!searchWrap.contains(e.relatedTarget))$('hits').replaceChildren()});
document.addEventListener('pointerdown',e=>{if(!searchWrap.contains(e.target))$('hits').replaceChildren()});
for(const id of ['level','metric','games','find','season','conf','minimum','surge','provider','year'])$(id).oninput=()=>{render()};
const comparisonKey='pathways.comparison',filterIds=['level','metric','games','columns'];
function savedAvailable(available){$('restoreCompare').disabled=$('clearCompare').disabled=!available}
try{savedAvailable(!!localStorage.getItem(comparisonKey))}catch{}
$('columns').onchange=render;
$('saveCompare').onclick=()=>{
  try{
    const filters=Object.fromEntries(filterIds.map(id=>[id,$(id).value]));
    localStorage.setItem(comparisonKey,JSON.stringify({ids,filters}));
    savedAvailable(true);$('saveStatus').textContent='Players and filters saved in this browser.';
  }catch{$('saveStatus').textContent='Browser storage unavailable.'}
};
$('restoreCompare').onclick=()=>{
  try{
    const saved=JSON.parse(localStorage.getItem(comparisonKey));
    saved.ids=[...new Set(saved.ids.map(pageLinks.renumbered))];
    if(saved.ids.length>3||!saved.ids.every(id=>people.has(id)))throw Error();
    for(const id of filterIds){
      const v=saved.filters[id];
      if(id==='games'?!/^\d*$/.test(v):![...$(id).options].some(o=>o.value===v))throw Error();
    }
    ids=saved.ids;
    for(const id of filterIds)$(id).value=saved.filters[id];
  }catch{$('saveStatus').textContent='Saved comparison unavailable for this release.';return}
  $('search').value='';search();render();$('saveStatus').textContent='Comparison restored.';
};
$('clearCompare').onclick=()=>{
  try{localStorage.removeItem(comparisonKey);savedAvailable(false);$('saveStatus').textContent='Saved comparison removed.'}
  catch{$('saveStatus').textContent='Browser storage unavailable.'}
};
$('reset').onclick=()=>{$('columns').value='all';ids=[127998,71877];$('search').value='';$('level').value='';$('metric').value='ppg';$('games').value=0;search();render()};
$('prev').onclick=()=>{page--;drawTable();if($('prev').disabled)focusInView($('next'))};$('next').onclick=()=>{page++;drawTable();if($('next').disabled)focusInView($('prev'))};
$('export').onclick=()=>downloadCSV(tabs[tab].textContent,...(tabs[tab].id==='nba'?nbaLab.csv():exportRows()));
function downloadCSV(name,head,rows){const csv=[head,...rows].map(r=>head.map((_,i)=>{let v=r[i]??'';if(typeof v==='string'&&/^\s*[=+@-]/.test(v))v="'"+v;return '"'+String(v).replaceAll('"','""')+'"'}).join(',')).join('\r\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv'}));a.download='SecondBreak-'+name+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)};
function exportRows(){
 if(tab===1)return [[...head,'Position','APG','AST/TO','3PA/G','FTA/G','3PA','FTA','Minutes'],rows.map(r=>[...r.slice(0,head.length),r[SC.position],r[SC.apg],r[SC.ast_to],r[SC.tpa_g],r[SC.fta_g],scoutBoard.attempts(r,'tpa_g'),scoutBoard.attempts(r,'fta_g'),r[SC.minutes]])];
 return [head,rows];
}
// Written as it is used, so it always names the page on screen. A standings address can hold search text, which stays out.
// The issue is public, so only the public demo names its own address.
$('feedback').onpointerenter=$('feedback').onfocus=$('feedback').onclick=e=>{
  const hash=location.hash.replace(/&find=[^&]*/g,'');
  const through=[['College',collegeThrough],['NBA',nbaThrough]].filter(([,day])=>day).map(([name,day])=>`${name} finals through ${day}`);
  const body=['','',`Page: ${location.origin==='https://chris-dunevant.github.io'?location.origin+location.pathname:''}${hash}`,`Data: ${through.join(', ')}`].join('\n');
  e.currentTarget.href=`https://github.com/Chris-Dunevant/Second-Break-public/issues/new?title=${encodeURIComponent('Second Break feedback')}&body=${encodeURIComponent(body)}`;
};
window.onresize=()=>{if(tab===-1||!$('loadStatus').hidden)return;if(tabs[tab].id==='nba')nbaLab.resize();else resizeChart?.(true)};
const savedStorage=[
  ['light or dark theme',['baseline.theme']],
  ['team page layouts',['baseline.layout.v1.college','baseline.layout.v1.nba']],
  ['your last league and teams',['pathways.league','pathways.homeCollege','pathways.homeNBA']],
  ['recent and favorite teams',['pathways.recent','pathways.favorites']],
  ['one player comparison',['pathways.comparison']],
  ['your Scouting shortlist and saved search',['baseline.scout.v1']],
  ['private film notes',[/^baseline\.film\.v1\.\d+:\d+:\d+$/]],
];
const savedLabels=savedStorage.filter(([,keys])=>!($('scout').hidden&&keys.includes('baseline.scout.v1'))).map(([label])=>label);
$('savedItems').textContent=`${savedLabels.slice(0,-1).join(', ')}, and ${savedLabels.at(-1)}`;
const ownsStorageKey=key=>savedStorage.some(([,keys])=>keys.some(k=>k instanceof RegExp?k.test(key):k===key));
$('clearSaved').onclick=()=>{
  const status=$('clearStatus');
  if(!confirm('Clear everything Second Break saved in this browser? Private film notes cannot be recovered.')){
    status.textContent='Nothing was cleared.';return;
  }
  try{
    for(const key of Object.keys(localStorage))if(ownsStorageKey(key))localStorage.removeItem(key);
  }catch{status.textContent='Browser storage unavailable.';return}
  // Reload so nothing still in memory is saved again.
  try{window.history.replaceState({...historyState(),cleared:true},'')}catch{}
  location.reload();
};
// Keep header DOM order aligned with CSS breakpoint rows so Tab follows visual order.
(()=>{
  const bar=document.querySelector('header .bar');
  const brand=bar?.querySelector('.brand'),nav=bar?.querySelector('nav');
  const finder=$('siteFinder'),stamp=$('stamp'),theme=$('theme');
  if(!bar||!brand||!nav||!finder||!stamp||!theme)return;
  const medium=matchMedia('(max-width:1400px)'),narrow=matchMedia('(max-width:740px)');
  let waiting=false;
  const onFocusOut=e=>{
    if(bar.contains(e.relatedTarget))return;
    waiting=false;bar.removeEventListener('focusout',onFocusOut);
    apply(false);
  };
  const apply=(defer=true)=>{
    const order=narrow.matches?[brand,stamp,theme,finder,nav]
      :medium.matches?[brand,finder,stamp,theme,nav]
      :[brand,nav,finder,stamp,theme];
    if(order.every((el,i)=>bar.children[i]===el)){
      if(waiting){waiting=false;bar.removeEventListener('focusout',onFocusOut)}
      return;
    }
    if(defer&&bar.contains(document.activeElement)){
      if(!waiting){waiting=true;bar.addEventListener('focusout',onFocusOut)}
      return;
    }
    bar.append(...order);
  };
  apply();
  medium.addEventListener('change',()=>apply());
  narrow.addEventListener('change',()=>apply());
})();
restoreView();
const clearedState=historyState();
if(clearedState?.cleared){
  const {cleared,...state}=clearedState;
  try{window.history.replaceState(state,'')}catch{}
  $('clearStatus').textContent='Saved data cleared.';$('clearStatus').focus();
}
if(homePage)siteSearch();
if(!location.hash&&homePage){
  const key=$('homeNBA').hidden?'college:'+$('homeCollege').value:'nba:'+$('homeNBA').value;
  try{window.history.replaceState(historyState(),'',location.href.split('#')[0]+'#team='+key)}catch{}
}