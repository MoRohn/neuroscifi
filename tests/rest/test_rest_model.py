"""rest/model.py: the curve, its bound, and what it makes of ties, censored, single, old and unlike gaps. The expected
values are worked out by hand in the comments; every history here is made up.

Bins are five minutes. A returned gap of L buckets is back in bin L-1; a censored one was surely seen in bins below L-1."""
from datetime import UTC, datetime
import random

import pytest

from neuroscifi.rest import model
from neuroscifi.rest.model import Spell

QUARTER = 900.0                                             # already waited: 15 minutes, bin 3
NOW = datetime(2027, 1, 20, 12, tzinfo=UTC).timestamp()     # a Wednesday


def back(length, n=1, **kw):
    return [Spell(0, length, True, **kw)] * n


def cut(length, n=1, **kw):
    return [Spell(0, length, False, **kw)] * n


def said(history, elapsed=QUARTER, here=()):
    return model.estimate(history, here, elapsed)


def test_ties_leave_together():
    # Ten gaps, four of 5 buckets (back in bin 4), six of 20. Bin 3: none back. Bin 4: 4 of 10. Then none before bin 19.
    out = said(back(5, 4) + back(20, 6))
    assert [round(out[t].p, 9) for t in (5, 15, 30, 60)] == [1.0, 0.6, 0.6, 0.6]
    # Wilson, p=0.6, n=10, z²=2.7057: (0.6 + 0.135285 - 1.6449*sqrt(0.024 + 0.006764)) / 1.27057 = 0.446774 / 1.27057
    assert out[15].lower == pytest.approx(0.35163, abs=1e-4)


def test_a_censored_gap_counts_while_it_was_seen_and_never_as_a_return():
    # Bin 4: 1 of 5 back: 4/5. The gap cut at 8 buckets was surely seen in bins 3 to 6 only, so at bin 9 three are left
    # and one of them is back: 2/3. 4/5 * 2/3 = 8/15. (Read as a return it would be 4/5 * 3/4 * 2/3 = 2/5.)
    out = said(back(5) + cut(8) + back(10) + back(20, 2))
    assert out[15].p == pytest.approx(0.8) and out[60].p == pytest.approx(8 / 15)
    assert model.curve([(s, 1.0) for s in back(5) + cut(8) + back(10) + back(20, 2)], 3, 12)[1] == pytest.approx(4)
    assert said(back(5) + back(8) + back(10) + back(20, 2))[60].p == pytest.approx(0.4)


def test_a_history_of_censored_gaps_only_supports_what_was_seen():
    # Ten gaps cut at 8 buckets: seen through bin 6. 15 minutes are bins 3 to 5: 10 of 10, bound 10/(10+2.7057). 30
    # minutes need bin 7, where nobody was seen: nothing is claimed.
    out = said(cut(8, 10))
    assert out[15].p == 1.0 and out[15].lower == pytest.approx(0.78705, abs=1e-4)
    assert (out[30].p, out[30].lower) == (0.0, 0.0)
    ten = [(s, 1.0) for s in cut(8, 10)]
    assert model.curve(ten, 3, 4) == (1.0, pytest.approx(10)) and model.curve(ten, 3, 5) == (0.0, 0.0)
    assert said(cut(1, 10))[5].lower == 0.0 and said([])[5].lower == 0.0


def test_a_single_gap_says_almost_nothing():
    out = said(back(20))                                    # 1 of 1; the bound is 1/(1+2.7057)
    assert out[60].p == 1.0 and out[60].lower == pytest.approx(0.26985, abs=1e-4)


@pytest.mark.parametrize("n, enough", [(24, False), (25, True)])
def test_sixty_minutes_qualify_after_twenty_five_gaps_that_all_lasted(n, enough):
    # 24/(24+2.7057) = 0.8987, 25/(25+2.7057) = 0.9023
    assert (said(back(20, n))[60].lower >= model.SURE) is enough


def test_a_history_where_only_the_minimum_qualifies():
    # Thirty of 9 buckets (back in bin 8), thirty of 20. Bins 3 to 5: nobody. 60/(60+2.7057) = 0.9569. Bin 8: half.
    out = said(back(9, 30) + back(20, 30))
    assert out[15].lower == pytest.approx(0.95685, abs=1e-4) and out[30].p == pytest.approx(0.5)
    assert [t for t in model.HORIZONS if out[t].lower >= model.SURE] == [5, 15]


def test_a_length_known_to_a_bucket_is_read_the_short_way():
    # A gap of 4 buckets lasted 15 to 25 minutes: after 20 the person may still be away, and is then back at once.
    assert said(back(4) + back(20), 1200.0)[5].p == pytest.approx(0.5)
    assert said(back(4) + back(20), 1500.0)[5].p == 1.0
    # 7 buckets are more than 30 minutes, 6 may be less: only the first lasted 15 more after 15.
    assert said(back(7))[15].p == 1.0 and said(back(6))[15].p == 0.0


