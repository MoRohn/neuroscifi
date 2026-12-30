"""rest/model.failing: a person's own timing is used only when each of the five checks holds. Histories and forecasts
here are made up; nothing in the product writes any."""
from datetime import UTC, datetime

import pytest

from neuroscifi.rest import model
from neuroscifi.rest.model import Scored, Spell

NOW = datetime(2027, 1, 20, 12, tzinfo=UTC).timestamp()
TODAY = int(NOW // 300)
DAY = 288                                                   # buckets


def history(per_day=4, days=range(1, 16)):
    """Sixty returns on fifteen days, thirteen of them among the last fourteen."""
    return [Spell(TODAY - DAY * d + n, 12, True) for d in days for n in range(per_day)]


def forecasts(sure=30, wrong=(), low=10, early=0, entries=30, base=0.5):
    """`sure` gaps said to last with 0.95 (`wrong`: the numbers of those that did not), `low` ones with 0.1 that did
    not, and the model's own entries."""
    out = [Scored(float(n), t, 0.95, base, n not in wrong) for n in range(sure) for t in (15, 30)]
    out += [Scored(-1.0, t, 0.1, base, False) for _ in range(low) for t in (15, 30)]
    return out + [Scored(float(n), 15, 0.95, base, n >= early, True) for n in range(entries)]


def failing(gaps=None, scored=None):
    return model.failing(history() if gaps is None else gaps, forecasts() if scored is None else scored, UTC, NOW)


def test_with_every_check_met_the_persons_own_timing_may_be_used():
    assert failing() is None


@pytest.mark.parametrize("gaps", [
    history()[1:],                                          # 59 returns
    history()[1:] + [Spell(TODAY - 5 * DAY, 12, False)],    # a censored gap is none
    history(5, range(1, 14)),                               # 65 on 13 days
    history(4, [*range(1, 10), *range(20, 27)]),            # 64 on 16 days, 9 of them lately
    [],
])
def test_a_thin_history_alone_keeps_the_fallback(gaps):
    assert failing(gaps) == "thin_history"


def test_no_gain_over_the_plain_curve_alone_keeps_the_fallback():
    assert failing(scored=forecasts(base=0.95, low=0)) == "no_better_than_base"
    # (0.95: squared error 0.0025; a plain curve at 0.89 has 0.0121, 0.0096 more; at 0.88 0.0144, 0.0119 more)
    assert failing(scored=forecasts(base=0.89, low=0)) == "no_better_than_base"
    assert failing(scored=forecasts(base=0.88, low=0)) is None
    assert failing(scored=forecasts(sure=10, low=9)) == "no_better_than_base"       # 19 gaps say nothing yet


def test_sure_forecasts_that_fail_alone_keep_the_fallback():
    # Forty sure answers; three gaps wrong are 6 of 40, 0.85 true; four are 8 of 40, 0.80 (and never under 0.75 of 20).
    assert failing(scored=forecasts(sure=20, wrong=(0, 8, 16))) is None
    assert failing(scored=forecasts(sure=20, wrong=(0, 5, 11, 16))) == "unreliable"
    assert failing(scored=forecasts(sure=9, low=20)) == "unreliable"                # 18 sure answers are too few


def test_early_returns_after_its_own_entries_alone_keep_the_fallback():
    assert failing(scored=forecasts(early=4)) is None                               # 4 of 30: 0.133
    assert failing(scored=forecasts(early=5)) == "early_returns"                    # 5 of 30: 0.167
    assert failing(scored=forecasts(entries=29)) == "early_returns"


def test_a_drift_alone_returns_to_the_fallback_and_heals():
    # Sixty gaps, the last ten in doubt: three wrong are 6 of the last 20 answers (0.70), 6 of 120 in all (0.95).
    drifted = forecasts(sure=60, wrong=(52, 55, 58))
    assert model.proven(drifted, 15, 30) and failing(scored=drifted) == "drift"
    now, since = model.drift(drifted)
    assert now and since == 58.0                            # the window first held six wrong when gap 58 was answered
    healed = forecasts(sure=75, wrong=(52, 55, 58))
    assert model.drift(healed) == (False, 58.0) and failing(scored=healed) is None


def test_each_horizon_answers_for_itself():
    scored = [Scored(0.0, 15, 0.95, 0.5, True)] * 20 + [Scored(0.0, 60, 0.95, 0.5, n > 3) for n in range(20)]
    assert model.proven(scored, 15) and not model.proven(scored, 60) and not model.proven(scored, 30)
    assert model.reliability(scored, (60,)) == (20, 16)


def test_survival_is_scaled_down_by_what_did_not_come_true_and_never_up():
    # Said 0.9 and 1.0, one came true: 1/1.9. Forecasts under 0.8 do not count.
    scored = [Scored(0.0, 15, 0.9, 0.5, True), Scored(0.0, 15, 1.0, 0.5, False), Scored(0.0, 15, 0.5, 0.5, False)]
    assert model.scale(scored, 15) == pytest.approx(1 / 1.9)
    assert model.scale(scored[:1], 15) == 1.0 and model.scale([], 15) == 1.0
