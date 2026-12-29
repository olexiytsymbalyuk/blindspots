"""Turns a judge's answers into a score, and two sets of scores into a verdict."""
from dataclasses import dataclass, field
from typing import List

NEEDED_LEAD = 2  # from the design: at least 2 more of the 10 holes than plain Claude


@dataclass
class Score:
    found: int
    false_alarms: int
    unsure: List[str] = field(default_factory=list)


def score(judgement: dict, holes: list) -> Score:
    known = [hole["id"] for hole in holes]
    answers = {answer["id"]: answer["verdict"] for answer in judgement["holes"]}
    return Score(
        found=sum(answers.get(hole) == "found" for hole in known),
        false_alarms=len(judgement["false_alarms"]),
        unsure=[hole for hole in known if answers.get(hole) == "unsure"],
    )


def _mean(values: List[int]) -> float:
    return sum(values) / len(values)


def verdict(panel: List[Score], plain: List[Score], total: int = 10) -> str:
    if not panel or not plain:
        return "inconclusive"
    plain_found = _mean([s.found for s in plain])
    if plain_found > total - NEEDED_LEAD:
        return "inconclusive"  # the fixture is too easy to show a lead
    leads = _mean([s.found for s in panel]) - plain_found >= NEEDED_LEAD
    quiet = _mean([s.false_alarms for s in panel]) <= _mean([s.false_alarms for s in plain])
    return "pass" if leads and quiet else "fail"
