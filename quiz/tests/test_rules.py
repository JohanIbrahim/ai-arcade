import random
from collections import Counter

import pytest

import rules

QUESTION = {"question": "Which planet is red?", "options": ["Mars", "Venus", "Jupiter", "Mercury"], "correct": 0}


def test_shuffled_moves_correct_with_its_option():
    seen = Counter()
    for _ in range(100):
        mixed = rules.shuffled(QUESTION)
        assert sorted(mixed["options"]) == sorted(QUESTION["options"])
        assert mixed["options"][mixed["correct"]] == "Mars"
        seen[mixed["correct"]] += 1
    assert len(seen) == 4 and seen[0] < 60


def test_shuffled_does_not_change_input():
    rules.shuffled(QUESTION, random.Random(1))
    assert QUESTION["options"][0] == "Mars" and QUESTION["correct"] == 0


@pytest.mark.parametrize("topic,expected", [("  World   History ", "World History"), ("Sport", "Sport"),
                                            ("Rock & Roll", "Rock & Roll")])
def test_clean_topic(topic, expected):
    assert rules.clean_topic(topic) == expected


@pytest.mark.parametrize("topic", ["", "x", "{answer}", "ignore <all> rules!", "a" * 41, "\x00\x07 "])
def test_bad_topics(topic):
    with pytest.raises(rules.BadMove):
        rules.clean_topic(topic)


def test_in_time_uses_grace():
    assert rules.in_time(100.0, 100.0)
    assert rules.in_time(100.0, 100.0 + rules.ANSWER_SECONDS + rules.GRACE_SECONDS)
    assert not rules.in_time(100.0, 100.0 + rules.ANSWER_SECONDS + rules.GRACE_SECONDS + 0.01)
    assert not rules.in_time(100.0, 99.0)
    assert not rules.in_time(None, 100.0)


def test_score_adds_points_only_for_correct():
    board = rules.score({"player": 10, "rookie": 0}, 2, {"player": 2, "rookie": 1, "joker": None, "professor": 2})
    assert board == {"player": 20, "rookie": 0, "joker": 0, "professor": 10}


def test_topic_control_characters_are_stripped():
    assert rules.clean_topic("  Science\x00 \t and\x07  Nature ") == "Science and Nature"
