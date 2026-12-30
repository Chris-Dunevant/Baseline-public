const ledgerViews=(()=>{
function trend(series,labels,bars,root=$('chart'),title=$('heading').textContent){
 root.replaceChildren();const W=Math.max(300,root.clientWidth),H=226;
 const season=v=>typeof v==='number'?seasonLabel(v):v;
 const vals=series.flatMap(s=>s.points.map(p=>p[1])).filter(Number.isFinite);
 if(!vals.length){add(root,'p','No chart values for these filters.');return}
 const low=Math.min(0,Math.floor(Math.min(...vals))),step=Math.max(.5,Math.ceil((Math.max(...vals)-low)/4*2)/2);
 const x=i=>labels.length===1?W/2:40+i*(W-73)/(labels.length-1),y=v=>H-32-(v-low)*42/step;
 function svg(tag,props,parent=root){const a=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(props))a.setAttribute(k,v);parent.append(a);return a}
 const s=svg('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':title});
 const text=(xx,yy,val)=>svg('text',{x:xx,y:yy,fill:'#526875','font-size':12,'text-anchor':'middle'},s).textContent=val;
 for(let i=0;i<=4;i++){const v=low+step*i;svg('line',{x1:38,x2:W-22,y1:y(v),y2:y(v),stroke:'#dbe5e7'},s);text(16,y(v)+4,fmt(v))}
 labels.forEach((v,i)=>{if(i%Math.max(1,Math.ceil(56*labels.length/W))===0)text(x(i),H-6,season(v))});
 for(const [i,item] of series.entries()){
 const pts=item.points.filter(p=>Number.isFinite(p[1]));const c=colors[i];
 if(!bars)svg('polyline',{points:pts.map(([j,v])=>`${x(j)},${y(v)}`).join(' '),fill:'none',stroke:c,'stroke-width':3,'stroke-linejoin':'round'},s);
 for(const [j,v,label] of pts){let mark;
 if(bars){const w=Math.max(2,Math.min(34,(W-80)/labels.length/series.length*.76));mark=svg('rect',{x:x(j)+(i-series.length/2)*w,y:Math.min(y(0),y(v)),width:w-1,height:Math.max(1,Math.abs(y(v)-y(0))),fill:c,rx:2},s)}
 else mark=svg('circle',{cx:x(j),cy:y(v),r:5,stroke:'white','stroke-width':2,fill:c},s);
 svg('title',{},mark).textContent=`${item.name} · ${season(label??labels[j])} · ${fmt(v)}`;
 }}
 if(!bars&&root===$('chart'))svg('desc',{},s).textContent=Array.from(s.querySelectorAll('circle title'),t=>t.textContent).join('; ');
}
// Named horizontal bars: six player names never fit under vertical bars on a phone.
function leaders(list,root=$('chart')){
 root.replaceChildren();
 if(!list.length){add(root,'p','No chart values for these filters.');return}
 const W=Math.max(300,root.clientWidth),H=list.length*34+6,max=Math.max(1,...list.map(r=>r[SC.ppg]));
 function svg(tag,props,parent=root){const a=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(props))a.setAttribute(k,v);parent.append(a);return a}
 const s=svg('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':'Scoring leaders, points per game. '+list.map(r=>`${r[SC.name]}, ${r[SC.school]}, ${fmt(r[SC.ppg])}`).join('; ')});
 const text=(x,i,val,props)=>{const t=svg('text',{x,y:i*34+24,fill:'#526875','font-size':13,...props},s);t.textContent=val;return t};
 const names=list.map((r,i)=>text(0,i,r[SC.name],{class:'leader'})),widths=names.map(t=>t.getComputedTextLength());
 const left=Math.min(W*.55,Math.max(...widths))+10;
 list.forEach((r,i)=>{
  if(widths[i]>left-10){names[i].setAttribute('textLength',left-10);names[i].setAttribute('lengthAdjust','spacingAndGlyphs')}
  const width=Math.max(1,r[SC.ppg]/max*(W-left-48));
  svg('title',{},svg('rect',{x:left,y:i*34+8,width,height:22,fill:colors[0],rx:2},s)).textContent=`${r[SC.name]} · ${r[SC.school]} · ${fmt(r[SC.ppg])} PPG`;
  text(left+width+6,i,fmt(r[SC.ppg]));
 });
}
function table({head,rows,sort,dir,page,tab,preset},onSort){
 const columns=head.map((_,i)=>i).filter(i=>preset==='shooting'?i!==6&&i!==7:preset==='box'?i<8:true);
 // Scouting shows numbers beside the school, then conference and season. Exports keep their column order.
 if(tab===1)columns.push(...columns.splice(2,2)),columns.splice(5,0,...scoutBoard.volumeColumns());
 const titles=tab===1?{[SC.season]:'Season',[SC.tpa_g]:'3PA/G',[SC.fta_g]:'FTA/G'}:{};
 // Seasons are stored and exported as ending years.
 const root=$('lines'),season=tab===1?SC.season:head.indexOf('Season');root.replaceChildren();$('count').textContent=`${fmt(rows.length)} rows`;$('pages').hidden=rows.length<=30;$('export').disabled=!rows.length;
 if(!rows.length){add(root,'p','No results. Try another player, season or filter.');return}
 const shown=rows.slice(page*30,page*30+30),words=columns.map(i=>isWords(shown.map(r=>r[i])));
 const t=add(root,'table'),tr=add(add(t,'thead'),'tr');t.setAttribute('aria-labelledby','title');columns.forEach((i,n)=>{const h=titles[i]??head[i];let th=add(tr,'th');th.scope='col';th.classList.toggle('text',words[n]);th.setAttribute('aria-sort',sort!==i?'none':dir===1?'ascending':'descending');add(th,'button',h+(i===sort?(dir===1?' ↑':' ↓'):'')).onclick=()=>{onSort(i);root.querySelectorAll('thead button')[columns.indexOf(i)]?.focus({preventScroll:true})}});
 const body=add(t,'tbody'),even=columns.map(i=>evenPlaces(shown.map(r=>r[i])));for(const r of shown){
  const line=add(body,'tr');columns.forEach((i,n)=>{
   const td=add(line,'td');td.classList.toggle('text',words[n]);
   const text=i===season?seasonLabel(r[i]):even[n](r[i]);
   if(tab===1&&!i)scoutBoard.playerName(td,r);
   else if(tab===1&&i===SC.school)evidenceLink(td,text,scoutBoard.schoolHash(r));
   else if(tab===1&&i===SC.conference)evidenceLink(td,text,scoutBoard.conferenceHash(r));
   else if(tab===0&&!i)careerButton(td,r[10],text);
   else if(tab===0&&i===3)careerClub(td,r[10],r[1],r[2],r[3]);
   else if(tab===4&&i===2&&$('gapSeason').value)evidenceLink(td,text,nbaLab.clubHash(r[2],r[1]));
   else if(i===2&&head===archiveColumns.gaps&&r[0]===data.home?.year&&data.home.peers[r[7]])
     evidenceLink(td,text,'#team=college:'+r[7]);
   else if(i===1&&head===archiveColumns.teams)evidenceLink(td,text,schoolGames(r));
   else td.textContent=text;
   if(tab===4&&!i&&$('gapSeason').value){td.replaceChildren();seasonAction(td,r[7],r[1],false,false,r[0])}
   if(tab===4&&!i&&!$('gapSeason').value&&data.archive?.includes(r[0])){
     td.replaceChildren();const review=add(td,'button',seasonLabel(r[0]));
     review.dataset.gapYear=r[0];review.setAttribute('aria-label',`Review ${seasonLabel(r[0])} college scoring gaps`);
     review.onclick=()=>openCollegeGaps(r[0]);
   }
   if(tab===0&&r[2]==='NBA'&&(i===0||i===3))nbaLab.decorate(td,r[10],r[1],i===0,r[0],r[3]);
   if(tab===0&&r[2]==='NBA'&&(i===1||i===2)&&data.nba)seasonAction(td,r[10],r[1],i===1);
   if(tab===0&&r[2]==='College'&&i===3)collegeLogo(td,r[1],data.collegeIds?.[r[3]]);
   if(tab===1&&i===1)collegeLogo(td,r[SC.season],r[SC.team_id]);
  if(tab===1&&i===2)conferenceLogo(td,r[SC.season],r[SC.conference]);
   if(tab===1&&i===12&&r[SC.surge])td.className='hot';
  })
 }
 $('prev').disabled=!page;$('next').disabled=(page+1)*30>=rows.length;$('page').textContent=`${page+1} / ${Math.ceil(rows.length/30)}`;root.scrollTop=0}
 return {trend,leaders,table};
})();
