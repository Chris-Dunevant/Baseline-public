function transferList(activeView){
  const existing=$('transferList');
  if(existing){existing.hidden=!activeView;if(activeView)existing.restore();return}
  if(!activeView)return;
  const panel=add($('pathways'),'details');
  panel.className='panel';panel.id='transferList';
  add(panel,'summary','Explore individual transfers');
  const filters=add(panel,'section');filters.className='filters';
  function control(label,id,tag='select'){
    const el=add(add(filters,'label',label),tag);el.id='transfer'+id;return el;
  }
  const year=control('Origin season','Year'),school=control('School','School'),side=control('Direction','Side');
  for(const [y] of data.moves[1])year.add(new Option(seasonLabel(y),y));
  for(const [key,label] of [['either','Either'],['from','From'],['to','To']])side.add(new Option(label,key));
  const min=control('Min PPG change','Min','input');min.type='number';min.step='any';
  const csv=add(filters,'button','Transfers CSV');csv.id='transferCSV';
  const status=add(panel,'p');status.role='status';
  const box=add(panel,'div');box.id='transferRows';box.className='scroller';
  const labels=['Player','From','To','GP before','GP after','PPG before','PPG after','PPG Δ','RPG Δ','APG Δ','MPG before','MPG after','Comparison'];
  let index=8,direction=-1,records,filtered,requested='';
  function address(loaded=false){
    if(panel.hidden||tabs[tab]!==$('transfers'))return;
    [index,direction,requested]=pageLinks.transfers(panel,labels,index,direction,requested,loaded);
  }
  panel.address=address;
  panel.restore=()=>{
    const open=panel.open;
    address();
    if(open&&panel.open)load();
  };
  const key=()=>`moves-${year.value}`;
  async function load(){
    if(!panel.open||panel.hidden){address();return}
    const selected=key();
    records=null;csv.disabled=$('copyLink').hidden=true;box.replaceChildren();status.textContent='Loading transfers…';
    try{if(!bundles[selected])await fetchBundle(selected)}catch{
      if(selected!==key())return;
      status.textContent='Transfers didn’t load. ';
      add(status,'button','Retry').onclick=load;return;
    }
    if(selected!==key()||!panel.open||panel.hidden)return;
    records=bundles[selected];
    school.replaceChildren(new Option('All schools',''));
    const names=new Set(records.flatMap(r=>[r[2],r[3]]));
    // A known school with no moves this season stays chosen, so the next season can show it.
    if(Object.hasOwn(data.collegeIds||{},requested))names.add(requested);
    for(const name of [...names].sort((a,b)=>a.localeCompare(b)))school.add(new Option(name,name));
    if(names.has(requested))school.value=requested;
    draw();
  }
  function draw(){
    if(!records)return;
    address(true);
    filtered=records.filter(r=>(!school.value||side.value!=='to'&&school.value===r[2]||side.value!=='from'&&school.value===r[3])&&
      (!min.value||r[8]>=+min.value));
    filtered.sort((a,b)=>{
      const x=a[index],y=b[index];
      if(x==null||y==null)return Number(x==null)-Number(y==null);
      return direction*(typeof x==='string'?x.localeCompare(y):x-y);
    });
    box.replaceChildren();csv.disabled=!filtered.length;
    status.textContent=filtered.length?`${fmt(filtered.length)} of ${fmt(records.length)} movers · MPG shown only for matching game and point totals.`:'No transfers match these filters.';
    if(!filtered.length)return;
    const table=add(box,'table');table.dataset.year=year.value;table.setAttribute('aria-label','Individual transfers');
    const header=table.createTHead().insertRow();
    labels.forEach((label,i)=>{
      const col=i+1,th=add(header,'th'),button=add(th,'button',label);th.scope='col';
      if(col<=3||col===13)th.className='text';
      if(col===index){th.setAttribute('aria-sort',direction===1?'ascending':'descending');button.append(direction===1?' ↑':' ↓');button.setAttribute('aria-label',label)}
      button.onclick=()=>{
        direction=col===index?-direction:col<=3?1:-1;index=col;draw();
        box.scrollTop=0;box.querySelector('th[aria-sort] button').focus({preventScroll:true});
      };
    });
    const body=table.createTBody();
    for(const r of filtered){
      const tr=body.insertRow(),button=add(tr.insertCell(),'button',r[1]);
      button.onclick=()=>labProfile(r[0],button);
      for(const name of [r[2],r[3]]){
        const td=tr.insertCell(),id=data.collegeIds?.[name];td.className='text';
        evidenceLink(td,name,id&&data.home.peers[id]&&`#team=college:${id}`);
      }
      for(let i=4;i<=12;i++)tr.insertCell().textContent=i<6?r[i]:r[i]==null?'—':r[i].toFixed(2);
      const match=tr.insertCell();match.className='text';match.textContent=comparison(r);
    }
    returnToList('transferRows');
  }
  function comparison(r){return r[13]?'Matched':'Unmatched'}
  csv.onclick=()=>downloadCSV(key(),labels,filtered.map(r=>[...r.slice(1,13),comparison(r)]));
  panel.ontoggle=year.onchange=load;
  school.onchange=()=>{requested=school.value;draw()};
  side.onchange=min.oninput=draw;
  panel.restore();
}
