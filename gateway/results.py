import threading
import time
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from db import Base, User, now

GAMES = ["mystery", "kitchen", "quiz"]
BOARD_SIZE = 10
CACHE_SECONDS = 30
OUTCOMES = {"mystery": {"won", "lost"}, "kitchen": {"served", "refused"}, "quiz": {"finished"}}
RANKING = {
    "mystery": "Most cases solved, then fewest questions used across solved cases.",
    "kitchen": "Highest total critic score for served dishes, then fewest redos across served dishes.",
    "quiz": "Most total points across finished games, then most games finished.",
}
WINNING = {"mystery": "won", "kitchen": "served", "quiz": "finished"}
# What a real result can look like (Decision 128): points per outcome and the most effort a game allows. A push
# outside these ranges is refused, so a buggy or forged push can never put an impossible score on a board.
#   mystery: a solved case is 100, any other end 0; effort = questions used (at most 12).
#   kitchen: a served dish carries the critic's true 1-10 score, a refused one 0; effort = redos (at most 2).
#   quiz: 4 normal rounds of 10 points, then a final wager of at most what you have: 0..80; effort = rounds (5).
POINT_RANGE = {"mystery": {"won": (100, 100), "lost": (0, 0)},
               "kitchen": {"served": (1, 10), "refused": (0, 0)},
               "quiz": {"finished": (0, 80)}}
EFFORT_MAX = {"mystery": 12, "kitchen": 2, "quiz": 5}

_cache = {}
_cache_lock = threading.Lock()
clock = time.time


class Result(Base):
    __tablename__ = "results"
    __table_args__ = (UniqueConstraint("game", "game_ref", name="results_game_ref_unique"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    game: Mapped[str] = mapped_column(String(10))
    game_ref: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(10))
    points: Mapped[int]
    effort: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


Index("results_game_user", Result.game, Result.user_id)


class ResultError(ValueError):
    pass


def find_user(db, user_id):
    if isinstance(user_id, int) or (isinstance(user_id, str) and user_id.isdigit()):
        return db.get(User, int(user_id))
    return db.scalar(select(User).where(User.game_id == str(user_id)))


def invalidate(game=None):
    with _cache_lock:
        if game is None:
            _cache.clear()
        else:
            _cache.pop(game, None)


def record_result(db, user_id, game, game_ref, outcome, points, effort):
    if game not in GAMES:
        raise ResultError("unknown game")
    if outcome not in OUTCOMES[game]:
        raise ResultError("unknown outcome")
    low, high = POINT_RANGE[game][outcome]
    if not low <= int(points) <= high:
        raise ResultError("points out of range")
    if not 0 <= int(effort) <= EFFORT_MAX[game]:
        raise ResultError("effort out of range")
    user = find_user(db, user_id)
    if user is None:
        raise ResultError("unknown player")
    existing = db.scalar(select(Result).where(Result.game == game, Result.game_ref == game_ref))
    if existing is not None:
        return existing, False
    row = Result(user_id=user.id, game=game, game_ref=game_ref, outcome=outcome,
                 points=max(0, int(points)), effort=max(0, int(effort)))
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return db.scalar(select(Result).where(Result.game == game, Result.game_ref == game_ref)), False
    invalidate(game)
    return row, True


def ranking_rows(db, game):
    win = WINNING[game]
    won = case((Result.outcome == win, 1), else_=0)
    if game == "mystery":
        score = func.sum(won)
        effort = func.sum(case((Result.outcome == win, Result.effort), else_=0))
    elif game == "kitchen":
        score = func.sum(case((Result.outcome == win, Result.points), else_=0))
        effort = func.sum(case((Result.outcome == win, Result.effort), else_=0))
    else:
        score = func.sum(Result.points)
        effort = func.sum(Result.effort)
    played = func.count(Result.id)
    query = (select(User.id, User.username, User.game_id, score.label("score"), played.label("played"),
                    effort.label("effort"), func.min(Result.created_at).label("first"))
             .join(User, User.id == Result.user_id).where(Result.game == game).group_by(User.id))
    rows = [dict(row._mapping) for row in db.execute(query)]
    if game == "quiz":
        rows.sort(key=lambda r: (-int(r["score"] or 0), -int(r["played"]), r["username"].lower()))
    else:
        rows.sort(key=lambda r: (-int(r["score"] or 0), int(r["effort"] or 0), r["username"].lower()))
    ranked = []
    for index, row in enumerate(rows, start=1):
        ranked.append({"user_id": row["id"], "rank": index, "username": row["username"], "game_id": row["game_id"],
                       "score": int(row["score"] or 0), "games_played": int(row["played"]),
                       "effort": int(row["effort"] or 0)})
    return ranked


def cached_ranking(db, game):
    with _cache_lock:
        hit = _cache.get(game)
        if hit and hit[0] > clock():
            return hit[1]
    ranked = ranking_rows(db, game)
    with _cache_lock:
        _cache[game] = (clock() + CACHE_SECONDS, ranked)
    return ranked


def public(entry):
    return {key: entry[key] for key in ("rank", "username", "game_id", "score", "games_played", "effort")}


def board(db, game, player_id):
    if game not in GAMES:
        raise ResultError("unknown game")
    ranked = cached_ranking(db, game)
    me = next((entry for entry in ranked if entry["user_id"] == player_id), None)
    return {"game": game, "rule": RANKING[game], "top": [public(entry) for entry in ranked[:BOARD_SIZE]],
            "me": public(me) if me else None}
