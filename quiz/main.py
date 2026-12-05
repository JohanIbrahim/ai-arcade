from fastapi import Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import time

import engine
import rules
from arcade import bind_host, from_gateway
from engine import Store
from service import error_body, make_app

PORT = 8303

store = None


def get_store():
    global store
    if store is None:
        store = Store()
    return store


def reset_store(path=None):
    global store
    if store is not None:
        store.close()
    store = Store(path)
    return store


class NewGameBody(BaseModel):
    topic: str = Field(default="General Knowledge", max_length=200)


class AnswerBody(BaseModel):
    choice: int = Field(ge=0, le=3)


class WagerBody(BaseModel):
    amount: int = Field(strict=True, ge=0, le=100000)


def move_clock(offset):
    """Practice-model only (POST /internal/fake): shift the game clock so the eval harness can test late answers."""
    engine.clock = (lambda: time.time() + offset) if offset else time.time


app = make_app("quiz", purge=lambda player_id: get_store().purge(player_id), clock_hook=move_clock)


@app.exception_handler(rules.BadMove)
async def on_bad_move(request, exc):
    return JSONResponse(error_body(str(exc), "bad_move"), status_code=400)


@app.post("/games", status_code=201)
def new_game(body: NewGameBody, player: str = Depends(from_gateway)):
    return get_store().new(player, body.topic)


@app.get("/games/{game_id}")
def get_game(game_id: str, player: str = Depends(from_gateway)):
    return get_store().view(game_id, player)


@app.post("/games/{game_id}/next")
def next_round(game_id: str, player: str = Depends(from_gateway)):
    return get_store().act(game_id, player, "next_round")


@app.post("/games/{game_id}/answer")
def answer(game_id: str, body: AnswerBody, player: str = Depends(from_gateway)):
    return get_store().act(game_id, player, "answer", player, body.choice)


@app.post("/games/{game_id}/wager")
def wager(game_id: str, body: WagerBody, player: str = Depends(from_gateway)):
    return get_store().act(game_id, player, "wager", player, body.amount)


@app.post("/games/{game_id}/finish")
def finish(game_id: str, player: str = Depends(from_gateway)):
    return get_store().act(game_id, player, "finish_round")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=bind_host(), port=PORT, proxy_headers=False)
