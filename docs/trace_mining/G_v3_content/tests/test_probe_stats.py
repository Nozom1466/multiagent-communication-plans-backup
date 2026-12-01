from nb32.probe_stats import state_rates, rate_ci, paired_diff_ci


def rows(cond, per_state):
    return [dict(ep="e%d" % i, role="W1", step=2, condition=cond, category=c) for i, cats in enumerate(per_state) for c in cats]


def test_state_rates_are_the_share_of_a_category_within_each_state():
    r = state_rates(rows("a", [["write_wrong", "wait_or_end", "write_wrong"], ["wait_or_end"] * 3]), "a", "write_wrong")
    assert r == {("e0", "W1", 2): 2 / 3, ("e1", "W1", 2): 0.0}


def test_rate_ci_point_estimate_is_the_mean_over_states_and_the_interval_contains_it():
    r = {i: v for i, v in enumerate([0, 0, 1, 1, 0.5, 0.5])}
    p, lo, hi = rate_ci(r, n_boot=500, seed=1)
    assert p == 0.5 and lo < 0.5 < hi and 0 <= lo and hi <= 1


def test_rate_ci_is_degenerate_when_every_state_agrees():
    assert rate_ci({1: 0.0, 2: 0.0}, n_boot=200, seed=1) == (0.0, 0.0, 0.0)


def test_paired_difference_uses_only_states_present_in_both_conditions():
    a = {1: 1.0, 2: 1.0, 3: 0.0}
    b = {1: 0.0, 2: 0.0, 4: 1.0}
    d, lo, hi, n = paired_diff_ci(a, b, n_boot=300, seed=1)
    assert n == 2 and d == 1.0 and lo == 1.0 and hi == 1.0
