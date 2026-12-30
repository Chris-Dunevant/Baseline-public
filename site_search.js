function siteSearch(){
  const input=$('siteSearch'), hits=$('siteHits'), status=$('siteStatus');
  const fold=s=>s.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  let active=0, results=[], revision=0;
  const teams=[];
  const leagues=[['college','homeCollege','College'],['nba','homeNBA','NBA']];
  for(const [league,select] of leagues){
    for(const option of $(select).options){
      const name=option.text, key=league+':'+option.value;
      const initials=name.split(/\s+/).map(w=>w[0]).join('');
      teams.push({name,key,detail:league==='nba'?'NBA · '+option.value:'College',
        terms:[name,initials,option.value,key==='college:153'?'UNC':''].map(fold)});
    }
  }
  function close(){
    revision++;hits.hidden=true;hits.replaceChildren();status.textContent='';results=[];
    input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');
  }
  function highlight(i){
    active=i;
    for(const [n,el] of [...hits.children].entries())el.setAttribute('aria-selected',n===i);
    if(hits.children[i]){
      input.setAttribute('aria-activedescendant',hits.children[i].id);
      hits.children[i].scrollIntoView({block:'nearest'});
    }
  }
  function draw(items){
    hits.replaceChildren();results=items;
    items.forEach((item,i)=>{
      const el=add(hits,'div');el.id='siteHit'+i;el.setAttribute('role','option');
      const name=add(el,'strong');
      if(item.key&&!item.league){
        const link=add(name,'a',item.name);link.href='#team='+item.key;link.tabIndex=-1;
      }else name.textContent=item.name;
      add(el,'small',item.detail);
      el.onclick=e=>{
        if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
        e.preventDefault();choose(item);
      };
    });
    hits.hidden=!items.length;input.setAttribute('aria-expanded',!!items.length);
    status.textContent=items.length?`${items.length} results`:'No matches';highlight(0);
  }
  const byKey=new Map(teams.map(t=>[t.key,t]));
  function layoutResults(){
    const items=[];
    for(const [league,select,label] of leagues){
      const key=league+':'+$(select).value;
      for(const name of savedTeamLayouts(league).layouts.keys()){
        items.push({name,key,league,detail:`Saved layout · ${label} · ${byKey.get(key).name}`,terms:[fold(name)]});
      }
    }
    return items;
  }
  let players,conferences;
  function indexDirectory(){
    const {groups,schools,players:rows}=bundles.directory;
    for(const [id,label] of schools)byKey.get('college:'+id)?.terms.push(fold(label));
    conferences=Object.keys(groups).map(name=>({name,detail:'Conference',group:groups[name],
      terms:[fold(name),fold(name.split(/[- ]+/).map(w=>w[0]).join('')),name==='Southeastern Conference'?'sec':'']}));
    players=rows.map(([id,name,year,level,team,then])=>({id,name,terms:then?[fold(name),fold(then)]:[fold(name)],
      detail:`${then?`also ${then} · `:''}${level} · ${team} · ${seasonLabel(year)} · #${id}`}));
  }
  function conference({name,group}){
    const box=$('conferenceView');box.replaceChildren();
    const top=add(box,'div');top.className='row';
    add(top,'h2',name).id='conferenceTitle';
    add(top,'button','Close ×').onclick=()=>box.close();
    const select=add(add(box,'label','Season '),'select');select.id='conferenceSeason';
    for(const year of Object.keys(group).sort().reverse())add(select,'option',seasonLabel(+year)).value=year;
    const link=add(top,'a','Standings');link.onclick=()=>box.close();
    const summary=add(box,'p'),list=add(box,'ul');
    select.onchange=()=>{
      const season=+select.value;
      link.hidden=season===data.home.year?!data.home.conferences?.[name]:!standingsSeasons('college').includes(season);
      link.href=standingsHash({league:'college',slug:standingsSlug(name),season,page:1});
      const members=group[select.value].map(i=>bundles.directory.schools[i]).sort((a,b)=>a[1].localeCompare(b[1]));
      summary.textContent=`${members.length} recorded affiliations · links open current dashboards`;
      list.replaceChildren();
      for(const [id,label] of members){
        const li=add(list,'li'),key='college:'+id;
        if(!byKey.has(key)){li.textContent=label;continue}
        const a=add(li,'a',label);a.href='#team='+key;a.onclick=()=>box.close();
      }
    };
    select.onchange();showDialog(box);
  }
  function retry(message,action){
    status.textContent=message+' ';add(status,'button','Retry').onclick=()=>{input.focus();action()};
  }
  async function choose(item){
    if(item.group){close();conference(item);return}
    if(item.id!=null){
      close();const token=revision;status.textContent='Opening career…';
      try{
        if(!bundles.careers)await fetchBundle('careers');
        if(token!==revision)return;
        indexCareers();close();profile(item.id);
      }catch{if(token===revision)retry('Career unavailable.',()=>choose(item))}
      return;
    }
    if(item.league){
      const saved=savedTeamLayouts(item.league);
      if(!saved.layouts.has(item.name)){close();status.textContent='Layout no longer available.';return}
      try{saved.write(item.name)}catch{close();status.textContent='Cannot select layout. Storage unavailable.';return}
    }
    close();input.value='';input.blur();
    if(item.league&&location.hash==='#team='+item.key){$('home').click();return}
    try{history.replaceState({...historyState(),fromSearch:true},'')}catch{}
    location.hash='team='+item.key;
  }
  async function search(){
    close();const q=fold(input.value);if(!q)return;
    const rank=t=>Math.min(...t.terms.map(s=>s===q?0:s.startsWith(q)?1:s.includes(q)?2:3));
    const matches=items=>items.filter(t=>rank(t)<3).sort((a,b)=>rank(a)-rank(b)).slice(0,6);
    const layouts=matches(layoutResults());
    if(q.length<2||!players)draw([...matches(teams),...layouts].sort((a,b)=>rank(a)-rank(b)));
    if(q.length<2)return;
    const token=revision;
    if(!players){
      if(!results.length)status.textContent='Loading directory…';
      try{
        if(!bundles.directory)await fetchBundle('directory');
        if(token!==revision)return;
        indexDirectory();
      }catch{
        if(token===revision){
          delete bundles.directory;
          retry('Directory unavailable.',search);
        }
        return;
      }
    }
    const exact=[],prefix=[],other=[];
    for(const player of players){
      const place=rank(player);
      if(place===0)exact.push(player);
      else if(place===1&&prefix.length<8)prefix.push(player);
      else if(place<3&&other.length<8)other.push(player);
    }
    draw([...matches(teams),...layouts,...matches(conferences),...exact,...[...prefix,...other].slice(0,8)].sort((a,b)=>rank(a)-rank(b)));
  }
  input.oninput=search;
  input.onkeydown=e=>{
    if(e.isComposing)return;
    if(e.key==='Escape'){close();input.value='';return}
    if(!results.length)return;
    if(e.key==='Enter'){e.preventDefault();choose(results[active])}
    if(['ArrowDown','ArrowUp'].includes(e.key)){
      e.preventDefault();highlight((active+(e.key==='ArrowDown'?1:-1)+results.length)%results.length);
    }
  };
  document.addEventListener('keydown',e=>{
    if(e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.closest('input,textarea,select,[contenteditable],dialog')){
      e.preventDefault();input.focus();input.select();
    }
  });
  hits.onmousedown=e=>e.preventDefault();
  document.addEventListener('pointerdown',e=>{if(!e.target.closest('#siteFinder'))close()});
  input.onblur=()=>setTimeout(()=>{if(!$('siteFinder').contains(document.activeElement))close()},150);
  addEventListener('popstate',e=>{close();if(e.state?.fromSearch)input.focus()});
}
