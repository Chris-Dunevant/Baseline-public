// Layouts contain card identifiers and display choices, never team or player data.
function savedTeamLayouts(league){
  const key='baseline.layout.v1.'+league;
  let layouts=new Map(),active='';
  try{
    const state=JSON.parse(localStorage.getItem(key));
    if(state){
      layouts=new Map(state.layouts.filter(row=>Array.isArray(row)&&typeof row[0]==='string'&&row[0]&&Array.isArray(row[1])));
      if(layouts.has(state.active))active=state.active;
    }
  }catch{}
  function write(title){localStorage.setItem(key,JSON.stringify({active:title,layouts:[...layouts]}))}
  return {layouts,active,write};
}
function teamLayout(root,league){
  const editor=$('customizeTeam'),picker=$('teamLayouts'),name=$('layoutName'),list=$('layoutCards'),note=$('layoutStatus');
  const cards=[...root.querySelectorAll(':scope > article')],lookup=new Map(cards.map(el=>[el.id,el]));
  const {layouts,active:initial,write}=savedTeamLayouts(league);
  let active=initial,order,drag;
  function store(){
    try{
      write(active);
      note.textContent=active?'Saved on this browser.':'Standard layout restored.';
    }catch{note.textContent='Storage unavailable. Layout applies to this view only.'}
  }
  function arrange(){
    for(const id of order){
      const el=lookup.get(id);
      el.hidden=!$('show-'+id).checked&&!el.querySelector('#linkedGame')&&!el.dataset.requested;
      el.classList.toggle('layoutWide',$('wide-'+id).checked);
      root.insertBefore(el,root.querySelector(':scope > .homeFoot'));
      list.append($('layout-'+id));
    }
    order.forEach((id,i)=>{
      $('up-'+id).disabled=i===0;$('down-'+id).disabled=i===order.length-1;
    });
  }
  function move(id,index){
    if(!lookup.has(id)||index<0||index>=order.length)return;
    order.splice(order.indexOf(id),1);order.splice(index,0,id);arrange();
    $('show-'+id).focus();note.textContent='Preview · save to keep changes.';
  }
  function load(){
    const layout=layouts.get(active)||[];
    const saved=new Map(layout.filter(row=>Array.isArray(row)&&lookup.has(row[0])).map(row=>[row[0],row]));
    order=[...new Set([...saved.keys(),...lookup.keys()])];
    picker.replaceChildren();add(picker,'option','Standard').value='';
    for(const title of layouts.keys())add(picker,'option',title).value=title;
    picker.value=name.value=active;
    $('exportLayout').disabled=!active;
    list.replaceChildren();
    for(const id of order){
      const title=lookup.get(id).querySelector('h2').textContent;
      const row=add(list,'div');row.id='layout-'+id;row.draggable=true;
      row.ondragstart=e=>{drag=id;e.dataTransfer.setData('text/plain',id)};
      row.ondragend=()=>drag=null;
      row.ondragover=e=>{if(drag)e.preventDefault()};
      row.ondrop=e=>{e.preventDefault();if(drag)move(drag,order.indexOf(id));drag=null};
      function check(prefix,label,checked){
        const field=add(row,'label'),input=add(field,'input');
        field.append(label);input.type='checkbox';input.checked=checked;input.id=prefix+'-'+id;
        input.setAttribute('aria-label',(prefix==='show'?prefix:label)+' '+title);
        input.onchange=()=>{arrange();note.textContent='Preview · save to keep changes.'};
      }
      check('show',title,saved.get(id)?.[1]!==false);check('wide','Full width',saved.get(id)?.[2]===true);
      for(const [prefix,delta,label] of [['up',-1,'↑'],['down',1,'↓']]){
        const button=add(row,'button',label);button.id=prefix+'-'+id;
        button.setAttribute('aria-label',`Move ${title} ${prefix}`);button.onclick=()=>move(id,order.indexOf(id)+delta);
      }
    }
    arrange();
  }
  function preview(){return order.map(id=>[id,$('show-'+id).checked,$('wide-'+id).checked])}
  function save(title,rows){
    if(!rows.some(row=>row[1])){note.textContent='Keep at least one card.';return}
    active=title;layouts.set(title,rows);store();load();
  }
  function unused(title){
    if(!layouts.has(title))return title;
    for(let i=1;;i++){
      const suffix=i===1?' copy':` copy ${i}`;
      const candidate=title.slice(0,name.maxLength-suffix.length).replace(/\p{Cs}$/u,'').trimEnd()+suffix;
      if(!layouts.has(candidate))return candidate;
    }
  }
  function validTitle(title){
    return typeof title==='string'&&title.length>0&&title.length<=name.maxLength&&title===title.trim()
      &&title.toLowerCase()!=='standard'&&!/[<>\p{Cc}\p{Cs}\u202a-\u202e\u2066-\u2069]/u.test(title);
  }
  function problem(doc){
    if(!doc||doc.version!==1||Object.keys(doc).length!==4||!validTitle(doc.name))return 'Expected a version 1 layout with a valid name.';
    if(doc.league!==league)return 'Choose a layout for this league.';
    const rows=doc.cards,missing=new Set(lookup.keys());
    if(!Array.isArray(rows)||rows.length!==missing.size||rows.some(row=>
      !Array.isArray(row)||row.length!==3||!missing.delete(row[0])||typeof row[1]!=='boolean'||typeof row[2]!=='boolean'
    )||!rows.some(row=>row[1]))return 'Check for unavailable or repeated cards and keep at least one visible.';
    return '';
  }
  $('exportLayout').onclick=()=>{
    const doc={version:1,league,name:active,cards:layouts.get(active)};
    const error=problem(doc);
    if(error){note.textContent='Cannot export. '+error+' Save the layout again.';return}
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([JSON.stringify(doc)],{type:'application/json'}));
    link.download=`second-break-${league}-layout.json`;link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  };
  const input=$('layoutFile');
  $('importLayout').onclick=()=>input.click();
  input.onchange=async function read(){
    const file=input.files[0];input.value='';
    if(!file)return;
    if(file.size>8192){note.textContent='Cannot import. Maximum file size is 8 KiB.';return}
    note.textContent='Reading layout…';
    let doc;
    try{doc=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()))}catch{}
    if(input.onchange!==read)return; // The team changed during the read.
    const error=problem(doc);
    if(error){note.textContent='Cannot import. '+error;return}
    save(unused(doc.name),doc.cards);
  };
  $('duplicateLayout').onclick=()=>save(unused(active||'Standard copy'),preview());
  $('saveLayout').onclick=()=>{
    const title=name.value.trim();
    if(!validTitle(title)){note.textContent='Choose a plain text layout name other than Standard.';name.focus();return}
    if(title!==active&&layouts.has(title)){note.textContent='Name already in use. Choose another.';name.focus();return}
    save(title,preview());
  };
  picker.onchange=()=>{active=picker.value;store();load()};
  $('resetLayout').onclick=()=>{active='';store();load()};
  $('deleteLayout').onclick=()=>{if(active){layouts.delete(active);active='';store();load()}};
  editor.hidden=false;note.textContent='';load();
  // 4px rows plus a 16px gap (home.css). Run once now so scroll restoration sees final positions.
  const blocks=[...root.children];
  function fit(){
    const heights=blocks.map(el=>el.offsetHeight);
    blocks.forEach((el,i)=>el.style.setProperty('--rows',Math.ceil((heights[i]+16)/4)));
  }
  const watch=new ResizeObserver(fit);
  blocks.forEach(el=>watch.observe(el));fit();
}
