// Team-scoped game evidence. Keep provider IDs separate from career IDs.
const gameBoxes=(()=>{
  const fields='id name seconds pts reb ast stl blk tov fgm fga tpm tpa ftm fta pm orb drb pf starter dnp'.split(' ');
  const labels={seconds:'MIN',pts:'PTS',reb:'REB',ast:'AST',stl:'STL',blk:'BLK',tov:'TO',fgm:'FGM',fga:'FGA',tpm:'3PM',tpa:'3PA',ftm:'FTM',fta:'FTA',pm:'+/-',orb:'OREB',drb:'DREB',pf:'PF',fg:'FG%',three:'3P%',ft:'FT%',ts:'TS%',usage:'Est USG%',assist:'Est AST%'};
  const columns='seconds pts fgm fga fg tpm tpa three ftm fta ft orb drb reb ast stl blk tov pf pm ts usage assist'.split(' ');
  const known=Number.isFinite;
  const pct=(n,d)=>known(n)&&known(d)&&d>0?100*n/d:null;
  const sum=(rows,k)=>rows.length&&rows.every(p=>known(p[k]))?rows.reduce((s,p)=>s+p[k],0):null;
  const load=p=>[p.fga,p.fta,p.tov].every(known)?p.fga+.44*p.fta+p.tov:null;
  function shooting(p){
    p.fg=pct(p.fgm,p.fga);p.three=pct(p.tpm,p.tpa);p.ft=pct(p.ftm,p.fta);
    p.ts=pct(p.pts,known(p.fga)&&known(p.fta)?2*(p.fga+.44*p.fta):null);
  }
  function format(key,v){
    if(!known(v))return '—';
    if(key==='seconds')return `${Math.floor(v/60)}:${String(v%60).padStart(2,'0')}`;
    if(labels[key].endsWith('%'))return v.toFixed(1)+'%';
    return (key==='pm'&&v>0?'+':'')+v;
  }
  function prepare(raw,other,regulation){
    const players=raw.players.map(row=>Object.fromEntries(fields.map((k,i)=>[k,row[i]])));
    const played=players.filter(p=>!p.dnp);
    // The bulk college feed stores paint points as text.
    const paint=raw.totals?.paint,given={...raw.totals,paint:paint==null?null:Number(paint)};
    const totals={pts:raw.pts,pm:raw.pts-other.pts,paint:given.paint};
    const gaps=[];
    for(const key of fields.slice(2,19)){
      if(key==='pm')continue;
      const reported=key==='pts'?raw.pts:given[key],logged=sum(played,key);
      if(known(reported)&&known(logged)&&reported!==logged)gaps.push(`${labels[key]} ${reported} vs ${logged}`);
      totals[key]=reported??logged;
    }
    const checked=played.length>=5&&sum(played,'pts')===raw.pts;
    if(!checked)for(const k of Object.keys(totals))if(!['pts','pm'].includes(k)&&!known(given[k]))totals[k]=null;
    shooting(totals);
    const teamLoad=load(totals);
    const minutes=totals.seconds/300;
    const ot=Math.max(0,Math.round((minutes-regulation)/5));
    const validTime=known(totals.seconds)&&Math.abs(minutes-regulation-ot*5)<=.5;
    for(const p of played){
      shooting(p);
      if(!checked||!validTime||!(p.seconds>0))continue;
      const fraction=5*p.seconds/totals.seconds;
      p.usage=pct(load(p),teamLoad==null?null:teamLoad*fraction);
      p.assist=pct(p.ast,known(totals.fgm)&&known(p.fgm)?totals.fgm*fraction-p.fgm:null);
      for(const k of ['usage','assist'])if(p[k]>100||p[k]<0)p[k]=null;
    }
    return {...raw,players,played,totals,gaps,checked,validTime,ot};
  }
  function college(boxes){
    return new Map(Object.entries(boxes||{}).map(([gid,pair])=>[gid,pair.map((s,i)=>prepare(s,pair[1-i],40))]));
  }
  function nba(d,index,code,clubs,byId){
    const names=new Map(clubs.map(t=>[t.team,t.name]));
    const boxes=new Map();
    for(const [gid,,,opp] of index.byTeam.get(code)||[]){
      const pair=[code,opp].map(id=>{
        const key=`${gid}:${id}`,game=index.games.get(key);
        if(!game)return null;
        const players=(index.sides.get(key)||[]).map(r=>{
          const extra=d.extras?.[`${key}:${r[2]}`]||[null,null,null,null];
          return [r[2],byId.get(r[2])?.name||`NBA #${r[2]}`,...r.slice(3,17),...extra,false];
        });
        const context=d.context?.[key];
        return {id,name:names.get(id)||id,venue:game[4]?'home':'away',phase:'Regular season',pts:game[5],players,
          pregame:context?.pregame,periods:context?.periods,totals:{paint:context?.paint}};
      });
      if(pair.every(Boolean))boxes.set(gid,pair.map((s,i)=>prepare(s,pair[1-i],48)));
    }
    return boxes;
  }
  function show(box,pair,{gid,day,league,year,player,team}){
    if(!pair){add(box,'p','Team score only · No matching box score available.');return}
    const exported=[];
    const info=add(box,'div');info.className='boxBar';
    team(add(info,'small',`${pair[0].phase||'Phase unavailable'} · ${pair[0].venue||'Venue unavailable'} for `),pair[0]);
    const csv=add(info,'button','Box score CSV');csv.id='boxDownload';
    for(const side of pair){
      const {players,played,totals,checked,gaps}=side;
      const n=league==='nba'?4:2;
      const periods=side.periods?.map((v,i)=>`${i<n?(n===4?'Q':'H')+(i+1):'OT'+(i+1-n)} ${v}`).join(' · ');
      const summary=add(box,'p');team(summary,side);
      summary.append(` · ${periods||'Period scores unavailable'} · Paint ${fmt(totals.paint)}`);
      const region=add(box,'div');region.className='boxScroll';region.tabIndex=0;
      region.setAttribute('role','region');region.setAttribute('aria-label',`${side.name} box score · scroll for more statistics`);
      const table=add(region,'table'),caption=add(table,'caption');
      team(caption,side);caption.append(` · ${side.pts}`);
      const head=table.createTHead().insertRow();
      for(const name of ['Player','Role',...columns.map(k=>labels[k])])add(head,'th',name).scope='col';
      function line(section,p,role){
        const row=section.insertRow(),name=add(row,'th');name.scope='row';
        if(p===totals)name.textContent='Team';else player(name,p,side);
        add(row,'td',role);
        const vals=columns.map(key=>{
          const value=p.dnp?null:p[key];
          const cell=add(row,'td',format(key,value));cell.dataset.stat=key;
          return known(value)?value:null;
        });
        exported.push([league,year,gid,day,side.phase,side.venue,side.id,side.name,p.id,p.name,role,...vals,p.paint,p===totals?periods:null,checked?'Points matched':played.length?'Partial':'Team score only',gaps.join('; ')]);
      }
      const body=table.createTBody();
      const role=p=>p.dnp?'DNP':p.starter===true?'Starter':p.starter===false?'Bench':'Unknown';
      const order={Starter:0,Bench:1,Unknown:2,DNP:3};
      for(const p of [...players].sort((a,b)=>order[role(a)]-order[role(b)]||b.seconds-a.seconds))line(body,p,role(p));
      line(table.createTFoot(),totals,'Total');
      const note=add(box,'small',!played.length?'Team score only · No played rows.':checked?'Player points match the final.':'Partial coverage · Player points or appearances do not reconcile.');
      if(gaps.length)note.append(` Reported vs logged: ${gaps.join(' · ')}.`);
      if(played.length&&known(totals.seconds)){
        if(!side.validTime)note.append(' Check minutes: logged time differs from a full game.');
        else if(side.ot)note.append(` Minutes consistent with ${side.ot} OT.`);
      }
    }
    add(box,'p',`Source: ${league==='nba'?'NBA Stats and ESPN':'hoopR and ESPN'}. Totals use reported team figures where available, otherwise sums of logged players when points reconcile. Player +/− is the scoring margin while on the floor. Team +/− is final margin from that team’s perspective. — means unavailable, not zero.`);
    add(box,'small','TS% uses 2 × (FGA + 0.44 × FTA). USG% estimates the share of shooting trips and turnovers; AST% estimates the share of teammates’ made shots assisted. Both use team minutes; incomplete time or estimates outside 0–100% are withheld. CSV time is in seconds.');
    const csvNames={seconds:'Seconds',pm:'Plus/minus'};
    csv.onclick=()=>downloadCSV(`Game-${league}-${gid}`,['League','Season end','Game ID','Date','Phase','Venue','Team ID','Team','Source player ID','Player','Role',...columns.map(k=>csvNames[k]||labels[k]),'Paint points','Periods','Coverage','Reported vs logged'],exported);
  }
  function highlights(p){
    return [['ast',3],['reb',4],['stl',0],['blk',0]].filter(([k,n])=>known(p[k])&&p[k]>n)
      .map(([k])=>`${p[k]} ${labels[k]}`).join(' · ');
  }
  function leaders(parent,side,player){
    const rows=side.played.filter(p=>known(p.pts)).sort((a,b)=>b.pts-a.pts||b.seconds-a.seconds||a.id-b.id).slice(0,2);
    if(!rows.length){add(parent,'small','No logged scorers');return}
    const band=add(parent,'div');band.className='gameStars';
    if(!side.checked)add(band,'small','Incomplete scoring · logged leaders only');
    for(const p of rows){
      const tile=add(band,'div');tile.className='gameStar';
      player(add(tile,'div'),p,side);
      add(tile,'strong',`${p.pts} PTS · ${format('seconds',p.seconds)} MIN`);
      const extra=highlights(p);
      if(extra)add(tile,'span',extra);
      add(tile,'span',`FG ${fmt(p.fgm)}/${fmt(p.fga)} · 3P ${fmt(p.tpm)}/${fmt(p.tpa)} · FT ${fmt(p.ftm)}/${fmt(p.fta)}`);
      add(tile,'span',`TS ${format('ts',p.ts)} · +/− ${format('pm',p.pm)} · Team +/− ${format('pm',side.totals.pm)}`);
      add(tile,'span',`Est. USG% ${format('usage',p.usage)} · AST% ${format('assist',p.assist)}`);
    }
  }
  // Same estimate as team_context in sql/scout.sql: average both sides of FGA + 0.475 × FTA + TO − OREB.
  function possessions(pair){
    const [a,b]=pair.map(({totals:t})=>[t.fga,t.fta,t.tov,t.orb].every(known)?t.fga+.475*t.fta+t.tov-t.orb:null);
    return known(a)&&known(b)&&a+b>0?(a+b)/2:null;
  }
  // NBA Stats counts possessions; box scores only estimate them. Scale so the season equals its published ratings,
  // which cover every game: one game without an estimate would skew the scale, so then there is none.
  function ratingScale(rows,boxes,published,through){
    const rated=rows.filter(r=>r[0]<=through),estimates=rated.map(r=>boxes.get(r[6])).filter(Boolean).map(possessions).filter(known);
    const mean=values=>values.reduce((s,v)=>s+v,0)/values.length;
    return published.map((rating,i)=>known(rating)&&estimates.length&&estimates.length===rated.length?rating*mean(estimates)/(100*mean(rated.map(r=>r[2+i]))):null);
  }
  // A player missing from the box counts as zero only when the logged points and minutes are complete.
  function minutes(side,id){
    const p=side.players.find(p=>p.id===id);
    if(p)return p.dnp?0:known(p.seconds)?p.seconds/60:null;
    return side.checked&&side.validTime?0:null;
  }
  function bench(side){
    const starters=side.played.filter(p=>p.starter===true),others=side.played.filter(p=>p.starter===false);
    if(!side.checked||!side.validTime||starters.length!==5||others.length!==side.played.length-5)return null;
    return others.reduce((s,p)=>s+p.seconds,0)/60;
  }
  // Label, one game's [amount, divisor] and unit. A window divides summed amounts by summed divisors.
  // The four factors come first: shooting, turnovers, offensive rebounds and free throws.
  function measures([off,def]){
    const per100=(k,side,key)=>pair=>[known(k)&&known(pair[side].totals[key])?100*k*pair[side].totals[key]:null,possessions(pair)];
    const share=(side,n,d)=>pair=>[known(pair[side].totals[n])?100*pair[side].totals[n]:null,pair[side].totals[d]];
    const each=(side,key)=>pair=>[pair[side].totals[key],1];
    const efg=side=>pair=>{const t=pair[side].totals;return [known(t.fgm)&&known(t.tpm)?100*(t.fgm+.5*t.tpm):null,t.fga]};
    const boards=side=>pair=>{const own=pair[side].totals.orb,theirs=pair[1-side].totals.drb;return known(own)&&known(theirs)?[100*own,own+theirs]:[null,null]};
    return [['Est. offense',per100(off,0,'pts')],['Est. defense',per100(def,1,'pts')],
      ['eFG%',efg(0),'%'],['Est. TO rate',per100(off,0,'tov')],['OREB%',boards(0),'%'],['FT rate',share(0,'fta','fga')],
      ['Opp win %',pair=>[known(pair[1].pregame)?100*pair[1].pregame:null,1],'%'],
      ['Opp eFG%',efg(1),'%'],['Est. opp TO rate',per100(def,1,'tov')],['Opp OREB%',boards(1),'%'],['Opp FT rate',share(1,'fta','fga')],
      ['FG%',share(0,'fgm','fga'),'%'],['Opp FG%',share(1,'fgm','fga'),'%'],
      ['3PA share',share(0,'tpa','fga'),'%'],['Opp 3PA share',share(1,'tpa','fga'),'%'],
      ['3PM',each(0,'tpm')],['3PA',each(0,'tpa')],['Opp 3PM',each(1,'tpm')],['Opp 3PA',each(1,'tpa')],
      ['Paint',each(0,'paint')],['Opp paint',each(1,'paint')]];
  }
  function pool(games,part){
    const parts=games.map(g=>g&&part(g)).filter(p=>p?.every(known)),total=i=>parts.reduce((s,p)=>s+p[i],0);
    return {n:parts.length,value:parts.length===games.length&&total(1)>0?total(0)/total(1):null};
  }
  function rotation(games){
    const seen=new Map(games.flatMap(g=>g?g[0].players.map(p=>[p.id,p]):[]));
    const logged=g=>g&&[...seen.keys()].every(id=>known(minutes(g[0],id)));
    if(!games.every(logged))return {gaps:[games.slice(0,5),games.slice(5)].map(w=>w.filter(logged).length)};
    return {players:[...seen.values()].map(p=>{
      const part=pair=>[minutes(pair[0],p.id),1];
      return {p,part,moved:Math.abs(pool(games.slice(0,5),part).value-pool(games.slice(5),part).value)};
    }).filter(r=>r.moved>=.05).sort((a,b)=>b.moved-a.moved||a.p.id-b.p.id).slice(0,3)};
  }
  function change(parent,rows,boxes,{scale,nba,player,jump}){
    const games=Array.from({length:10},(_,i)=>boxes.get(rows[i]?.[6]));
    const table=add(parent,'table');table.id='changeTable';table.setAttribute('aria-labelledby','whatChanged');
    const head=table.createTHead().insertRow();add(head,'th','Measure').scope='col';
    const day=r=>`${+r[0].slice(5,7)}/${+r[0].slice(8)}`;
    [rows.slice(0,5),rows.slice(5)].forEach((five,i)=>{
      const th=add(head,'th'),name=i?'Prior 5':'Last 5';th.scope='col';
      if(!five.length){th.textContent=name;return}
      const button=add(th,'button',name);button.onclick=()=>jump(i);
      add(button,'small',` ${day(five.at(-1))}–${day(five[0])}`);
    });
    add(head,'th','Change').scope='col';
    const main=table.createTBody(),roles=table.createTBody(),more=table.createTBody(),absent=[];
    const withheld=scale.includes(null);
    let gap=false;
    roles.id='changeMinutes';more.id='changeMore';more.hidden=true;
    function row(body,label,part,unit=''){
      const windows=[games.slice(0,5),games.slice(5)].map(w=>pool(w,part));
      if(windows.every(w=>!w.n)){if(!withheld||!label.startsWith('Est.'))absent.push(label);return}
      const tr=body.insertRow(),name=add(tr,'th',label);name.scope='row';
      for(const {n,value} of windows){
        if(n<5)gap=true;
        add(tr,'td',known(value)?value.toFixed(1)+unit:n<5?`— ${n}/5`:'—');
      }
      const [a,b]=windows.map(w=>w.value),delta=known(a)&&known(b)?+(a-b).toFixed(1):null;
      add(tr,'td',delta==null?'—':`${delta>0?'+':''}${delta.toFixed(1)}${unit?' pp':''}`);
      return name;
    }
    const group=(body,text)=>{const th=add(body.insertRow(0),'th',text);th.colSpan=4;th.scope='rowgroup'};
    measures(scale).forEach(([label,part,unit],i)=>row(i<7?main:more,label,part,unit));
    if(more.rows.length)group(more,'More numbers · threes and paint per game');
    if(rows.length===10){
      group(roles,'Minutes per team game · largest changes');
      const {players,gaps}=rotation(games);
      if(gaps){
        const tr=roles.insertRow();add(tr,'th','Player minutes').scope='row';gap=true;
        for(const n of gaps)add(tr,'td',n<5?`— ${n}/5`:'5/5');
        add(tr,'td','—');
      }else for(const {p,part} of players)player(row(roles,'',part),p,games[0][0]);
      row(roles,'Bench',pair=>[bench(pair[0]),1]);
    }
    const note=add(parent,'small',withheld?'Estimated rates are withheld: a game this season lacks the box data needed to scale them.':'Est. = per 100 estimated possessions.'),detail=add(parent,'small',
      `Possessions are estimated from box scores${nba?' and scaled to match the published season ratings. NBA turnovers exclude team turnovers':''}. `+
      'eFG% is (FGM + 0.5 × 3PM) ÷ FGA. OREB% is OREB ÷ (OREB + opponent DREB). FT rate is FTA per 100 FGA. 3PA share is 3PA ÷ FGA. Opp win % averages opponents’ records before each game. pp = percentage points. Changes use unrounded values.'+
      (rows.length===10?' The typical range describes past regular seasons and does not adjust for opponents.':''));
    note.id='changeNote';detail.id='changeDetail';detail.hidden=more.rows.length>0;
    if(rows.length===10)note.append(' Minutes count missed games as zero.');
    if(gap)note.append(' 4/5 means four of the five games have the data.');
    if(absent.length)note.append(` Not recorded in either window: ${absent.join(', ')}.`);
    const tools=add(parent,'div');tools.className='row';
    if(more.rows.length){
      const toggle=add(tools,'button','More & definitions');toggle.id='changeToggle';
      toggle.setAttribute('aria-controls','changeMore changeDetail');toggle.setAttribute('aria-expanded',false);
      toggle.onclick=()=>{more.hidden=detail.hidden=!more.hidden;toggle.setAttribute('aria-expanded',!more.hidden)};
    }
    return tools;
  }
  function workload(parent,boxes,gp){
    const complete=[...boxes.values()].map(pair=>pair[0]).filter(s=>s.checked);
    const keys=['pts','reb','ast','tpa'];
    const totals=keys.map(k=>sum(complete.map(s=>s.totals),k));
    const observed=new Map();
    for(const side of complete)for(const p of side.played){
      if(!observed.has(p.id))observed.set(p.id,[]);
      observed.get(p.id).push(p);
    }
    add(parent,'small',`Share of team totals · ${complete.length}/${gp} finals with matching player points, including games missed. Team rebounds may include uncredited boards.`);
    return (el,id)=>{
      const rows=observed.get(id)||[];
      const values=keys.map((k,i)=>{
        const share=pct(sum(rows,k),totals[i]);
        return `${labels[k]} ${known(share)?share.toFixed(1)+'%':'—'}`;
      });
      add(el,'small',values.join(' · ')).className='workShares';
    };
  }
  return {college,nba,show,format,leaders,highlights,measures,pool,minutes,ratingScale,change,workload};
})();
