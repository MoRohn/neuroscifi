"""acceptance/mcs/stats.py: hand-computed cases for every function, the Student t quantile against tabulated values
(df 2..200, six levels), the draft's minimum detectable effects (evaluation.md 6.2) against exact values, and
properties (instance order, a no-op arm, bounds around the mean, MDE falling with n)."""
import ast
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pytest

from neuroscifi.acceptance.mcs import stats

ROOT = Path(__file__).resolve().parents[2]
MCS = ROOT / "src" / "neuroscifi" / "acceptance" / "mcs"

# Student t quantiles, 6 decimals, df = 2..200 in order (10 per row). Generated once from scipy.stats.t.ppf and
# checked against mpmath's inverse of the regularized incomplete beta (largest difference 2.8e-14); neither is a
# dependency, so the values are written out here.
T_TABLE = {
    0.9: """
        1.885618 1.637744 1.533206 1.475884 1.439756 1.414924 1.396815 1.383029 1.372184 1.363430
        1.356217 1.350171 1.345030 1.340606 1.336757 1.333379 1.330391 1.327728 1.325341 1.323188
        1.321237 1.319460 1.317836 1.316345 1.314972 1.313703 1.312527 1.311434 1.310415 1.309464
        1.308573 1.307737 1.306952 1.306212 1.305514 1.304854 1.304230 1.303639 1.303077 1.302543
        1.302035 1.301552 1.301090 1.300649 1.300228 1.299825 1.299439 1.299069 1.298714 1.298373
        1.298045 1.297730 1.297426 1.297134 1.296853 1.296581 1.296319 1.296066 1.295821 1.295585
        1.295356 1.295134 1.294920 1.294712 1.294511 1.294315 1.294126 1.293942 1.293763 1.293589
        1.293421 1.293256 1.293097 1.292941 1.292790 1.292643 1.292500 1.292360 1.292224 1.292091
        1.291961 1.291835 1.291711 1.291591 1.291473 1.291358 1.291246 1.291136 1.291029 1.290924
        1.290821 1.290721 1.290623 1.290527 1.290432 1.290340 1.290250 1.290161 1.290075 1.289990
        1.289907 1.289825 1.289745 1.289666 1.289589 1.289514 1.289439 1.289367 1.289295 1.289225
        1.289156 1.289088 1.289022 1.288957 1.288892 1.288829 1.288767 1.288706 1.288646 1.288587
        1.288529 1.288472 1.288416 1.288361 1.288307 1.288253 1.288200 1.288149 1.288098 1.288047
        1.287998 1.287949 1.287901 1.287854 1.287807 1.287762 1.287716 1.287672 1.287628 1.287585
        1.287542 1.287500 1.287458 1.287417 1.287377 1.287337 1.287298 1.287259 1.287221 1.287183
        1.287146 1.287109 1.287073 1.287037 1.287002 1.286967 1.286933 1.286899 1.286865 1.286832
        1.286799 1.286767 1.286735 1.286703 1.286672 1.286641 1.286611 1.286581 1.286551 1.286522
        1.286493 1.286464 1.286436 1.286408 1.286380 1.286353 1.286326 1.286299 1.286272 1.286246
        1.286220 1.286195 1.286169 1.286144 1.286120 1.286095 1.286071 1.286047 1.286023 1.286000
        1.285976 1.285953 1.285931 1.285908 1.285886 1.285864 1.285842 1.285820 1.285799
    """,
    0.95: """
        2.919986 2.353363 2.131847 2.015048 1.943180 1.894579 1.859548 1.833113 1.812461 1.795885
        1.782288 1.770933 1.761310 1.753050 1.745884 1.739607 1.734064 1.729133 1.724718 1.720743
        1.717144 1.713872 1.710882 1.708141 1.705618 1.703288 1.701131 1.699127 1.697261 1.695519
        1.693889 1.692360 1.690924 1.689572 1.688298 1.687094 1.685954 1.684875 1.683851 1.682878
        1.681952 1.681071 1.680230 1.679427 1.678660 1.677927 1.677224 1.676551 1.675905 1.675285
        1.674689 1.674116 1.673565 1.673034 1.672522 1.672029 1.671553 1.671093 1.670649 1.670219
        1.669804 1.669402 1.669013 1.668636 1.668271 1.667916 1.667572 1.667239 1.666914 1.666600
        1.666294 1.665996 1.665707 1.665425 1.665151 1.664885 1.664625 1.664371 1.664125 1.663884
        1.663649 1.663420 1.663197 1.662978 1.662765 1.662557 1.662354 1.662155 1.661961 1.661771
        1.661585 1.661404 1.661226 1.661052 1.660881 1.660715 1.660551 1.660391 1.660234 1.660081
        1.659930 1.659782 1.659637 1.659495 1.659356 1.659219 1.659085 1.658953 1.658824 1.658697
        1.658573 1.658450 1.658330 1.658212 1.658096 1.657982 1.657870 1.657759 1.657651 1.657544
        1.657439 1.657336 1.657235 1.657135 1.657037 1.656940 1.656845 1.656752 1.656659 1.656569
        1.656479 1.656391 1.656305 1.656219 1.656135 1.656052 1.655970 1.655890 1.655811 1.655732
        1.655655 1.655579 1.655504 1.655430 1.655357 1.655285 1.655215 1.655145 1.655076 1.655007
        1.654940 1.654874 1.654808 1.654744 1.654680 1.654617 1.654555 1.654494 1.654433 1.654373
        1.654314 1.654256 1.654198 1.654141 1.654085 1.654029 1.653974 1.653920 1.653866 1.653813
        1.653761 1.653709 1.653658 1.653607 1.653557 1.653508 1.653459 1.653411 1.653363 1.653316
        1.653269 1.653223 1.653177 1.653132 1.653087 1.653043 1.652999 1.652956 1.652913 1.652871
        1.652829 1.652787 1.652746 1.652705 1.652665 1.652625 1.652586 1.652547 1.652508
    """,
    0.975: """
        4.302653 3.182446 2.776445 2.570582 2.446912 2.364624 2.306004 2.262157 2.228139 2.200985
        2.178813 2.160369 2.144787 2.131450 2.119905 2.109816 2.100922 2.093024 2.085963 2.079614
        2.073873 2.068658 2.063899 2.059539 2.055529 2.051831 2.048407 2.045230 2.042272 2.039513
        2.036933 2.034515 2.032245 2.030108 2.028094 2.026192 2.024394 2.022691 2.021075 2.019541
        2.018082 2.016692 2.015368 2.014103 2.012896 2.011741 2.010635 2.009575 2.008559 2.007584
        2.006647 2.005746 2.004879 2.004045 2.003241 2.002465 2.001717 2.000995 2.000298 1.999624
        1.998972 1.998341 1.997730 1.997138 1.996564 1.996008 1.995469 1.994945 1.994437 1.993943
        1.993464 1.992997 1.992543 1.992102 1.991673 1.991254 1.990847 1.990450 1.990063 1.989686
        1.989319 1.988960 1.988610 1.988268 1.987934 1.987608 1.987290 1.986979 1.986675 1.986377
        1.986086 1.985802 1.985523 1.985251 1.984984 1.984723 1.984467 1.984217 1.983972 1.983731
        1.983495 1.983264 1.983038 1.982815 1.982597 1.982383 1.982173 1.981967 1.981765 1.981567
        1.981372 1.981180 1.980992 1.980808 1.980626 1.980448 1.980272 1.980100 1.979930 1.979764
        1.979600 1.979439 1.979280 1.979124 1.978971 1.978820 1.978671 1.978524 1.978380 1.978239
        1.978099 1.977961 1.977826 1.977692 1.977561 1.977431 1.977304 1.977178 1.977054 1.976931
        1.976811 1.976692 1.976575 1.976460 1.976346 1.976233 1.976122 1.976013 1.975905 1.975799
        1.975694 1.975590 1.975488 1.975387 1.975288 1.975189 1.975092 1.974996 1.974902 1.974808
        1.974716 1.974625 1.974535 1.974446 1.974358 1.974271 1.974185 1.974100 1.974017 1.973934
        1.973852 1.973771 1.973691 1.973612 1.973534 1.973457 1.973381 1.973305 1.973231 1.973157
        1.973084 1.973012 1.972941 1.972870 1.972800 1.972731 1.972663 1.972595 1.972528 1.972462
        1.972396 1.972332 1.972268 1.972204 1.972141 1.972079 1.972017 1.971957 1.971896
    """,
    0.99: """
        6.964557 4.540703 3.746947 3.364930 3.142668 2.997952 2.896459 2.821438 2.763769 2.718079
        2.680998 2.650309 2.624494 2.602480 2.583487 2.566934 2.552380 2.539483 2.527977 2.517648
        2.508325 2.499867 2.492159 2.485107 2.478630 2.472660 2.467140 2.462021 2.457262 2.452824
        2.448678 2.444794 2.441150 2.437723 2.434494 2.431447 2.428568 2.425841 2.423257 2.420803
        2.418470 2.416250 2.414134 2.412116 2.410188 2.408345 2.406581 2.404892 2.403272 2.401718
        2.400225 2.398790 2.397410 2.396081 2.394801 2.393568 2.392377 2.391229 2.390119 2.389047
        2.388011 2.387008 2.386037 2.385097 2.384186 2.383302 2.382446 2.381615 2.380807 2.380024
        2.379262 2.378522 2.377802 2.377102 2.376420 2.375757 2.375111 2.374482 2.373868 2.373270
        2.372687 2.372119 2.371564 2.371022 2.370493 2.369977 2.369472 2.368979 2.368497 2.368026
        2.367566 2.367115 2.366674 2.366243 2.365821 2.365407 2.365002 2.364606 2.364217 2.363837
        2.363464 2.363098 2.362739 2.362388 2.362043 2.361704 2.361372 2.361046 2.360726 2.360412
        2.360104 2.359801 2.359504 2.359212 2.358924 2.358642 2.358365 2.358093 2.357825 2.357561
        2.357302 2.357047 2.356797 2.356550 2.356307 2.356069 2.355834 2.355602 2.355375 2.355150
        2.354930 2.354712 2.354498 2.354287 2.354079 2.353875 2.353673 2.353474 2.353278 2.353085
        2.352895 2.352707 2.352522 2.352340 2.352160 2.351983 2.351808 2.351635 2.351465 2.351297
        2.351131 2.350967 2.350806 2.350646 2.350489 2.350334 2.350180 2.350029 2.349880 2.349732
        2.349586 2.349442 2.349300 2.349160 2.349021 2.348884 2.348749 2.348615 2.348483 2.348352
        2.348223 2.348096 2.347970 2.347845 2.347722 2.347600 2.347479 2.347360 2.347243 2.347126
        2.347011 2.346897 2.346785 2.346673 2.346563 2.346454 2.346346 2.346240 2.346134 2.346030
        2.345926 2.345824 2.345723 2.345623 2.345524 2.345425 2.345328 2.345232 2.345137
    """,
    0.995: """
        9.924843 5.840909 4.604095 4.032143 3.707428 3.499483 3.355387 3.249836 3.169273 3.105807
        3.054540 3.012276 2.976843 2.946713 2.920782 2.898231 2.878440 2.860935 2.845340 2.831360
        2.818756 2.807336 2.796940 2.787436 2.778715 2.770683 2.763262 2.756386 2.749996 2.744042
        2.738481 2.733277 2.728394 2.723806 2.719485 2.715409 2.711558 2.707913 2.704459 2.701181
        2.698066 2.695102 2.692278 2.689585 2.687013 2.684556 2.682204 2.679952 2.677793 2.675722
        2.673734 2.671823 2.669985 2.668216 2.666512 2.664870 2.663287 2.661759 2.660283 2.658857
        2.657479 2.656145 2.654854 2.653604 2.652394 2.651220 2.650081 2.648977 2.647905 2.646863
        2.645852 2.644869 2.643913 2.642983 2.642078 2.641198 2.640340 2.639505 2.638691 2.637897
        2.637123 2.636369 2.635632 2.634914 2.634212 2.633527 2.632858 2.632204 2.631565 2.630940
        2.630330 2.629732 2.629148 2.628576 2.628016 2.627468 2.626931 2.626405 2.625891 2.625386
        2.624891 2.624407 2.623932 2.623465 2.623008 2.622560 2.622120 2.621688 2.621265 2.620849
        2.620440 2.620039 2.619645 2.619258 2.618878 2.618504 2.618137 2.617776 2.617421 2.617072
        2.616729 2.616392 2.616060 2.615733 2.615412 2.615096 2.614785 2.614479 2.614177 2.613880
        2.613588 2.613300 2.613017 2.612738 2.612463 2.612192 2.611925 2.611662 2.611403 2.611147
        2.610895 2.610647 2.610402 2.610161 2.609923 2.609688 2.609456 2.609228 2.609003 2.608780
        2.608561 2.608344 2.608131 2.607920 2.607712 2.607506 2.607304 2.607103 2.606906 2.606711
        2.606518 2.606328 2.606140 2.605954 2.605770 2.605589 2.605410 2.605233 2.605058 2.604886
        2.604715 2.604546 2.604379 2.604215 2.604052 2.603891 2.603731 2.603574 2.603418 2.603264
        2.603112 2.602961 2.602813 2.602665 2.602520 2.602376 2.602233 2.602092 2.601952 2.601814
        2.601678 2.601543 2.601409 2.601276 2.601145 2.601016 2.600887 2.600760 2.600634
    """,
    0.99875: """
        19.962480 9.464900 6.758253 5.604165 4.980694 4.594638 4.333550 4.145789 4.004530 3.894532
        3.806518 3.734536 3.674594 3.623918 3.580522 3.542949 3.510104 3.481151 3.455438 3.432452
        3.411782 3.393095 3.376119 3.360631 3.346443 3.333398 3.321365 3.310229 3.299894 3.290276
        3.281305 3.272916 3.265055 3.257674 3.250729 3.244184 3.238005 3.232162 3.226628 3.221380
        3.216396 3.211656 3.207143 3.202842 3.198737 3.194815 3.191065 3.187476 3.184036 3.180738
        3.177573 3.174532 3.171608 3.168796 3.166088 3.163479 3.160964 3.158537 3.156195 3.153932
        3.151745 3.149630 3.147584 3.145603 3.143684 3.141824 3.140021 3.138272 3.136574 3.134926
        3.133325 3.131770 3.130258 3.128787 3.127357 3.125964 3.124609 3.123288 3.122002 3.120749
        3.119526 3.118335 3.117172 3.116037 3.114930 3.113848 3.112792 3.111761 3.110752 3.109767
        3.108803 3.107861 3.106939 3.106038 3.105155 3.104291 3.103445 3.102617 3.101805 3.101010
        3.100231 3.099468 3.098719 3.097985 3.097265 3.096559 3.095866 3.095187 3.094520 3.093865
        3.093222 3.092591 3.091971 3.091362 3.090763 3.090175 3.089598 3.089030 3.088472 3.087923
        3.087384 3.086853 3.086331 3.085818 3.085312 3.084815 3.084326 3.083845 3.083371 3.082905
        3.082445 3.081993 3.081548 3.081109 3.080677 3.080251 3.079832 3.079419 3.079011 3.078610
        3.078214 3.077824 3.077440 3.077061 3.076687 3.076318 3.075954 3.075596 3.075242 3.074893
        3.074549 3.074209 3.073873 3.073542 3.073216 3.072893 3.072575 3.072261 3.071951 3.071644
        3.071342 3.071043 3.070748 3.070457 3.070169 3.069884 3.069604 3.069326 3.069052 3.068781
        3.068513 3.068248 3.067987 3.067728 3.067473 3.067220 3.066970 3.066723 3.066479 3.066238
        3.065999 3.065763 3.065530 3.065299 3.065070 3.064844 3.064621 3.064400 3.064181 3.063964
        3.063750 3.063538 3.063329 3.063121 3.062916 3.062712 3.062511 3.062312 3.062115
    """,
}

