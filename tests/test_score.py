from score import Score, score, verdict

HOLES = [{"id": "H%d" % n} for n in range(1, 11)]


def runs(found, false_alarms=(0, 0, 0)):
    return [Score(f, a, []) for f, a in zip(found, false_alarms)]


def judged(**verdicts):
    return [{"id": hole, "verdict": verdict} for hole, verdict in verdicts.items()]


def test_counts_found_holes_and_false_alarms():
    judgement = {
        "holes": judged(H1="found", H2="not_found", H3="found"),
        "false_alarms": [{"name": "Login", "reason": "R4 covers it"}],
    }
    assert score(judgement, HOLES) == Score(2, 1, [])


def test_unsure_counts_as_not_found_and_is_listed():
    assert score({"holes": judged(H1="found", H7="unsure"), "false_alarms": []}, HOLES) == Score(1, 0, ["H7"])


def test_a_hole_the_judge_repeats_or_invents_is_not_counted_twice():
    judgement = {"holes": judged(H1="found") + judged(H1="found") + judged(H99="found"), "false_alarms": []}
    assert score(judgement, HOLES).found == 1


def test_pass_needs_two_more_holes_on_average():
    assert verdict(runs([7, 7, 7]), runs([5, 5, 5])) == "pass"


def test_one_more_hole_is_a_fail():
    assert verdict(runs([6, 6, 6]), runs([5, 5, 5])) == "fail"


def test_averages_are_compared_not_single_runs():
    assert verdict(runs([9, 6, 6]), runs([5, 5, 5])) == "pass"
    assert verdict(runs([9, 6, 5]), runs([5, 5, 5])) == "fail"


def test_more_false_alarms_is_a_fail():
    assert verdict(runs([8, 8, 8], (3, 3, 3)), runs([5, 5, 5], (1, 1, 1))) == "fail"


def test_inconclusive_when_plain_leaves_no_room():
    # above 8 of 10, nobody can be 2 better
    assert verdict(runs([10, 10, 10]), runs([9, 8, 8])) == "inconclusive"
    assert verdict(runs([10, 10, 10]), runs([8, 8, 8])) == "pass"


def test_missing_runs_never_pass():
    assert verdict([], runs([1, 1, 1])) == "inconclusive"
