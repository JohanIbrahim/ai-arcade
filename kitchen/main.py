from fastapi import Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import rules
from arcade import bind_host, from_gateway
from jobs import Jobs
from service import error_body, make_app

PORT = 8302

jobs = None


def get_jobs():
    global jobs
    if jobs is None:
        jobs = Jobs()
    return jobs


def reset_jobs(path=None, inline=False):
    global jobs
    if jobs is not None:
        jobs.close()
    jobs = Jobs(path, inline=inline)
    return jobs


class OrderBody(BaseModel):
    ingredients: list[str] | str = Field(max_length=2000)
    allergies: list[str] | str = Field(default_factory=list, max_length=500)
    servings: int = Field(default=2, ge=1, le=rules.MAX_SERVINGS)


app = make_app("kitchen", purge=lambda player_id: get_jobs().purge(player_id))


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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=bind_host(), port=PORT, proxy_headers=False)