# Exact minimum detectable effects k = MDE / sigma_d (paired t, power 0.8), from the non-central t integrated with
# mpmath at 30 digits (both rejection tails when two-sided). The draft (evaluation.md 6.2) printed these to two
# decimals; two of its 35 cells are off by one in the second decimal: 0.0125 at n = 20 (0.8146, printed 0.82) and
# one-sided 0.05 at n = 60 (0.3247, printed 0.33).
EXACT_MDE = {
    (0.05, 2): (3.2640435, 1.6819970, 0.99600137, 0.66044165, 0.45425694, 0.36770432, 0.28291263),
    (0.0125, 2): (6.5460467, 2.4767904, 1.2842966, 0.81459142, 0.55017498, 0.44287704, 0.3392958),
    (0.01, 2): (7.3198923, 2.6289738, 1.3320321, 0.83844499, 0.56454789, 0.45402424, 0.34758794),
    (0.0025, 2): (14.646711, 3.7758963, 1.6430195, 0.98377424, 0.64939606, 0.51916209, 0.3956543),
    (0.05, 1): (2.2972748, 1.3594180, 0.85283751, 0.57691700, 0.40015071, 0.32474852, 0.25036435),
}
MDE_N = (3, 5, 10, 20, 40, 60, 100)
DRAFT_MDE = {    # evaluation.md 6.2 as printed
    (0.05, 2): (3.26, 1.68, 1.00, 0.66, 0.45, 0.37, 0.28),
    (0.0125, 2): (6.55, 2.48, 1.28, 0.82, 0.55, 0.44, 0.34),
    (0.01, 2): (7.32, 2.63, 1.33, 0.84, 0.565, 0.45, 0.35),
    (0.0025, 2): (14.65, 3.78, 1.64, 0.98, 0.65, 0.52, 0.40),
    (0.05, 1): (2.30, 1.36, 0.85, 0.58, 0.40, 0.33, 0.25),
}


