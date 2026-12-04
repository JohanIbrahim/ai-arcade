import random
import re

import guard

ROUNDS = 5
ANSWER_SECONDS = 30
GRACE_SECONDS = 2
POINTS = 10
QUESTION_TRIES = 3
TOPIC_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ,.&'\-]{1,39}")
PLAYERS = ("player", "rookie", "professor", "joker")
TOPICS = ("General Knowledge", "World History", "Science", "Geography", "Sport", "Music", "Films", "Food")


class BadMove(ValueError):
    pass


def clean_topic(topic):
    try:
        text = guard.clean_input(topic, limit=guard.MAX_INPUT)
    except ValueError:
        text = ""
    if not TOPIC_PATTERN.fullmatch(text):
        raise BadMove("Pick a topic of 2 to 40 letters, numbers and simple punctuation, like 'World History'.")
    return text


def shuffled(question, rng=random):
    options = list(question["options"])
    right = options[question["correct"]]
    order = list(range(len(options)))
    rng.shuffle(order)
    mixed = [options[index] for index in order]
    return {**question, "options": mixed, "correct": mixed.index(right)}


def in_time(asked_at, now):
    if asked_at is None:
        return False
    return 0 <= (now - asked_at) <= ANSWER_SECONDS + GRACE_SECONDS


def score(scores, correct, choices):
    board = dict(scores)
    for who, choice in choices.items():
        board.setdefault(who, 0)
        if choice is not None and choice == correct:
            board[who] += POINTS
    return board
