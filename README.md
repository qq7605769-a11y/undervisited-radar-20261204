# Undervisited Radar

[![bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/qq7605769-a11y/undervisited-radar-20261204/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/qq7605769-a11y/undervisited-radar-20261204/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for [Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) ($500).

`main.py` (Python 3.13, standard library only) reads one snapshot from
`/input/<id>.in` and writes `{"ranked": [...]}` to `/output/<id>.out`:
the games under 25,000 total visits most likely to pass 100,000 visits
within the 30 days after the snapshot, likeliest first, at most 10.

## Method

A per-game log-linear forecaster, refitted here on the 12 public
practice snapshots (eligible games with last-3-days visits >= 50):

```
log(next30) = 5.031 + 0.812*log(last1) + 6.147*slope
            + 0.143*log(fav_ratio) + 0.008*sess
            - 0.072*log(age) - 0.081*spike
```

- `last1` — visits on the most recent day.
- `slope` — log growth rate, `log(last3 / first3) / 11`, where the
  first window is the game's first three nonzero days (so a new
  launch with leading zero days still gets a growth rate).
- `fav_ratio` — favorites / total visits.
- `sess` — average session length in minutes.
- `age` — days since release.
- `spike` — largest single day over the median nonzero day (a
  one-day spike that is likely to fade is penalised).

A game's score is its predicted 30-day visits divided by the visits
it still needs to reach 100,000. The top 10 games with score >= 0.5
are returned, highest first.

A cold-week gate returns an empty list when the platform is cooling
(vote 2 of 3: median log-slope < -0.008, median growth
last3/first7 < 0.93, platform daily ratio last half / first half
< 1.07), since those weeks produce no breakouts. A snapshot with
three or fewer eligible games returns just its single best game.

Deterministic, no network, no randomness. Runs in ~50 ms per case
(cap 2,000 ms); two runs write byte-identical output.

## Local validation

Kit's own checker, on the 13 public examples
(`node examples/reference/checker/pack/main.ts`):

| case | score | bar | result |
| ---- | ----- | --- | ------ |
| ex1  | 1.000 | 1.0 | pass |
| p01  | 0.387 | 0.4 | fail |
| p02  | 0.613 | 0.4 | pass |
| p03  | 0.637 | 0.4 | pass |
| p04  | 0.339 | 0.4 | fail |
| p05  | 0.509 | 0.4 | pass |
| p06  | 0.173 | 0.4 | fail |
| p07  | 0.429 | 0.4 | pass |
| p08  | 0.792 | 0.4 | pass |
| p09  | 0.425 | 0.4 | pass |
| p10  | 1.000 | 0.4 | pass |
| p11  | 1.000 | 0.4 | pass |
| p12  | 1.000 | 0.4 | pass |

**10/13 pass, total score 8.30/13, 76/100 points.** The three
no-breakout weeks (p10–p12) all pass with an empty list via the
cold-week gate.

## License

MIT — see [LICENSE](LICENSE).