# ---- Student t -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("level", sorted(T_TABLE))
def test_the_t_quantile_matches_the_table_to_better_than_four_decimals(level):
    table = [float(v) for v in T_TABLE[level].split()]
    assert len(table) == 199
    worst = max(abs(stats.t_quantile(level, df) - want) for df, want in zip(range(2, 201), table))
    assert worst < 1e-6                                     # the table's own rounding is 5e-7


def test_the_t_distribution_matches_its_closed_forms():
    for x in (-7.5, -1.0, -0.1, 0.0, 0.3, 2.0, 40.0):
        assert stats.t_cdf(x, 1) == pytest.approx(0.5 + math.atan(x) / math.pi, abs=1e-14)          # Cauchy
        assert stats.t_cdf(x, 2) == pytest.approx(0.5 + x / (2 * math.sqrt(2 + x * x)), abs=1e-14)
    for p in (0.6, 0.9, 0.975, 0.99875):                    # df 2: x = (2p - 1) / sqrt(2 p (1 - p))
        assert stats.t_quantile(p, 2) == pytest.approx((2 * p - 1) / math.sqrt(2 * p * (1 - p)), rel=1e-12)
        assert stats.t_quantile(1 - p, 7) == -stats.t_quantile(p, 7)
    assert stats.t_quantile(0.5, 9) == 0.0
    assert stats.t_cdf(stats.t_quantile(0.995, 37.5), 37.5) == pytest.approx(0.995, abs=1e-14)


# ---- power and minimum detectable effect -----------------------------------------------------------------------------

@pytest.mark.parametrize("key", sorted(EXACT_MDE))
def test_minimum_detectable_effects_are_exact(key):
    alpha, sides = key
    for n, want in zip(MDE_N, EXACT_MDE[key]):
        assert stats.minimum_detectable_effect(n, alpha, 0.8, sides) == pytest.approx(want, abs=2e-6), (n, key)


def test_the_drafts_factors_three_twenty_six_to_point_forty_five_are_right():
    got = [round(stats.minimum_detectable_effect(n, 0.05), 2) for n in (3, 5, 10, 20, 40)]
    assert got == [3.26, 1.68, 1.00, 0.66, 0.45]
    wrong = {(key, n) for key in DRAFT_MDE for n, printed, exact in zip(MDE_N, DRAFT_MDE[key], EXACT_MDE[key])
             if round(exact, 3 if printed == 0.565 else 2) != printed}
    assert wrong == {((0.0125, 2), 20), ((0.05, 1), 60)}


def test_power_is_the_level_at_no_effect_and_the_known_value_at_n_10():
    assert stats.paired_power(0.0, 10, 0.05) == pytest.approx(0.05, abs=1e-12)
    assert stats.paired_power(0.0, 3, 0.01, sides=1) == pytest.approx(0.01, abs=1e-12)
    # mpmath at 30 digits: 0.803096856632721769 (both tails; R's power.t.test(n = 10, delta = 1, type =
    # "one.sample", strict = TRUE))
    assert stats.paired_power(1.0, 10, 0.05) == pytest.approx(0.803096856632721769, abs=1e-10)


def test_instances_needed_reproduces_the_drafts_seed_table():
    ratios = (1.5, 1.0, 0.75, 0.6, 0.5, 0.4, 0.3)
    assert [stats.instances_needed(r, 0.05) for r in ratios] == [6, 10, 16, 24, 34, 52, 90]
    assert [stats.instances_needed(r, 0.01) for r in ratios] == [9, 16, 25, 36, 51, 77, 134]
    assert [stats.instances_needed(r, 0.0025) for r in ratios] == [12, 20, 32, 47, 65, 98, 171]
    assert [stats.instances_needed(r, 0.05, sides=1) for r in ratios] == [5, 8, 13, 19, 27, 41, 71]


def test_instances_needed_is_the_inverse_of_the_mde():
    for effect in (0.37, 0.9, 2.2):
        n = stats.instances_needed(effect, 0.01)
        assert stats.paired_power(effect, n, 0.01) >= 0.8 > stats.paired_power(effect, n - 1, 0.01)
        assert stats.minimum_detectable_effect(n, 0.01) <= effect < stats.minimum_detectable_effect(n - 1, 0.01)


def test_the_mde_falls_as_instances_are_added():
    for alpha, sides in ((0.05, 2), (0.0025, 2), (0.05, 1)):
        ks = [stats.minimum_detectable_effect(n, alpha, 0.8, sides) for n in (2, 3, 4, 6, 9, 15, 30, 70, 150)]
        assert all(a > b for a, b in zip(ks, ks[1:]))


# ---- paired differences and bounds -----------------------------------------------------------------------------------

def test_paired_differences_are_on_common_instances_in_instance_order():
    d = stats.paired_differences({"b": 3.0, "a": 1.5, "c": 0.0}, {"c": 1.0, "a": 1.0, "b": 1.0})
    assert d.tolist() == [0.5, 2.0, -1.0]
    with pytest.raises(ValueError, match="one arm only: d"):
        stats.paired_differences({"a": 1.0, "d": 2.0}, {"a": 1.0})
    with pytest.raises(ValueError, match="no instances"):
        stats.paired_differences({}, {})
    with pytest.raises(TypeError):
        stats.paired_differences([1.0], [1.0])


def test_summary_and_t_bounds_by_hand():
    s = stats.summary([1, 2, 3, 4])
    assert s["n"] == 4 and s["mean"] == 2.5
    assert s["sd"] == pytest.approx(math.sqrt(5 / 3), abs=1e-15)
    assert s["se"] == pytest.approx(math.sqrt(5 / 3) / 2, abs=1e-15)
    t975, t95 = 3.182446305284263, 2.353363434801823        # tabulated, df 3
    lo, hi = stats.t_bounds([1, 2, 3, 4], 0.95)
    assert lo == pytest.approx(2.5 - t975 * s["se"], abs=1e-12) and hi == pytest.approx(2.5 + t975 * s["se"], abs=1e-12)
    lo, hi = stats.t_bounds([4, 3, 2, 1], 0.95, "lower")
    assert lo == pytest.approx(2.5 - t95 * s["se"], abs=1e-12) and hi == math.inf
    lo, hi = stats.t_bounds([1, 2, 3, 4], 0.95, "upper")
    assert lo == -math.inf and hi == pytest.approx(2.5 + t95 * s["se"], abs=1e-12)


def test_the_bootstrap_bounds_by_hand_on_a_skewed_sample():
    # d = 0, 0, 0, 3: a resampled mean is 3K/4 with K ~ Binomial(4, 1/4), so P(0) = .3164, P(.75) = .4219,
    # P(1.5) = .2109, P(2.25) = .0469, P(3) = .0039.
    d = [0.0, 3.0, 0.0, 0.0]
    # percentile: the 0.3 quantile is 0 (P(0) = .3164 > .3); the 0.9 quantile is 1.5 (.7383 < .9 < .9492)
    assert stats.bootstrap_bounds(d, 0.7, "lower", method="percentile")[0] == 0.0
    assert stats.bootstrap_bounds(d, 0.9, "upper", method="percentile")[1] == 1.5
    # BCa: z0 = Phi^-1(.3164 + .4219 / 2) = 0.0685; jackknife u = -.25, -.25, -.25, .75, acceleration
    # .375 / (6 * .75^1.5) = 0.0962; the 0.3 level moves to Phi(z0 + (z0 - .5244) / (1 + .0962 * .4559)) = .356,
    # whose quantile is 0.75
    assert stats.bootstrap_bounds(d, 0.7, "lower", method="bca")[0] == 0.75


def test_the_conservative_bound_is_the_wider_of_t_and_bca():
    rng = np.random.default_rng(7)
    d = rng.lognormal(0.0, 1.0, 25) - 1.0
    t_lo, t_hi = stats.t_bounds(d, 0.95)
    b_lo, b_hi = stats.bootstrap_bounds(d, 0.95, seed=3)
    assert stats.conservative_bounds(d, 0.95, seed=3) == (min(t_lo, b_lo), max(t_hi, b_hi))
    assert (t_lo, t_hi) != (b_lo, b_hi)


def test_bootstrap_bounds_depend_on_the_seed_only_as_stated():
    d = np.random.default_rng(1).normal(0.1, 1.0, 30)
    assert stats.bootstrap_bounds(d, seed=5) == stats.bootstrap_bounds(d, seed=5)
    assert stats.bootstrap_bounds(d, seed=5) != stats.bootstrap_bounds(d, seed=6)


# ---- properties ------------------------------------------------------------------------------------------------------

