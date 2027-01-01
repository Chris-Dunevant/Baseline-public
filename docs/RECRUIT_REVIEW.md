# Second Break | Should the scouting board stop at No. 50?

Decision memo · 247Sports Composite · recruiting classes 2006–2020

**Review the top 50 first, but keep a second pass for ranks 51–100.** Only 6.9% of that second group logged 100 NBA games in the observation window. Yet a hard cutoff would have missed **51 of 314** (16.2%) among recruits who reached that mark. For a watchlist aiming to catch even one NBA appearance, the cutoff misses 23.1% of observed cases.

### How often did recruits reach 100 NBA games?

Each block represents about two percentage points. Both count columns use all observed recruits in the band; the last includes those who reached 100.

```text
Rank    Share reaching 100 games                   100+ GP    1+ GP
01-10   █████████████████████████████████████ 73.3%  110/150  133/150
11-25   ████████████████████                  40.0%   90/225  142/225
26-50   ████████                              16.8%   63/374  135/374
51-100  ███                                    6.9%   51/737  123/737
```

**Does one class drive the result?** Ranks 51–100 contributed 12 players reaching 100 games in the 2006–2010 classes, 14 in 2011–2015 and 25 in 2016–2020. Reviewing all 737 would be expensive. Before expanding full film review, test a short screen based on first-year college minutes. Set the rule on 2006–2015 and measure how many of the later 25 it recovers per 100 extra reviews. Track missing college records separately.

**Scope.** The completed `dev.sqlite` snapshot contains 1,486 distinct ranked players in these 15 classes. Use one preferred ranking per player and class, retain ties and leave missing ranks unfilled. Pool counts rather than averaging class percentages. Link by player ID and sum positive NBA games in five seasons ending class year +2 through +6 (2007–08 through 2025–26 overall). The 2020 class is the last with full follow-up. No linked games means no *observed* appearance, not proof a player never played. The fixed window favors early entrants; 100 games measures opportunity, not quality or college value. These results do not cover unranked prospects or establish that ranking caused the outcome.

**Reproduce with the source database:** run `PYTHONPATH=. python tests/qa_recruit_review.py` from the repository root. It executes [the SQLite query](../sql/recruit_review.sql) read-only, checks all class-band counts against `v_recruit_results`, independently recounts 100-game outcomes from season rows and checks the chart text.
