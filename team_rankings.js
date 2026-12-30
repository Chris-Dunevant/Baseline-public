// Averages of equal totals can differ in the last binary digits. This removes that noise so true ties match.
const exact=v=>Number.isFinite(v)?Math.round(v*1e9)/1e9:v;
// Equal values share a competition rank and a midrank percentile.
function rankPlaces(values,lower){
  const sorted=values.filter(Number.isFinite).sort((a,b)=>lower?a-b:b-a),places=new Map(),n=sorted.length;
  for(let i=0,j;i<n;i=j){
    j=i+1;while(j<n&&sorted[j]===sorted[i])j++;
    places.set(sorted[i],{rank:i+1,of:n,percentile:n===1?50:Math.round(100-50*(i+j-1)/(n-1))});
  }
  return places;
}
// Every team rank on the site comes from this field, using unrounded values.
function teamField({pro,year,schools,clubs,peers,conferences,games}){
  const finite=Number.isFinite,finals=pro?release.nbaThrough:release.collegeThrough;
  const ratings=pro?release.ratingsThrough||finals:finals;
  const metrics=[
    ['Win %','Wins / games played',finals],
    ['Net rating',`Point differential / 100 possessions${pro?'':' · raw, not adjusted for schedule'}`,ratings],
    ['Offense','Points / 100 possessions',ratings],
    ['Defense','Points allowed / 100 possessions · lowest first',ratings,true],
    ['Pace',`Possessions / ${pro?48:40} minutes · fastest first`,ratings],
    ['Avg. margin','Point differential / game',finals]
  ].map(([label,definition,through,lower])=>({label,definition,through,lower}));
  function team(id,name,conference,games,wins,values,extra){
    const win=games>0&&finite(wins)?100*wins/games:null;
    return {id:String(id),name,conference,games,wins,record:win==null?games===0?'0–0':'—':`${wins}–${games-wins}`,values:[win,...values].map(exact),...extra};
  }
  let teams;
  if(pro){
    const sides=new Map(clubs.map(t=>[t.team,[]]));
    for(const g of games)if(finite(g[5])&&finite(g[6]))sides.get(g[1])?.push(g);
    teams=clubs.map(t=>{
      const conference=nbaConference(t.team,year),all=sides.get(t.team).sort((a,b)=>b[2].localeCompare(a[2])||b[0].localeCompare(a[0]));
      const complete=all.length>0&&all.length===t.games,sum=i=>all.reduce((n,g)=>n+g[i],0)/all.length;
      const tally=list=>[list.filter(g=>g[5]>g[6]).length,list.filter(g=>g[5]<g[6]).length];
      return team(t.team,t.name,conference,t.games,t.wins,[t.net_rating,t.off_rating,t.def_rating,t.pace,complete?sum(5)-sum(6):null],
        {scored:complete?sum(5):null,allowed:complete?sum(6):null,conf:tally(all.filter(g=>nbaConference(g[3],year)===conference)),last:tally(all.slice(0,10))});
    });
  }else{
    const home=new Map(Object.entries(conferences||{}).flatMap(([name,ids])=>ids.map(id=>[id,name])));
    teams=schools.map(([id,name])=>{
      const [gp,w,o,d,pace,margin,scored,cw=0,cl=0,lw=0,ln=0,published]=peers?.[id]||[];
      return team(id,name,home.get(id),gp,w,[finite(o)&&finite(d)?o-d:null,o,d,pace,margin],{scored,allowed:finite(scored)&&finite(margin)?scored-margin:null,conf:[cw,cl],last:[lw,ln-lw],published});
    });
  }
  metrics.forEach((m,index)=>{
    const places=rankPlaces(teams.map(t=>t.values[index]),m.lower);
    m.rank=v=>places.get(v);
  });
  return {pro,metrics,teams};
}
function conferenceRank(field,team,index){
  if(!team.conference)return;
  const members=field.teams.filter(t=>t.conference===team.conference);
  return rankPlaces(members.map(t=>t.values[index]),field.metrics[index].lower).get(team.values[index]);
}
// Each statistic links to the league and conference tables sorted by it.
function teamRankings({strip,pro,selected,field}){
  const league=pro?'nba':'college',team=field.teams.find(t=>t.id===selected);
  const keys=['win','net','off','def','pace','margin'],returning=teamRankings.returnFocus;
  delete teamRankings.returnFocus;
  field.metrics.forEach(({label,rank},index)=>{
    const overall=rank(team.values[index]),local=conferenceRank(field,team,index);
    function link(slug,text,where){
      const el=add(strip.children[index],'a',text),key=`${league}:${selected}:${index}:${slug}`;
      el.className='teamRank';el.href=`#standings=${league}:${slug}&sort=${keys[index]}&page=team`;
      el.setAttribute('aria-label',`${label}: ${text}, open ${where}`);
      el.onclick=()=>{teamRankings.returnFocus=key};
      if(returning===key)requestAnimationFrame(()=>el.focus());
    }
    link('all',overall?`#${overall.rank} of ${overall.of}`:'Unranked',pro?'NBA rankings':'national rankings');
    if(local)link(standingsSlug(team.conference),`#${local.rank} of ${local.of} in conf.`,team.conference+' standings');
  });
}
// Adds the league or conference choice to the comparison table. The returned function writes the ranks, notes and CSV.
// The choice lasts while browsing. Like the opponent, it is not part of a link.
function peerGroup(label,field,redraw){
  // Teams still to play have no figures, so they are not part of any group.
  const {pro}=field,all=field.teams.filter(t=>t.games>0),everyone=pro?'NBA':data.home.collegeLabel||'NCAA Division I';
  const teamsIn=n=>`${n} ${n===1?'team':'teams'}${all.length<field.teams.length?' with a game':''}`;
  const bar=document.createElement('div');bar.className='row';label.before(bar);bar.append(label);
  const select=add(add(bar,'label','Rank within'),'select');select.id='peerGroup';
  add(select,'option',`${everyone} · ${teamsIn(all.length)}`).value='league';
  add(select,'option','Own conference').value='conference';
  select.value=peerGroup.choice||'league';
  select.onchange=()=>{peerGroup.choice=select.value;redraw()};
  const csv=add(bar,'button','CSV'),small=add(bar,'p'),note=add(bar,'p');
  csv.id='peerCSV';small.id='peerSmall';small.setAttribute('role','status');
  return (table,teams)=>{
    const own=select.value==='conference',size=t=>own?all.filter(o=>o.conference===t.conference).length:all.length,rows=[];
    teams.forEach((t,column)=>{
      const listed=!own||t.conference;
      if(own)add(table.tHead.rows[0].cells[column+1],'small',listed?`${t.conference} · ${teamsIn(size(t))}`:'No conference listed');
      field.metrics.slice(0,5).forEach(({label,rank,through},i)=>{
        const v=t.values[i],cell=table.tBodies[0].rows[i].cells[column+1],overall=rank(v),local=conferenceRank(field,t,i);
        const [place,other]=own?[local,overall]:[overall,local];
        if(place)add(cell,'small',`#${place.rank}/${place.of} · P${place.percentile}`);
        else if(overall)add(cell,'small','—');
        if(other)add(cell,'small',`#${other.rank}/${other.of} ${own?pro?'in the NBA':'nationally':'in conference'}`);
        rows.push([seasonLabel(data.home.year),t.id,t.name,label,v,own?t.conference:everyone,listed?size(t):null,place?.rank,place?.of,place?.percentile,through]);
      });
    });
    // Below ten teams, one place moves a percentile by more than ten points.
    const few=own?teams.filter(t=>t.conference&&size(t)>1&&size(t)<10):[];
    small.textContent=[...new Set(few.map(t=>`Small group: ${t.conference} has ${size(t)} teams, so one place moves a percentile about ${Math.round(100/Math.max(1,size(t)-1))} points.`))].join(' ');
    note.textContent=`Rank / teams with data · P = percentile ${own?'in the team’s own conference':'in '+everyone}, ties averaged. Lower defense ranks higher. Pace ranks speed, not quality. Ratings per 100 possessions; pace per ${pro?48:40} minutes. Ratings through ${field.metrics[1].through}.`;
    table.after(small,note);
    csv.onclick=()=>downloadCSV(`${teams[0].name}-comparison-${own?'conference':'league'}-${data.home.year}`,
      ['Season','Team ID','Team','Metric','Value','Group','Teams in group','Rank','Teams with data','Percentile','Through'],rows);
  };
}