def test_results_do_not_depend_on_instance_order():
    rng = np.random.default_rng(11)
    cand = {f"i{k}": float(v) for k, v in enumerate(rng.normal(0.2, 1.0, 23))}
    comp = {f"i{k}": float(v) for k, v in enumerate(rng.normal(0.0, 1.0, 23))}
    keys = list(cand)
    rng.shuffle(keys)
    d1 = stats.paired_differences(cand, comp)
    d2 = stats.paired_differences({k: cand[k] for k in keys}, {k: comp[k] for k in reversed(keys)})
    assert d1.tolist() == d2.tolist()
    perm = rng.permutation(d1.size)
    for f in (stats.summary, stats.t_bounds, stats.bootstrap_bounds, stats.conservative_bounds,
              lambda x: stats.bootstrap_bounds(x, method="percentile"), lambda x: stats.superiority(x, 0.01)):
        assert f(d1) == f(d1[perm])
    p = rng.uniform(0, 1, 40).round(2)
    y = (rng.uniform(0, 1, 40) < p).astype(int)
    perm = rng.permutation(40)
    for f in (stats.brier, stats.log_loss, stats.murphy, lambda a, b: stats.murphy(a, b, bins=4),
              stats.calibration_error, lambda a, b: stats.calibration_error(a, b, 5, debiased=True)):
        assert f(p, y) == f(p[perm], y[perm])
    one, two = stats.risk_coverage(p, y), stats.risk_coverage(p[perm], y[perm])
    assert one["aurc"] == two["aurc"] and one["risk"].tolist() == two["risk"].tolist()


def test_a_no_op_arm_differs_by_exactly_zero_everywhere():
    rng = np.random.default_rng(5)
    arm = {k: float(v) for k, v in enumerate(rng.normal(0.4, 0.3, 17))}
    d = stats.paired_differences(arm, dict(arm))
    assert d.tolist() == [0.0] * 17
    assert stats.summary(d)["mean"] == 0.0 and stats.summary(d)["sd"] == 0.0
    for method in ("t", "bca", "percentile", "conservative"):
        assert stats._bounds(d, 0.95, "two", method, 1000, 0) == (0.0, 0.0)
    result = stats.superiority(d, 0.01)
    assert (result["estimate"], result["lower"], result["upper"], result["passed"]) == (0.0, 0.0, 0.0, False)


def test_bounds_contain_the_mean():
    rng = np.random.default_rng(2)
    for _ in range(25):
        n = int(rng.integers(2, 40))
        d = rng.standard_t(3, n) * rng.uniform(0.01, 5) + rng.normal()
        mean = stats.summary(d)["mean"]
        for level in (0.8, 0.95, 0.9975):
            for side in ("two", "lower", "upper"):
                for bounds in (stats.t_bounds(d, level, side), stats.conservative_bounds(d, level, side, resamples=500)):
                    assert bounds[0] <= mean <= bounds[1]


# ---- tests against a margin and the alpha split ----------------------------------------------------------------------

def test_superiority_and_non_inferiority_by_hand():
    t95 = 2.353363434801823
    up = stats.superiority([1, 2, 3, 4], 0.05, method="t")
    assert up["lower"] == pytest.approx(2.5 - t95 * math.sqrt(5 / 3) / 2) and up["passed"] is True
    assert stats.superiority([1, 2, 3, 4], 0.05, 1.0, method="t")["passed"] is False      # lower 0.981 < 1
    d = [-1.0, -0.5, 0.0, 0.5]                     # mean -0.25, se 0.3227, lower -1.0095
    assert stats.non_inferiority(d, 0.05, 1.0, method="t")["passed"] is False
    assert stats.non_inferiority(d, 0.05, 1.1, method="t")["passed"] is True
    with pytest.raises(ValueError):
        stats.non_inferiority(d, 0.05, 0.0)
    with pytest.raises(ValueError):
        stats.superiority(d, 0.6)


def opened(look, mechanism="M1"):
    return {"event": "open", "look": look, "mechanism": mechanism, "digest": look * 4}


def test_the_alpha_split_and_the_rule_that_every_open_line_spends_a_look():
    assert stats.split_alpha() == 0.0125 == stats.PER_COMPARISON
    assert stats.look_alphas() == (0.01, 0.0025) == (stats.FIRST_LOOK, stats.RELOOK)
    assert stats.next_look_alpha([], "M1") == 0.01
    # an open line spends whatever followed it: abandoned, never closed, void, completed (critique2.md MAJOR 7)
    for after in ([{"event": "abandon", "opens": "M1-L1" * 4}], [], [{"event": "void", "opens": "M1-L1" * 4}],
                  [{"event": "complete", "opens": "M1-L1" * 4}]):
        assert stats.next_look_alpha([opened("M1-L1"), *after], "M1") == 0.0025
    # other mechanisms and replications spend nothing of this mechanism's level
    assert stats.next_look_alpha([opened("M2-L1", "M2"), opened("M1-L1-R1")], "M1") == 0.01
    with pytest.raises(ValueError, match="spent"):
        stats.next_look_alpha([opened("M1-L1"), {"event": "abandon"}, opened("M1-L2")], "M1")
    for bad in ([{"look": "M1-L1"}], [{"event": "open", "look": "M1-L1"}], ["open"]):
        with pytest.raises(ValueError):
            stats.next_look_alpha(bad, "M1")
    with pytest.raises(TypeError):
        stats.next_look_alpha({"event": "open"}, "M1")
    with pytest.raises(ValueError):
        stats.look_alphas(0.01, 0.0125)


def test_a_gain_powered_at_delta_is_shown_at_most_half_the_time_and_n_is_powered_at_two_delta():
    """critique2.md CRITICAL 3, reproduced: spread 0.02 (taken as 1.2 x 0.02), delta 0.005, two-sided 0.01."""
    m = 0.005 / (1.2 * 0.02)
    assert stats.instances_for_gain(0.005, 0.02, powered_at=1.0) == 273
    assert stats.instances_for_gain(0.005, 0.02) == 71 and stats.instances_for_gain(0.005, 0.01) == 21
    assert stats.paired_power(m, 273, 0.01) == pytest.approx(0.80, abs=0.01)      # the t test alone looks fine ...
    assert stats.gain_power(m, m, 273, 0.01) <= 0.5                                # ... the verdict's conjunction not
    assert stats.gain_power(2 * m, m, 71, 0.01) == pytest.approx(0.8028, abs=1e-3)
    assert NormalDist().cdf(math.sqrt(71) * m) == pytest.approx(0.9604, abs=1e-4)    # P(estimate >= delta)
    # minimum 0 is the upper tail of the t test exactly; a larger minimum never raises the probability
    assert stats.gain_power(0.4, 0.0, 30, 0.05, 1) == pytest.approx(stats.paired_power(0.4, 30, 0.05, 1), abs=1e-12)
    assert stats.gain_power(0.4, 0.3, 30, 0.05) <= stats.gain_power(0.4, 0.0, 30, 0.05)
    for bad in (lambda: stats.gain_power(0.4, -0.1, 30, 0.05), lambda: stats.instances_for_gain(0.0, 0.02),
                lambda: stats.instances_for_gain(0.005, -1.0)):
        with pytest.raises(ValueError):
            bad()


# ---- proper scores and calibration -----------------------------------------------------------------------------------

def test_log_loss_and_brier_by_hand_with_clipping_stated():
    assert stats.log_loss([0.8, 0.3], [1, 0]) == pytest.approx(-(math.log(0.8) + math.log(0.7)) / 2, abs=1e-15)
    assert stats.brier([0.8, 0.3], [1, 0]) == pytest.approx(0.065, abs=1e-15)
    assert stats.log_loss([1.0, 0.0], [1, 1]) == pytest.approx(-(math.log(0.999) + math.log(0.001)) / 2, abs=1e-12)
    assert stats.clipped_count([1.0, 0.0, 0.5, 0.0005]) == 3
    with pytest.raises(ValueError):
        stats.log_loss([0.5], [1], eps=0)


def test_the_murphy_decomposition_by_hand():
    m = stats.murphy([0.2, 0.2, 0.8, 0.8], [0, 1, 1, 1])
    assert m["reliability"] == pytest.approx(0.065) and m["resolution"] == pytest.approx(0.0625)
    assert m["uncertainty"] == pytest.approx(0.1875) and m["brier"] == pytest.approx(0.19)
    assert m["within_bin"] == pytest.approx(0.0, abs=1e-15)
    b = stats.murphy([0.1, 0.2, 0.3, 0.4], [0, 0, 1, 1], bins=2)
    assert (b["reliability"], b["resolution"], b["uncertainty"]) == pytest.approx((0.2225, 0.25, 0.25))
    assert b["brier"] == pytest.approx(0.225) and b["within_bin"] == pytest.approx(0.0025)


def test_calibration_error_with_equal_mass_bins_and_its_debiased_form():
    assert stats.calibration_error([0.1, 0.2, 0.3, 0.4], [0, 0, 1, 1], bins=2) == pytest.approx(math.sqrt(0.2225))
    # one bin, forecast 0.5, outcomes 3 of 4: gap 0.25^2 = 0.0625, sampling variance 0.75 * 0.25 / 3 = 0.0625
    assert stats.calibration_error([0.5] * 4, [1, 1, 1, 0], bins=1) == pytest.approx(0.25)
    assert stats.calibration_error([0.5] * 4, [1, 1, 1, 0], bins=1, debiased=True) == 0.0
    with pytest.raises(ValueError, match="2 forecasts"):
        stats.calibration_error([0.5] * 4, [1, 1, 1, 0], bins=4, debiased=True)


