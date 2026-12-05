from fastapi import Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from arcade import bind_host, from_gateway
from games import Games
from service import make_app

PORT = 8301
LONG = 2000

games = None


def get_games():
    global games
    if games is None:
        games = Games()
    return games


def reset_games(path=None):
    global games
    if games is not None:
        games.close()
    games = Games(path)
    return games


class AskBody(BaseModel):
    suspect: str = Field(max_length=20)
    question: str = Field(max_length=LONG)


class SearchBody(BaseModel):
    room: str = Field(max_length=20)


class FilesBody(BaseModel):
    query: str = Field(max_length=LONG)


class AccuseBody(BaseModel):
    suspect: str = Field(max_length=20)
    weapon: str = Field(max_length=20)


class PresentBody(BaseModel):
    clue: str = Field(max_length=20)
    statement: str = Field(max_length=20)


class ConfirmBody(BaseModel):
    confirmed: bool


app = make_app("mystery", purge=lambda player_id: get_games().purge(player_id))
NO_STORE = {"Cache-Control": "no-store"}


@app.post("/games", status_code=201)
def new_game(player: str = Depends(from_gateway)):
    return get_games().new(player)


@app.get("/games/{game_id}")
def get_game(game_id: str, player: str = Depends(from_gateway)):
    return get_games().view(game_id, player)


@app.post("/games/{game_id}/ask")
def ask(game_id: str, body: AskBody, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, {"action": "ask", "suspect": body.suspect, "question": body.question})


@app.post("/games/{game_id}/ask/stream")
def ask_stream(game_id: str, body: AskBody, player: str = Depends(from_gateway)):
    events = get_games().stream_ask(game_id, player, {"suspect": body.suspect, "question": body.question})
    return StreamingResponse(events, media_type="text/event-stream", headers=NO_STORE)


@app.post("/games/{game_id}/search")
def search(game_id: str, body: SearchBody, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, {"action": "search", "room": body.room})


@app.post("/games/{game_id}/files")
def files(game_id: str, body: FilesBody, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, {"action": "files", "query": body.query})


@app.post("/games/{game_id}/present")
def present(game_id: str, body: PresentBody, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, {"action": "present", "clue": body.clue, "statement": body.statement})


@app.post("/games/{game_id}/accuse")
def accuse(game_id: str, body: AccuseBody, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, {"action": "accuse", "suspect": body.suspect, "weapon": body.weapon})


@app.post("/games/{game_id}/confirm")
def confirm(game_id: str, body: ConfirmBody, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, {"action": "confirm", "confirmed": body.confirmed})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=bind_host(), port=PORT, proxy_headers=False)