def test_nothing_is_said_past_twelve_hours():
    assert said(back(400, 50), 143 * 300.0)[5].p == 1.0 and said(back(400, 50), 143 * 300.0)[15].p == 0.0


def test_unlike_gaps_count_less_and_a_rare_context_leans_on_all():
    # Two alike of 20 buckets weigh 1 each; one that differs twice and was back in bin 3 weighs 0.25² = 0.0625.
    history = back(20, 2, context=("a", 1)) + back(4, context=("b", 2))
    out = said(history, here=("a", 1))[15]
    assert out.p == pytest.approx(2 / 2.0625) and out.base == pytest.approx(2 / 3)
    # Effective gaps: 2.0625² / (2 + 0.0625²) = 2.1228
    assert model.curve(model._likened(history, ("a", 1)), 3, 3)[1] == pytest.approx(2.1228, abs=1e-4)
    # A context never seen differs from all alike: the weights cancel, and it is the plain curve.
    assert said(history, here=("c", 3))[15].p == pytest.approx(2 / 3)


def test_the_median_is_where_half_are_back():
    # Bin 4: 6 of 10 back, 0.4 left: after two bins, 10 minutes. All lasting: as far as anyone was seen.
    assert model.median(back(5, 6) + back(20, 4), (), QUARTER) == 10
    assert model.median(back(20, 4), (), QUARTER) == 85     # back in bin 19, the seventeenth from bin 3


def test_random_histories_never_make_a_longer_time_likelier_and_a_censored_gap_adds_no_return():
    rng = random.Random(7)
    for _ in range(150):
        history = [Spell(0, rng.randint(1, 30), rng.random() < 0.7, (rng.randint(0, 1), rng.randint(0, 2)),
                         rng.uniform(0.1, 1)) for _ in range(rng.randint(1, 40))]
        out = said(history, 300.0 * rng.randint(3, 12), (0, 0))
        for name in ("p", "base", "lower"):
            values = [getattr(out[t], name) for t in model.HORIZONS]
            assert values == sorted(values, reverse=True) and 0 <= values[-1] and values[0] <= 1
        assert all(e.lower <= e.p for e in out.values())
        i = rng.randrange(len(history))
        e, t = rng.randint(3, 8), rng.randint(1, 12)
        weighted = [(s, s.weight) for s in history]
        cut_there = [(s._replace(returned=False), w) if n == i else (s, w) for n, (s, w) in enumerate(weighted)]
        without = weighted[:i] + weighted[i + 1:]
        returns = sum(s.returned for s, _ in cut_there)
        assert returns == sum(s.returned for s, _ in without)
        if (kept := model.curve(cut_there, e, t))[1] and (left := model.curve(without, e, t))[1]:
            assert kept[0] >= left[0] - 1e-9                # one more gap seen without a return never lowers it


# ---- from the stored rows --------------------------------------------------------------------------------------------

def row(start, minutes=60, ended="returned", scripted=0, modality="typed", prev="short"):
    begun = int(start // 300)
    return {"start_bucket": begun, "end_bucket": None if ended == "open" else begun + minutes // 5, "ended": ended,
            "scripted": scripted, "modality": modality, "prev_session": prev}


def test_the_history_is_the_closed_unscripted_gaps_weighed_by_age():
    day = 86400.0
    rows = [row(NOW - 60 * day), row(NOW - 30 * day, ended="censored_suspend"), row(NOW - 2 * day, scripted=1),
            row(NOW, ended="open")]
    old, cut_off = model.spells(rows, UTC, NOW)
    assert (old.returned, old.length, cut_off.returned) == (True, 12, False)
    assert old.weight == pytest.approx(0.25) and cut_off.weight == pytest.approx(0.5)       # 30 days halve it
    assert [s.weight for s in model.spells(rows, UTC, NOW, flagged=NOW - 40 * day)] == pytest.approx([0.0625, 0.5])
    assert len(model.spells(rows, UTC, NOW, since=NOW - 40 * day)) == 1


def test_the_circumstances_are_those_in_which_the_gap_began():
    starts = [int(NOW // 300) - k for k in (300, 200, 100, 50, 0)]          # one more than a day ago, four within it
    assert model.context(row(NOW), sorted(starts), UTC) == (2, False, "short", False, True)
    saturday = datetime(2027, 1, 23, 20, tzinfo=UTC).timestamp()
    assert model.context(row(saturday, modality="voice", prev="long"), [int(saturday // 300)], UTC) == \
        (3, True, "long", True, False)