def test_the_risk_coverage_curve_by_hand_ties_included():
    rc = stats.risk_coverage([0.7, 0.9, 0.8], [1, 1, 0])
    assert rc["coverage"].tolist() == pytest.approx([1 / 3, 2 / 3, 1.0])
    assert rc["risk"].tolist() == pytest.approx([0.0, 0.5, 1 / 3])
    assert rc["aurc"] == pytest.approx((0 + 0.5 + 1 / 3) / 3)
    tie = stats.risk_coverage([0.9, 0.9], [1, 0])
    assert tie["risk"].tolist() == [0.5, 0.5] and tie["aurc"] == 0.5


# ---- continual learning ----------------------------------------------------------------------------------------------

R = [[0.9, 0.2, 0.1],
     [0.95, 0.8, 0.3],
     [0.6, 0.7, 0.9]]


def test_continual_learning_metrics_by_hand():
    assert stats.average_incremental_accuracy(R) == pytest.approx((0.9 + 1.75 / 2 + 2.2 / 3) / 3)
    assert stats.average_incremental_accuracy(R, "cell") == pytest.approx(4.85 / 6)
    assert stats.backward_transfer(R) == pytest.approx(((0.6 - 0.9) + (0.7 - 0.8)) / 2)
    assert stats.forward_transfer(R, [0.5, 0.1, 0.2]) == pytest.approx(((0.2 - 0.1) + (0.3 - 0.2)) / 2)
    assert stats.forgetting(R) == pytest.approx(((0.95 - 0.6) + (0.8 - 0.7)) / 2)      # not -BWT: the peak counts


def test_the_upper_triangle_is_not_read_except_by_forward_transfer():
    nan = float("nan")
    gaps = [[0.9, 0.2, nan], [0.95, 0.8, 0.3], [0.6, 0.7, 0.9]]
    assert stats.backward_transfer(gaps) == stats.backward_transfer(R)
    assert stats.forgetting(gaps) == stats.forgetting(R)
    assert stats.average_incremental_accuracy(gaps) == stats.average_incremental_accuracy(R)
    with pytest.raises(ValueError, match="R\\[j-1, j\\]"):
        stats.forward_transfer([[0.9, nan], [0.5, 0.8]], [0.5, 0.5])
    with pytest.raises(ValueError):
        stats.backward_transfer([[0.9, 0.1], [1.2, 0.8]])
    with pytest.raises(ValueError):
        stats.backward_transfer([[0.9]])


def test_recovery_time_and_its_restricted_mean_by_hand():
    s = [1, 1, 0, 0, 1, 0, 1, 1, 1]
    assert stats.recovery_time(s, 2, 1.0) == (2, False)
    assert stats.recovery_time(s, 2, 1.0, hold=3) == (4, False)
    assert stats.recovery_time([1, 0, 0, 1, 1], 1, 1.0, hold=3) == (4, True)       # a run cut by the end
    assert stats.recovery_time([0.4, 0.9], 0, 0.8) == (1, False)
    # Kaplan-Meier: recoveries at 2 and 4, one censored at 6; S = 1, 2/3, 1/3: area 2 + 2 * 2/3 + 6 * 1/3
    assert stats.restricted_mean([2, 4, 6], [False, False, True], 10) == pytest.approx(2 + 4 / 3 + 2)
    assert stats.restricted_mean([2, 4, 12], [0, 0, 0], 10) == pytest.approx((2 + 4 + 10) / 3)
    assert stats.restricted_mean([3, 3], [1, 1], 5) == 5.0


# ---- the look's own statistics: excess log loss, the bootstrap seed, ratios of sums, Holm ----------------------------

def test_the_excess_log_loss_by_hand_reading_and_stream_weighted():
    # KL(Bern(.2) || Bern(.5)) = .2 ln(.2/.5) + .8 ln(.8/.5); a forecast equal to the truth costs 0; q = 1 is clipped
    # to .999, so KL(Bern(.3) || Bern(.999)) = .3 ln(.3/.999) + .7 ln(.7/.001)
    a = 0.2 * math.log(0.4) + 0.8 * math.log(1.6)
    c = 0.3 * math.log(0.3 / 0.999) + 0.7 * math.log(0.7 / 0.001)
    assert a == pytest.approx(0.1927448, abs=1e-7) and c == pytest.approx(4.2248645, abs=1e-6)
    theta, q = [0.2, 0.1, 0.3], [0.5, 0.1, 1.0]
    assert stats.excess_log_loss(theta, q) == pytest.approx((a + 0.0 + c) / 3, abs=1e-15)
    assert stats.clipped_count(q) == 1
    # stream-weighted: the mean over streams of each stream's mean: ((a + 0) / 2 + c) / 2
    assert stats.excess_log_loss(theta, q, ["x", "x", "y"]) == pytest.approx((a / 2 + c) / 2, abs=1e-15)
    # a true probability of exactly 0 or 1 keeps only its other half; theta itself is never clipped
    assert stats.excess_log_loss([0.0, 1.0], [0.25, 0.25]) == pytest.approx((math.log(1 / 0.75) + math.log(4)) / 2,
                                                                           abs=1e-15)
    assert stats.excess_log_loss([0.37, 0.9], [0.37, 0.9]) == 0.0


def test_the_bootstrap_seed_is_the_first_eight_bytes_of_the_hash_of_seed_and_word():
    import hashlib
    seed = bytes(range(32))
    want = int.from_bytes(hashlib.sha256(bytes(range(32)) + b"bootstrap").digest()[:8], "big")
    assert stats.bootstrap_seed(seed) == want and 0 <= want < 2 ** 64
    assert stats.bootstrap_seed(bytes(32)) != want
    for bad in (b"short", "00" * 32):
        with pytest.raises(ValueError):
            stats.bootstrap_seed(bad)


def bounds(*args, **kw):
    out = stats.ratio_bounds(*args, **kw)
    return out["lower"], out["upper"]


def test_a_ratio_of_sums_and_its_paired_cluster_bootstrap_by_hand():
    # Two instances, (numerator, denominator): (1, 4) and (3, 2). The ratio of sums is 4/6; a resample of two is both
    # the first (P = 1/4: ratio 1/4), one of each (1/2: 4/6) or both the second (1/4: 3/2).
    cand = {"i1": (1, 4), "i2": (3, 2)}
    assert stats.ratio_of_sums(cand) == pytest.approx(4 / 6, abs=1e-15)
    assert bounds(cand, None, 0.9, method="percentile") == (0.25, 1.5)   # the 0.05 and 0.95 quantiles: the support's ends
    # paired with a comparator (2, 4), (3, 2) on the SAME resampled instances: the difference is -1/4 (both first),
    # 4/6 - 5/6 = -1/6 (one of each) or 0 (both second); unpaired resampling would also give -5/6 + 1/4 and others
    comp = {"i1": (2, 4), "i2": (3, 2)}
    assert stats.ratio_of_sums(cand, comp) == pytest.approx(-1 / 6, abs=1e-15)
    lo, hi = bounds(cand, comp, 0.9, method="percentile")
    assert lo == pytest.approx(-0.25, abs=1e-15) and hi == 0.0
    lo, hi = bounds(cand, comp, 0.4, method="percentile")              # the 0.3 and 0.7 quantiles: the middle
    assert lo == pytest.approx(-1 / 6, abs=1e-15) and hi == pytest.approx(-1 / 6, abs=1e-15)


def test_the_linearised_t_bound_of_a_rate_by_hand():
    # (a, b) = (1, 4), (3, 2), (2, 2): R = 6 / 8 = 0.75 and mean(b) = 8 / 3, so z_i = (a_i - 0.75 b_i) / (8/3) =
    # -0.75, 0.5625, 0.1875 (mean 0). sd = sqrt((0.5625 + 0.31640625 + 0.03515625) / 2) = sqrt(0.45703125) and
    # se = sd / sqrt(3); with t[0.975, df 2] = 4.302653 the two-sided 0.95 bounds are 0.75 -/+ 4.302653 se.
    cand = {"a": (1, 4), "b": (3, 2), "c": (2, 2)}
    se = math.sqrt(0.45703125) / math.sqrt(3)
    out = stats.ratio_bounds(cand, None, 0.95, method="t")
    assert out["estimate"] == 0.75 and out["bounded"] and (out["redrawn"], out["drawn"]) == (0, 0)
    assert out["lower"] == pytest.approx(0.75 - 4.302653 * se, abs=1e-6)
    assert out["upper"] == pytest.approx(0.75 + 4.302653 * se, abs=1e-6)
    # a difference of two arms: z is the difference of the arms' z. The comparator (2, 4), (2, 2), (2, 2): R' = 0.75,
    # z' = (2 - 3) / (8/3), (2 - 1.5) / (8/3), the same = -0.375, 0.1875, 0.1875; z - z' = -0.375, 0.375, 0 (sd 0.375)
    comp = {"a": (2, 4), "b": (2, 2), "c": (2, 2)}
    out = stats.ratio_bounds(cand, comp, 0.95, "lower", method="t")
    assert out["estimate"] == 0.0 and out["upper"] == math.inf
    assert out["lower"] == pytest.approx(-2.919986 * 0.375 / math.sqrt(3), abs=1e-6)     # t[0.95, df 2] = 2.919986


