# Second Break | Denver film brief

**Decision: review free throws before changing three-point coverage.** Denver scored 10.6 more points per game over its latest five, but conceded 10.8 more. Opponents made nearly the same share of their threes in both windows. The larger change came at the line.

2026–27 snapshot · Denver regular-season games through December 19, 2026 · not a live report.

| Denver | Nov 27 – Dec 6 | Dec 10 – Dec 19 |
| --- | ---: | ---: |
| Record | 2–3 | 2–3 |
| Points scored / game | 108.4 | 119.0 |
| Points allowed / game | 111.6 | 122.4 |
| Mean margin | −3.2 | −3.4 |
| Median margin | −13 | −7 |
| Denver eFG% | 52.2 | 56.9 |
| Opponent free throw attempts | 99 | 136 |
| Opponent three-point shooting | 67/185 (36.2%) | 74/206 (35.9%) |

### Where did the extra points come from?

Change in points per game, recent five minus previous five. Each block represents about half a point. Counts come from made baskets, not estimates of possession value.

```text
                     0
Denver     Twos   ▪▪▪│               −1.6
           Threes    │▪▪▪▪▪▪▪▪▪▪▪▪   +6.0
           FT        │▪▪▪▪▪▪▪▪▪▪▪▪   +6.2
                     │
Opponents  Twos      │▪              +0.4
           Threes    │▪▪▪▪▪▪▪▪       +4.2
           FT        │▪▪▪▪▪▪▪▪▪▪▪▪   +6.2
```

Free throws contributed 31 of the 54 extra opponent points, but Denver also made 31 more. That makes the whistle worth reviewing on **both** ends. The opponents’ extra three-point scoring came with 21 additional attempts, not better pooled accuracy.

**Film queue.** Start with the Lakers (35 free throw attempts, Dec 19) and Portland (34, Dec 15). Tag shooting fouls, bonus trips, technicals and late intentional fouls. Contrast those with Golden State (15 attempts, Dec 10), which scored 142 while making 21 threes. Check opponent attempts per possession and score state before recommending a scheme change.

**What could overturn this?** These are five-game samples, not pace-adjusted ratings. Opponents changed and Denver had one home game in the earlier window versus two in the later one. The 25-point loss to Golden State moves the latest mean from +2.0 without it to −3.4 with it. Keep the game in the result; use this sensitivity check to avoid overstating the trend. Box scores cannot identify the cause of a foul.

**Reproduce.** Run `sql/denver_review.sql` on the generated `research/lab.duckdb`. Confirm `games = reconciled = 5` in each row. `nba_game` sets the windows, `nba_logs` supplies made shots and attempts. All 20 team sides reconcile to their final scores, including the check `2 × FGM + 3PM + FTM`. eFG% is `(FGM + 0.5 × 3PM) / FGA`.
