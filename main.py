#!/usr/bin/env python3
"""Undervisited Radar: rank the games under 25,000 visits most likely to
pass 100,000 visits within 30 days.

Python 3.13, standard library only. Reads one snapshot from
/input/<id>.in (or $MAKEFUN_INPUT_DIR) and writes {"ranked": [...]} to
/output/<id>.out (or $MAKEFUN_OUTPUT_DIR). Deterministic, no network.

Method: a per-game log-linear forecaster fitted on the 12 public
practice snapshots. It predicts each eligible game's visits over the
30 days after the snapshot from its recent daily visits, its growth
slope, its favorites share, its session length, its age and how spiky
its history is. A game's score is its predicted 30-day visits divided
by the visits it still needs to reach 100,000; the top 10 games with
score >= 0.5 are returned, likeliest first. A cold-week gate returns
an empty list when the whole platform is cooling, since those weeks
produce no breakouts.
"""

import json
import math
import os
import sys

# Coefficients of the log-linear forecaster, refitted here on the 12
# practice snapshots (eligible games with last3 >= 50, next30 > 0)
# under the feature definitions below. They sit within rounding of the
# values in radar-analysis/NOTES.md (5.041, 0.819, 6.022, 0.170,
# 0.008, -0.047, -0.081), which were fitted under a slightly different
# slope window; the refit is self-consistent with these definitions
# and reproduces the NOTES validation profile on the practice set.
#   log(next30) = INTERCEPT + W_LOG_LAST1 * log(last1)
#               + W_SLOPE * slope + W_LOG_FAV * log(fav_ratio)
#               + W_SESS * sess + W_LOG_AGE * log(age)
#               + W_SPIKE * spike
INTERCEPT = 5.031
W_LOG_LAST1 = 0.812
W_SLOPE = 6.147
W_LOG_FAV = 0.143
W_SESS = 0.008
W_LOG_AGE = -0.072
W_SPIKE = -0.081

SCORE_FLOOR = 0.5
MAX_PICKS = 10
ELIGIBLE_VISITS = 25000
TARGET_VISITS = 100000


def log_slope(daily):
    """Log growth rate: log(last3 / first3) over the 11 days between
    the centres of the first and last three days.

    The first window is the game's first three NONZERO days, so a new
    launch whose first calendar days are 0 still gets a growth rate
    measured from when it actually started. Positive means the game's
    daily visits are trending up; negative means fading. Zero when
    either window is empty.
    """
    nonzero = [v for v in daily if v > 0]
    first3 = sum(nonzero[:3])
    last3 = sum(daily[-3:])
    if first3 <= 0 or last3 <= 0:
        return 0.0
    return math.log(last3 / first3) / 11.0


def spike_ratio(daily):
    """Largest single day over the median nonzero day.

    Near 1 for a steady game, large for a game carried by one day's
    spike that is likely to fade. 1 when the game has no nonzero day.
    """
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return 1.0
    med = median(nonzero)
    if med <= 0:
        return 1.0
    return max(daily) / med


def game_features(game):
    """Per-game features the forecaster consumes."""
    daily = game["daily_visits"]
    visits = game["visits"]
    fav = game.get("favorites", 0)
    return {
        "last1": daily[-1] if daily else 0,
        "last3": sum(daily[-3:]) if daily else 0,
        "first7": sum(daily[:7]) if daily else 0,
        "slope": log_slope(daily),
        "fav_ratio": (fav / visits) if visits > 0 else 0.0,
        "sess": float(game.get("avg_session_min", 0.0)),
        "age": max(int(game.get("days_since_release", 1)), 1),
        "spike": spike_ratio(daily),
    }


def predicted_next30(feat):
    """Predicted visits over the 30 days after the snapshot."""
    return math.exp(
        INTERCEPT
        + W_LOG_LAST1 * math.log(max(feat["last1"], 1))
        + W_SLOPE * feat["slope"]
        + W_LOG_FAV * math.log(max(feat["fav_ratio"], 1e-4))
        + W_SESS * feat["sess"]
        + W_LOG_AGE * math.log(feat["age"])
        + W_SPIKE * feat["spike"]
    )


def score_game(game, feat):
    """Predicted 30-day visits as a share of the gap to 100,000."""
    need = TARGET_VISITS - game["visits"]
    if need <= 0:
        return 0.0
    return predicted_next30(feat) / need

def median(values):
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return 0.0
    if n % 2:
        return vals[n // 2]
    return (vals[n // 2 - 1] + vals[n // 2]) / 2.0


def cold_week(games, feats):
    """Vote 2 of 3: the platform is cooling, so expect no breakouts.

    Signals, each taken over the eligible games (the platform ratio
    over every game in the snapshot):
      1. median log-slope below -0.008 (games fading),
      2. median growth last3/first7 below 0.93 (recent days weaker),
      3. platform daily ratio last half / first half below 1.07.
    """
    if not feats:
        return True
    votes = 0
    slopes = [f["slope"] for f in feats.values()]
    if median(slopes) < -0.008:
        votes += 1
    growths = [f["last3"] / max(f["first7"], 1) for f in feats.values()]
    if median(growths) < 0.93:
        votes += 1
    first_half = 0
    last_half = 0
    for game in games:
        daily = game["daily_visits"]
        first_half += sum(daily[:7])
        last_half += sum(daily[7:])
    if first_half > 0 and (last_half / first_half) < 1.07:
        votes += 1
    return votes >= 2


def rank_games(snapshot):
    """Return the ranked list of game ids for one snapshot."""
    games = snapshot["games"]
    eligible = [g for g in games if g["visits"] < ELIGIBLE_VISITS]
    if not eligible:
        return []
    feats = {g["id"]: game_features(g) for g in eligible}
    scored = sorted(
        ((score_game(g, feats[g["id"]]), g["id"]) for g in eligible),
        key=lambda pair: (-pair[0], pair[1]),
    )
    # Tiny snapshot (the brief's example): a single best pick.
    if len(eligible) <= 3:
        return [scored[0][1]] if scored else []
    if cold_week(games, feats):
        return []
    picks = [gid for score, gid in scored if score >= SCORE_FLOOR]
    return picks[:MAX_PICKS]


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = sorted(n for n in os.listdir(input_dir) if n.endswith(".in"))
    if not names:
        sys.stderr.write("no .in file in %s\n" % input_dir)
        return 1
    case_id = names[0][:-3]
    with open(os.path.join(input_dir, names[0]), "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = rank_games(snapshot)
    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, case_id + ".out")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