def test_a_rate_takes_the_more_conservative_of_the_t_and_the_bootstrap_bound():
    rng = np.random.default_rng(3)
    cand = {f"i{k:02d}": (float(rng.poisson(2)), float(rng.integers(1, 9))) for k in range(25)}
    comp = {k: (n + float(rng.integers(0, 2)), d) for k, (n, d) in cand.items()}
    t = stats.ratio_bounds(cand, comp, 0.95, method="t")
    b = stats.ratio_bounds(cand, comp, 0.95, method="bca", seed=8)
    both = stats.ratio_bounds(cand, comp, 0.95, seed=8)
    assert (both["lower"], both["upper"]) == (min(t["lower"], b["lower"]), max(t["upper"], b["upper"]))
    assert (t["lower"], t["upper"]) != (b["lower"], b["upper"]) and both["method"] == "conservative"
    assert both["drawn"] == stats.RESAMPLES and both["redrawn"] == 0


def test_with_unit_denominators_the_ratio_bootstrap_is_the_bootstrap_of_the_mean():
    # d = 0, 3, 0, 0 as in test_the_bootstrap_bounds_by_hand_on_a_skewed_sample: BCa lower bound at 0.7 is 0.75 and
    # the percentile upper bound at 0.9 is 1.5, computed there by hand
    counts = {"a": (0.0, 1), "b": (3.0, 1), "c": (0.0, 1), "d": (0.0, 1)}
    assert bounds(counts, None, 0.7, "lower", method="bca")[0] == 0.75
    assert bounds(counts, None, 0.9, "upper", method="percentile")[1] == 1.5
    assert bounds(counts, None, 0.9, "upper")[0] == -math.inf
    # the acceleration's sign shows in the upper tail: the 0.94 level (z = 1.5548) moves to Phi(z0 + (z0 + z) /
    # (1 - .0962 (z0 + z))) = Phi(1.9925) = .9768, past P(K <= 2) = .9492, so the bound is 2.25 (the percentile
    # bound is 1.5); with the sign turned it would move to Phi(1.4725) = .9296 and stay at 1.5
    assert bounds(counts, None, 0.94, "upper", method="bca")[1] == 2.25
    assert bounds(counts, None, 0.94, "upper", method="percentile")[1] == 1.5


def test_resamples_drawn_again_are_counted_and_too_many_or_too_few_instances_give_no_bound():
    # (0, 0) contributes nothing. Of three instances one carries no denominator: a resample of three has none with
    # probability (1/3)^3 = 1/27, so about 10,000 / 26 = 385 are drawn again (3.7 % < 5 %), and every defined
    # resample has ratio exactly 1/2
    three = {"a": (0, 0), "b": (1, 2), "c": (2, 4)}
    out = stats.ratio_bounds(three, None, 0.95, method="percentile")
    assert (out["lower"], out["upper"], out["bounded"]) == (0.5, 0.5, True)
    assert 300 < out["redrawn"] < 470 and out["drawn"] == 10_000 + out["redrawn"]
    # two of four carry none: (1/2)^4 = 6.25 % of the draws have no ratio, above the 5 % limit: no bound
    four = {"a": (0, 0), "b": (1, 2), "c": (2, 4), "d": (0, 0)}
    out = stats.ratio_bounds(four, None, 0.95)
    assert (out["lower"], out["upper"], out["bounded"]) == (-math.inf, math.inf, False)
    assert "drawn again" in out["why"] and out["redrawn"] > 0.05 / 0.95 * 10_000 and out["estimate"] == 0.5
    # a rate carried by fewer than two instances in either arm: no bound (never a refusal), the estimate kept
    for cand, comp in (({"a": (0, 0), "b": (1, 2)}, None), ({"a": (1, 0), "b": (1, 0)}, None),
                       ({"a": (1, 2), "b": (1, 2)}, {"a": (0, 0), "b": (1, 2)})):
        out = stats.ratio_bounds(cand, comp)
        assert not out["bounded"] and (out["lower"], out["upper"]) == (-math.inf, math.inf)
        assert "fewer than 2 instances" in out["why"]
    assert math.isnan(stats.ratio_bounds({"a": (1, 0), "b": (1, 0)})["estimate"])
    assert stats.ratio_bounds(three, None, min_positive=3)["bounded"] is False
    with pytest.raises(ValueError, match="one arm only"):
        stats.ratio_bounds(three, {"a": (0, 0), "b": (1, 2)})
    for bad in ({"a": (1, -2), "b": (1, 2)}, {"a": (1,), "b": (1, 2)}, {"a": "12", "b": (1, 2)}, {}):
        with pytest.raises((ValueError, TypeError)):
            stats.ratio_of_sums(bad)
    with pytest.raises(ValueError):
        stats.ratio_bounds(three, method="basic")


def test_the_ratio_bootstrap_depends_on_the_seed_and_not_on_the_order_of_instances():
    rng = np.random.default_rng(11)
    cand = {f"i{k:02d}": (float(rng.poisson(3)), float(rng.integers(5, 15))) for k in range(30)}
    comp = {k: (n + float(rng.integers(0, 3)), d) for k, (n, d) in cand.items()}
    first = bounds(cand, comp, 0.95, method="bca", seed=4)
    assert bounds(dict(reversed(list(cand.items()))), comp, 0.95, method="bca", seed=4) == first
    assert bounds(cand, comp, 0.95, method="bca", seed=5) != first
    assert first[0] <= stats.ratio_of_sums(cand, comp) <= first[1]


# ---- the FM bound, checked against arithmetic that does not use stats.py ---------------------------------------------

def binomial_tail_quantile(n, a, p):
    """The x with P(Bin(n, x) >= a) = p: for whole a and b, the p quantile of Beta(a, n - a + 1)."""
    lo, hi = 0.0, 1.0
    for _ in range(100):
        x = (lo + hi) / 2
        tail = sum(math.comb(n, j) * x ** j * (1 - x) ** (n - j) for j in range(a, n + 1))
        lo, hi = (x, hi) if tail < p else (lo, x)
    return (lo + hi) / 2


def beta_quantile_by_integration(a, b, p):
    """Beta(a, b)'s p quantile from its density, integrated by Simpson's rule after u = t^a (smooth for any a > 0):
    int_0^x t^(a-1) (1-t)^(b-1) dt = (1/a) int_0^(x^a) (1 - u^(1/a))^(b-1) du."""
    log_beta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)

    def cdf(x):
        top, n = x ** a, 4000
        h = top / n
        f = [(1 - (i * h) ** (1 / a)) ** (b - 1) for i in range(n + 1)]
        integral = h / 3 * (f[0] + f[-1] + 4 * sum(f[1:-1:2]) + 2 * sum(f[2:-1:2]))
        return integral / a / math.exp(log_beta)
    lo, hi = 0.0, 1.0
    for _ in range(60):
        x = (lo + hi) / 2
        lo, hi = (x, hi) if cdf(x) < p else (lo, x)
    return (lo + hi) / 2


def test_the_fm_bound_with_no_scope_revised_is_one_minus_alpha_to_one_over_n_eff():
    # ten instances of five scopes: N = 50, sum m^2 = 250, N_eff = 10; U = 1 - 0.05^(1/10); Beta(1, 10)'s CDF is
    # 1 - (1 - x)^10, so (1 - U)^10 = 0.05 checks it
    out = stats.fm_bound({f"i{i}": (0, 5) for i in range(10)})
    assert (out["n_eff"], out["k_eff"], out["units"], out["revised"], out["estimate"], out["lower"]) == \
        (10.0, 0.0, 50, 0, 0.0, 0.0)
    assert out["upper"] == pytest.approx(0.258866, abs=1e-6) and (1 - out["upper"]) ** 10 == pytest.approx(0.05)
    # the registered size: 120 instances of six scopes, nothing revised: U = 1 - exp(ln 0.05 / 120) = 0.024655 <= 0.05
    out = stats.fm_bound({f"i{i}": (0, 6) for i in range(120)})
    assert out["n_eff"] == pytest.approx(120.0) and out["upper"] == pytest.approx(0.024655, abs=1e-6)
    # the first registered size: 40 instances can never pass (U >= 1 - 0.05^(1/40) = 0.0722 > 0.05)
    assert stats.fm_bound({f"i{i}": (0, 6) for i in range(40)})["upper"] == pytest.approx(0.072158, abs=1e-6)


