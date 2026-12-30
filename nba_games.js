// Shared by Home and NBA Lab. Inline as a classic script for file:// dashboards.
const nbaGamesIndex=(()=>{
  // Keep only one expanded index: historical scripts are already cached.
  let indexedSeason;
  const sideKey=row=>`${row[0]}:${row[1]}`;
  function gameIndex(d){
    if(indexedSeason?.source===d)return indexedSeason;
    const games=new Map(), byTeam=new Map(), byPlayer=new Map(), logsByTeam=new Map(), sides=new Map();
    function push(map,key,row){
      if(!map.has(key))map.set(key,[]);
      map.get(key).push(row);
    }
    for(const game of d.games){
      games.set(sideKey(game),game);
      push(byTeam,game[1],game);
    }
    for(const log of d.logs){
      push(byPlayer,log[2],log);
      push(logsByTeam,log[1],log);
      push(sides,sideKey(log),log);
    }
    indexedSeason={source:d,games,byTeam,byPlayer,logsByTeam,sides};
    return indexedSeason;
  }
  function participation(game,logs,id){
    let total=0;
    for(const row of logs){
      if(row[2]===id)return 'With';
      total+=row[4]??NaN;
    }
    return logs.length>=5&&total===game[5]?'Without':'Unknown';
  }
  // One-pass opponent adjustment, not an iterative power rating.
  function schedule(lines,index,team){
    const opponents=new Map();
    let count=0,margin=0,strength=0;
    const scored=g=>Number.isFinite(g[5])&&Number.isFinite(g[6]);
    for(const [g] of lines){
      if(!scored(g))continue;
      const opp=g[3];
      if(!opponents.has(opp)){
        const other=(index.byTeam.get(opp)||[]).filter(row=>row[3]!==team&&scored(row));
        opponents.set(opp,other.length<5?null:other.reduce((sum,row)=>sum+row[5]-row[6],0)/other.length);
      }
      const value=opponents.get(opp);
      if(value==null)continue;
      count++;margin+=g[5]-g[6];strength+=value;
    }
    return {count,raw:count?margin/count:null,adjusted:count?(margin+strength)/count:null};
  }
  return {index:gameIndex,sideKey,participation,schedule};
})();
