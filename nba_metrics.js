const nbaMetrics=(()=>{
  const divide=(a,b,scale=1)=>a==null||!b?null:scale*a/b;
  const label={games:'GP',minutes:'MIN',mpg:'MPG',ppg:'PPG',rpg:'RPG',apg:'APG',steals_g:'SPG',blocks_g:'BPG',turnovers_g:'TOV/G',ast_to:'AST/TO',
    points:'PTS',rebounds:'REB',assists:'AST',steals:'STL',blocks:'BLK',turnovers:'TOV',fgm:'FGM',fga:'FGA',three_pm:'3PM',three_pa:'3PA',ftm:'FTM',fta:'FTA',
    fga_g:'FGA/G',three_pa_g:'3PA/G',fta_g:'FTA/G',fg_pct:'FG%',two_pct:'2P%',three_pct:'3P%',ft_pct:'FT%',three_rate:'3PA%',ft_rate:'FTA/100 FGA',efg_pct:'eFG%',ts_pct:'TS%',
    poss:'Poss',usage_pct:'USG%',ast_pct:'AST%',reb_pct:'REB%',off_rating:'Off Rtg',def_rating:'Def Rtg',net_rating:'Net Rtg',pace:'Pace',wins:'Wins',win_pct:'Win%',
    age:'Age',height_in:'Height (in)',weight_lb:'Weight (lb)',wingspan_in:'Span (in)',standing_reach_in:'Reach (in)',
    tracking_gp:'Tracked GP',touches_g:'Touches/G',seconds_per_touch:'Sec/touch',drives_g:'Drives/G',drive_pts_g:'Drive PTS/G',passes_g:'Passes/G',potential_ast_g:'Potential AST/G',ast_created_g:'AST PTS/G',catch_fga_g:'C&S FGA/G',catch_efg:'C&S eFG%',pull_fga_g:'Pull-up FGA/G',pull_efg:'Pull-up eFG%'};
  const box=['points','rebounds','assists','steals','blocks','turnovers'];
  for(const k of box)for(const n of [36,100])label[k+n]=label[k]+'/'+n;
  const common={Overview:'ppg games mpg rpg apg steals_g blocks_g turnovers_g ts_pct usage_pct net_rating',
    Efficiency:'ts_pct efg_pct usage_pct ast_pct reb_pct ast_to off_rating def_rating net_rating pace poss',
    Shooting:'efg_pct ts_pct fg_pct two_pct three_pct ft_pct fga_g three_pa_g fta_g three_rate ft_rate',
    Totals:'points games minutes rebounds assists steals blocks turnovers fgm fga three_pm three_pa ftm fta',
    'Per 100 possessions':box.map(k=>k+'100').join(' ')};
  const menus={players:{...common,'Per 36 minutes':box.map(k=>k+'36').join(' '),Tracking:'touches_g tracking_gp drives_g drive_pts_g passes_g potential_ast_g ast_created_g seconds_per_touch catch_fga_g catch_efg pull_fga_g pull_efg',Measurements:'height_in age weight_lb wingspan_in standing_reach_in'},
    teams:{...common,Overview:'net_rating games wins win_pct off_rating def_rating pace ppg rpg apg ts_pct',Efficiency:'net_rating off_rating def_rating pace poss ast_pct reb_pct ast_to ts_pct efg_pct',Totals:common.Totals.replace(' minutes','')},
    lineups:{Overview:'minutes games poss off_rating def_rating net_rating pace efg_pct ts_pct'}};
  function derive(r,active){
    for(const k of ['steals','blocks','turnovers','fga','three_pa','fta'])r[k+'_g']=divide(r[k],r.games);
    for(const k of box){
      r[k+'36']=divide(r[k],r.minutes,36);
      // Do not combine the ESPN supplement with earlier possession counts.
      r[k+'100']=r.season===active?null:divide(r[k],r.poss,100);
    }
    for(const k of ['touches','drives','drive_pts','passes','potential_ast','ast_created','catch_fga','pull_fga'])r[k+'_g']=divide(r[k],r.tracking_gp);
    r.three_rate=divide(r.three_pa,r.fga,100);r.ft_rate=divide(r.fta,r.fga,100);
    r.ast_to=divide(r.assists,r.turnovers);
  }
  return {derive,divide,label,common,menus};
})();
