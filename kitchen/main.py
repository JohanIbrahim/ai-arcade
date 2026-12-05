from fastapi import Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import rules
from arcade import bind_host, from_gateway
from jobs import Jobs
from rounds import Rounds
from service import error_body, make_app

PORT = 8302

jobs = None
rounds = None


def get_jobs():
    global jobs
    if jobs is None:
        jobs = Jobs()
    return jobs


def get_rounds():
    global rounds
    if rounds is None:
        rounds = Rounds(get_jobs())
    return rounds


def reset_jobs(path=None, inline=False):
    global jobs, rounds
    if rounds is not None:
        rounds.close()
        rounds = None
    if jobs is not None:
        jobs.close()
    jobs = Jobs(path, inline=inline)
    return jobs


def purge(player_id):
    return get_rounds().purge(player_id) + get_jobs().purge(player_id)


class OrderBody(BaseModel):
    ingredients: list[str] | str = Field(max_length=2000)
    allergies: list[str] | str = Field(default_factory=list, max_length=500)
    servings: int = Field(default=2, ge=1, le=rules.MAX_SERVINGS)


class BasketBody(BaseModel):
    ingredients: list[str] = Field(default_factory=list, max_length=50)
    allergies: list[str] | str = Field(default_factory=list, max_length=500)
    servings: int = Field(default=2, ge=1, le=rules.MAX_SERVINGS)


app = make_app("kitchen", purge=purge)


@app.exception_handler(rules.BadOrder)
async def on_bad_order(request, exc):
    return JSONResponse(error_body(str(exc), "bad_order"), status_code=400)


@app.post("/orders", status_code=202)
def new_order(body: OrderBody, player: str = Depends(from_gateway)):
    if isinstance(body.ingredients, list) and len(body.ingredients) > 50:
        raise rules.BadOrder("That is too many items. List up to 12 ingredients.")
    return get_jobs().start(player, body.ingredients, body.allergies, body.servings)


@app.get("/orders/{job_id}")
def get_order(job_id: str, player: str = Depends(from_gateway)):
    return get_jobs().view(job_id, player)


# ---- timed rounds (Decision 126): theme, server-owned 60 s ingredient timer, one order per round ----

@app.post("/rounds", status_code=201)
def new_round(player: str = Depends(from_gateway)):
    return get_rounds().new(player)


@app.get("/rounds/{round_id}")
def get_round(round_id: str, player: str = Depends(from_gateway)):
    return get_rounds().get(round_id, player)


@app.post("/rounds/{round_id}/ready")
def round_ready(round_id: str, player: str = Depends(from_gateway)):
    return get_rounds().ready(round_id, player)


@app.post("/rounds/{round_id}/basket")
def round_basket(round_id: str, body: BasketBody, player: str = Depends(from_gateway)):
    return get_rounds().basket(round_id, player, body.ingredients, body.allergies, body.servings)


@app.post("/rounds/{round_id}/submit")
def round_submit(round_id: str, player: str = Depends(from_gateway)):
    return get_rounds().submit(round_id, player)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=bind_host(), port=PORT, proxy_headers=False)