def test_the_fm_bound_when_an_instances_scopes_move_together():
    # two of ten five-scope instances wholly revised: k = 10, N = 50, N_eff = 10, k_eff = 2. Upper: Beta(3, 8)'s 0.95
    # quantile, i.e. P(Bin(10, x) >= 3) = 0.95; lower: Beta(2, 9)'s 0.05 quantile, P(Bin(10, x) >= 2) = 0.05
    counts = {f"i{i}": ((5, 5) if i < 2 else (0, 5)) for i in range(10)}
    out = stats.fm_bound(counts)
    assert (out["n_eff"], out["k_eff"], out["estimate"]) == (10.0, 2.0, 0.2)
    assert out["upper"] == pytest.approx(binomial_tail_quantile(10, 3, 0.95), abs=1e-9)
    assert out["lower"] == pytest.approx(binomial_tail_quantile(10, 2, 0.05), abs=1e-9)
    assert out["upper"] == pytest.approx(0.506901, abs=1e-6) and out["lower"] == pytest.approx(0.036771, abs=1e-6)


def test_the_fm_bound_with_one_instance_and_with_every_scope_revised():
    # one instance: N_eff = 49 / 49 = 1. Nothing revised: U = 1 - 0.05 = 0.95. All revised: k_eff = N_eff, U = 1, and
    # the lower bound is Beta(1, 1)'s 0.05 quantile, 0.05
    assert stats.fm_bound({"only": (0, 7)})["upper"] == pytest.approx(0.95)
    out = stats.fm_bound({"only": (7, 7)})
    assert out["upper"] == 1.0 and out["lower"] == pytest.approx(0.05, abs=1e-9)


def test_the_fm_bound_with_unequal_sizes_uses_kishs_effective_counts():
    # m = 2, 4, 6 and k = 0, 1, 0: N = 12, sum m^2 = 56, N_eff = 144 / 56 = 18/7, k_eff = 1 x (18/7) / 12 = 3/14.
    # Upper: Beta(3/14 + 1, 18/7 - 3/14)'s 0.95 quantile; lower: Beta(3/14, 18/7 - 3/14 + 1)'s 0.05 quantile, both
    # from the density integrated here
    out = stats.fm_bound({"a": (0, 2), "b": (1, 4), "c": (0, 6)})
    assert out["n_eff"] == pytest.approx(18 / 7, abs=1e-15) and out["k_eff"] == pytest.approx(3 / 14, abs=1e-15)
    assert out["upper"] == pytest.approx(beta_quantile_by_integration(3 / 14 + 1, 18 / 7 - 3 / 14, 0.95), abs=1e-6)
    assert out["lower"] == pytest.approx(beta_quantile_by_integration(3 / 14, 18 / 7 - 3 / 14 + 1, 0.05), abs=1e-6)
    assert out["n_eff"] < 3                            # never more than the number of instances
    # an instance whose scopes hold no reading adds nothing
    assert stats.fm_bound({"a": (0, 2), "b": (1, 4), "c": (0, 6), "d": (0, 0)}) == out


def test_the_fm_bound_refuses_counts_that_are_not_counts():
    for bad in ({}, {"a": (2, 1)}, {"a": (-1, 3)}, {"a": (1.5, 3)}, {"a": (0, 0)}, {"a": (1, 2, 3)}, {"a": "02"}):
        with pytest.raises((ValueError, TypeError)):
            stats.fm_bound(bad)


def test_holm_steps_down_on_one_sided_lower_bounds_by_hand():
    # Two instances give one degree of freedom, where Student's t is Cauchy: the one-sided quantile at 1 - a is
    # cot(pi a). d = (m - s, m + s) has mean m and standard error s, so its lower bound at 1 - a is m - cot(pi a) s.
    # m / s: A 101 (shown at a = .05/4, cot = 25.45), B 22 (not at .05/4; shown at .05/3, cot = 19.08), C 15 (not
    # at .05/3; shown at .05/2, cot = 12.71), D 5 (not even at .05, cot = 6.31).
    def cot(a):
        return 1 / math.tan(math.pi * a)
    d = {"A": [10.0, 10.2], "B": [2.1, 2.3], "C": [1.4, 1.6], "D": [0.4, 0.6]}
    out = stats.holm_lower_bounds(d, 0.0, 0.05, method="t")
    assert {k: v["above"] for k, v in out.items()} == {"A": True, "B": True, "C": True, "D": False}
    assert out["A"]["alpha"] == pytest.approx(0.05 / 4) and out["A"]["lower"] == pytest.approx(10.1 - cot(0.0125) * 0.1)
    assert out["B"]["alpha"] == pytest.approx(0.05 / 3) and out["B"]["lower"] == pytest.approx(2.2 - cot(0.05 / 3) * 0.1)
    assert out["C"]["alpha"] == pytest.approx(0.05 / 2) and out["C"]["lower"] == pytest.approx(1.5 - cot(0.025) * 0.1)
    assert out["D"]["alpha"] == pytest.approx(0.05 / 1) and out["D"]["lower"] == pytest.approx(0.5 - cot(0.05) * 0.1)
    # with A at m / s = 5 the step-down never starts: nothing is shown at .05/4, so B and C are not shown either
    out = stats.holm_lower_bounds({**d, "A": [0.4, 0.6]}, 0.0, 0.05, method="t")
    assert not any(v["above"] for v in out.values())
    assert all(v["alpha"] == pytest.approx(0.05 / 4) for v in out.values())
    # a bound equal to the threshold is not above it (zero spread: the bound is the mean, 0.01)
    assert not stats.holm_lower_bounds({"E": [0.01, 0.01]}, 0.01, 0.05, method="t")["E"]["above"]
    # the threshold is the margin: with 1.2 only A is above it (B's bound at .05/3 is 2.2 - 1.908 = 0.29)
    assert [k for k, v in stats.holm_lower_bounds(d, 1.2, 0.05, method="t").items() if v["above"]] == ["A"]
    for bad in (lambda: stats.holm_lower_bounds({}, 0.0, 0.05), lambda: stats.holm_lower_bounds(d, 0.0, 0.5),
                lambda: stats.holm_lower_bounds(d, float("nan"), 0.05)):
        with pytest.raises((ValueError, TypeError)):
            bad()


# ---- P1's admissibility projected to the look's sizes (PREREGISTRATION 8, Correction 30) -----------------------------

def test_the_instances_each_p1_condition_has_in_the_look():
    assert stats.p1_instances(110, 90) == {"FA": 200, "Q": 200, "CW": 200, "R1": 200, "DD": 110, "REC": 110,
                                           "T": 110, "SP": 90, "MC": 120, "HOM": 20, "MIS": 90, "FAMH": 10}


def test_a_projected_bound_is_the_estimate_less_t_sd_over_root_n_at_the_looks_count():
    # t[0.95, df 9] = 1.833113 (tabulated): 0.0 - 1.833113 x 0.5 / sqrt(10); t[0.95, df 199] = 1.652547
    assert stats.projected_bound(0.0, 0.5, 10) == pytest.approx(-1.833113 * 0.5 / math.sqrt(10), abs=1e-6)
    assert stats.projected_bound(0.3, 2.0, 200) == pytest.approx(0.3 - 1.652547 * 2.0 / math.sqrt(200), abs=1e-6)
    assert stats.projected_bound(0.25, 0.0, 40) == 0.25
    for bad in ((math.nan, 1.0, 10), (0.0, -1.0, 10), (0.0, 1.0, 1), (0.0, 1.0, 2.5)):
        with pytest.raises((ValueError, TypeError)):
            stats.projected_bound(*bad)


def test_projected_holm_is_holms_step_down_on_the_projected_bounds():
    # the same means and sds as raw samples of ten (five at m - a and five at m + a, a = sd sqrt(9/10)) give the same
    # Holm bounds through holm_lower_bounds with the t method
    fams = {"A": (0.30, 0.05), "B": (0.08, 0.06), "C": (0.02, 0.01), "D": (0.0, 0.02)}
    raw = {k: [m - sd * math.sqrt(0.9)] * 5 + [m + sd * math.sqrt(0.9)] * 5 for k, (m, sd) in fams.items()}
    by_raw = stats.holm_lower_bounds(raw, 0.01, 0.05, method="t")
    by_projection = stats.projected_holm(fams, 10, 0.01)
    assert {k: v["above"] for k, v in by_projection.items()} == {k: v["above"] for k, v in by_raw.items()}
    for k in fams:
        assert by_projection[k]["lower"] == pytest.approx(by_raw[k]["lower"], abs=1e-12)
        assert by_projection[k]["alpha"] == by_raw[k]["alpha"]
    # with no spread the bounds are the means: A, B and C exceed 0.01 at their levels, D does not
    flat = stats.projected_holm({k: (m, 0.0) for k, (m, _) in fams.items()}, 10, 0.01)
    assert [k for k, v in flat.items() if v["above"]] == ["A", "B", "C"]


def p1_entries(**change):
    base = {c: {"estimate": 0.0, "sd": 0.001} for c in ("FA", "DD", "REC", "Q", "CW", "R1", "SP", "MC", "HOM", "T",
                                                        "MIS")}
    base["FAMH"] = {"families": {f"F{i}": {"estimate": 0.0, "sd": 0.001} for i in range(9)}}
    base.update(change)
    return base


