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


# The final round is a wager round (Decision 127): a 15 s server-timed wager phase before the question is shown.
WAGER_SECONDS = 15
WAGER_STEP = 5
# Contestant profiles: how each one is prompted, how bold their wagers are (code policy) and how the studio
# paces them (think_ms: when they buzz in on screen). Nothing here decides whether an answer is right.
PROFILES = {
    "professor": {"title": "The Professor", "style": "careful", "risk": 0.25, "think_ms": 4200},
    "rookie": {"title": "The Rookie", "style": "impulsive", "risk": 0.6, "think_ms": 1200},
    "joker": {"title": "The Joker", "style": "playful risk-taker", "risk": 0.9, "think_ms": 2600},
}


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


def ai_wager(name, scores):
    """An AI contestant's final wager from the scores and its risk profile only (no model call, no question,
    no answer key). Careful leaders protect a big lead; anyone behind the leader bets bolder."""
    mine = max(0, int(scores.get(name, 0)))
    if mine == 0:
        return 0
    rivals = [int(value) for who, value in scores.items() if who != name]
    best_rival = max(rivals) if rivals else 0
    risk = PROFILES[name]["risk"]
    if PROFILES[name]["style"] == "careful" and mine > 2 * best_rival:
        return 0  # a lead no one can catch: bet nothing
    if mine < best_rival:
        risk = min(1.0, risk + 0.25)
    amount = int(round(mine * risk / WAGER_STEP)) * WAGER_STEP
    return max(0, min(mine, amount))


def valid_wager(amount, points):
    return isinstance(amount, int) and not isinstance(amount, bool) and 0 <= amount <= max(0, int(points))


def settle_final(previous, correct, choices, wagers):
    """Final round only: correct = previous + wager, wrong or unanswered = previous - wager, no normal points."""
    board = dict(previous)
    for who, choice in choices.items():
        stake = int(wagers.get(who, 0) or 0)
        board[who] = int(previous.get(who, 0)) + (stake if choice is not None and choice == correct else -stake)
    return board


def champions(scores):
    best = max(scores.values()) if scores else 0
    return [who for who, value in scores.items() if value == best]


def score(scores, correct, choices):
    board = dict(scores)
    for who, choice in choices.items():
        board.setdefault(who, 0)
        if choice is not None and choice == correct:
            board[who] += POINTS
    return board