MARGINS_P1 = {"FA": 1.0, "DD": 6, "REC": 8, "Q": 1.0, "CW": 2.0, "R1": 0.01, "SP": 0.002, "MC": 0.002, "HOM": 0.002,
              "T": 0.002, "MIS": 0.005}


def test_p1_counts_when_every_condition_is_projected_met_and_a_missing_estimate_counts_as_met():
    counts = stats.p1_instances(110, 110)
    out = stats.projected_admissibility(p1_entries(), MARGINS_P1, counts, 0.01)
    assert out["counts"] is True and out["FAMH"]["met"] is True
    assert out["SP"]["instances"] == 110 and out["SP"]["margin"] == 0.002
    assert out["SP"]["bound"] == pytest.approx(-stats.t_quantile(0.95, 109) * 0.001 / math.sqrt(110), abs=1e-15)
    # SP: an estimate of -0.0015 with sd 0.01 at 110 instances: -0.0015 - 1.659 x 0.01 / sqrt(110) = -0.00308 < -0.002
    out = stats.projected_admissibility(p1_entries(SP={"estimate": -0.0015, "sd": 0.01}), MARGINS_P1, counts, 0.01)
    assert out["SP"]["met"] is False and out["counts"] is False
    assert out["SP"]["bound"] == pytest.approx(-0.0015 - 1.658848 * 0.01 / math.sqrt(110), abs=1e-6)
    # the same estimate at a look of 400 per family: -0.0015 - 1.648 x 0.01 / sqrt(400) = -0.00232: still not met;
    # with sd 0.005, -0.0015 - 1.649 x 0.005 / 20 = -0.00191: met
    big = stats.p1_instances(400, 400)
    assert stats.projected_admissibility(p1_entries(SP={"estimate": -0.0015, "sd": 0.005}), MARGINS_P1, big,
                                         0.01)["SP"]["met"] is True
    # no estimate on the confirmation split: met
    out = stats.projected_admissibility(p1_entries(MIS={"estimate": None, "sd": None}), MARGINS_P1, counts, 0.01)
    assert out["MIS"] == {"estimate": None, "sd": None, "instances": 90, "bound": None, "margin": 0.005, "met": True}
    # FAMH: one family whose Holm-adjusted bound exceeds 0.01 makes P1 not count
    famh = p1_entries()
    famh["FAMH"]["families"]["F3"] = {"estimate": 0.05, "sd": 0.001}
    out = stats.projected_admissibility(famh, MARGINS_P1, counts, 0.01)
    assert out["FAMH"]["met"] is False and out["counts"] is False and out["FAMH"]["margin"] == 0.01
    assert out["FAMH"]["families"]["F3"]["bound"] == pytest.approx(
        0.05 - stats.t_quantile(1 - 0.05 / 9, 9) * 0.001 / math.sqrt(10), abs=1e-12)
    # no spread on the confirmation split counts as met too (Correction 39), for a condition and for FAMH
    out = stats.projected_admissibility(p1_entries(SP={"estimate": -0.5, "sd": None}), MARGINS_P1, counts, 0.01)
    assert out["SP"]["met"] is True and out["SP"]["bound"] is None and out["counts"] is True
    # Correction 40 item 5: a family with no spread has no bound and is never shown harmed, Holm stays over the
    # nine, and the other families are still judged (at 0.05 / 9 for the first step)
    famh = p1_entries()
    famh["FAMH"]["families"]["F3"] = {"estimate": 0.05, "sd": None}
    out = stats.projected_admissibility(famh, MARGINS_P1, counts, 0.01)
    assert out["FAMH"]["met"] is True and out["FAMH"]["families"]["F3"]["bound"] is None
    assert out["FAMH"]["families"]["F0"]["bound"] == pytest.approx(
        0.0 - stats.t_quantile(1 - 0.05 / 9, 9) * 0.001 / math.sqrt(10), abs=1e-15)
    famh["FAMH"]["families"]["F5"] = {"estimate": 0.05, "sd": 0.001}    # harm in another family is still shown
    out = stats.projected_admissibility(famh, MARGINS_P1, counts, 0.01)
    assert out["FAMH"]["met"] is False and out["counts"] is False


# ---- inputs ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("call", [
    lambda: stats.summary([1.0]),
    lambda: stats.summary([1.0, float("nan")]),
    lambda: stats.conservative_bounds([0.02, float("inf"), 0.03], 0.99, "two"),   # what the gains rest on too
    lambda: stats.conservative_bounds([0.02, float("nan"), 0.03], 0.99, "two"),
    lambda: stats.summary([[1.0, 2.0]]),
    lambda: stats.t_bounds([1, 2], 1.0),
    lambda: stats.t_bounds([1, 2], 0.9, "both"),
    lambda: stats.t_quantile(0.0, 5),
    lambda: stats.t_quantile(0.9, 0),
    lambda: stats.t_cdf(float("inf"), 3),
    lambda: stats.bootstrap_bounds([1, 2, 3], method="basic"),
    lambda: stats.bootstrap_bounds([1, 2, 3], resamples=10),
    lambda: stats.paired_power(float("nan"), 5, 0.05),
    lambda: stats.paired_power(1.0, 1, 0.05),
    lambda: stats.paired_power(1.0, 5, 0.05, sides=3),
    lambda: stats.minimum_detectable_effect(10, 0.05, power=0.04),
    lambda: stats.instances_needed(0.0, 0.05),
    lambda: stats.instances_needed(0.01, 0.05, n_max=50),
    lambda: stats.split_alpha(0.05, 0),
    lambda: stats.brier([0.5, 1.5], [0, 1]),
    lambda: stats.brier([0.5, 0.5], [0, 2]),
    lambda: stats.brier([0.5, 0.5], [0]),
    lambda: stats.murphy([0.5, 0.5], [0, 1], bins=3),
    lambda: stats.risk_coverage([0.5], [0.5]),
    lambda: stats.average_incremental_accuracy([[0.5, 0.2]]),
    lambda: stats.average_incremental_accuracy([[0.5]], "row"),
    lambda: stats.forward_transfer([[0.5, 0.1], [0.4, 0.5]], [0.1]),
    lambda: stats.recovery_time([1, 0], 2, 1.0),
    lambda: stats.recovery_time([1, 0], 0, 1.0, hold=0),
    lambda: stats.restricted_mean([1, 2], [0], 3),
    lambda: stats.restricted_mean([1, -2], [0, 0], 3),
    lambda: stats.restricted_mean([1, 2], [0, 0], 0),
])
def test_bad_inputs_are_refused(call):
    with pytest.raises((ValueError, TypeError)):
        call()


PACKAGE = "neuroscifi.acceptance.mcs"
DRIVER = "driver_b.py"          # the one file whose function bodies may import the product (EVALUATION_PLAN 11)
REGISTERED = {("thresholds.py", "neuroscifi.mcs", "registry")}       # the coordinator's note: the one other import


def product(module: str) -> bool:
    """A module of the product: `neuroscifi` itself or a module under it outside neuroscifi.acceptance."""
    return module == "neuroscifi" or module.startswith("neuroscifi.") and not module.startswith("neuroscifi.acceptance")


def imports_of(root: Path, package: str) -> list:
    """[(file, module, name, exempt)] for every name an import statement imports in the .py files under root (a
    package named `package`; file posix and relative to root), the module made absolute (a relative import resolved
    against its file's package). The one rule of both boundary tests (here and test_mcs_final): `exempt` is true
    exactly for an import of a product module inside the body of a function, at any depth, of root/DRIVER (that exact
    name, at the package's root; a lambda's body is an expression and holds no import statement). Imports not made by
    an import statement (importlib, __import__, exec, a name built at run time) are not seen: test_mcs_final's runtime
    test imports the package and reads sys.modules."""
    found = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        parts = package.split(".") + list(path.relative_to(root).parent.parts)
        tree = ast.parse(path.read_text())
        bodies = {id(node) for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                  for node in ast.walk(fn)} if rel == DRIVER else set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                base = parts[:len(parts) - node.level + 1] if node.level else []
                module = ".".join(base + ([node.module] if node.module else []))
                names = [(module, a.name) for a in node.names]
            elif isinstance(node, ast.Import):
                names = [(a.name, None) for a in node.names]
            else:
                continue
            found += [(rel, module, name, id(node) in bodies and product(module)) for module, name in names]
    return found


def test_the_package_uses_the_standard_library_and_numpy_only():
    """The standard library and numpy, and the package itself; the exceptions (EVALUATION_PLAN 11): driver_b.py,
    the only code that talks to the system under test, may import the product inside a function body (it runs in the
    arm's child), and nowhere else; and thresholds.py's import of the pinned registry (REGISTERED). Read by the rule
    test_mcs_final's boundary tests read (imports_of), which pin how narrow it is."""
    import sys
    allowed = set(sys.stdlib_module_names) | {"numpy"}
    for rel, module, name, exempt in imports_of(MCS, PACKAGE):
        if "/" in rel or exempt or (rel, module, name) in REGISTERED or module == PACKAGE or \
                module.startswith(PACKAGE + "."):
            continue
        assert module.split(".")[0] in allowed, (rel, module, name)
