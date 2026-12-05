# Model-agnostic proof

The same three games, unchanged, run on whichever provider and model the four settings name (`LLM_PROVIDER`,
`LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`). Each framework adds its own provider prefix (LangChain
`init_chat_model(model, model_provider)`, CrewAI `LLM(model="provider/model")`, ADK `LiteLlm("provider/model")` or
ADK's own Gemini client). This file records what was actually run.

Rules for the evidence:

- **Real** means each game service's own `/health` reported the provider and model below while the game was
  played, and the header showed "Real model: …" (the label comes from the games' `/health`, through the gateway).
- Token counts are the provider's own usage. A call with no usage returned would show as unknown (none did).
- Cost basis: OpenAI's published standard prices for gpt-6-luna, checked 2026-12-05 on
  https://developers.openai.com/api/docs/models/gpt-6-luna and the OpenAI pricing page: **$0.10 input / $0.50
  output per million tokens** (cached input $0.01, not used for the cost column: priced at the full input rate, so
  costs are an upper bound). Output tokens include the model's reasoning tokens (shown separately in the call files).
- Played by hand in the browser at http://localhost:3100 with a fresh synthetic account (example.com address,
  generated password kept only in the git-ignored `data_runtime/`), not by script.

## Matrix

| Game (framework) | Provider / model | Real or practice | Run ID | Time (UTC, 2026-12-05) | Outcome | Model calls / retries | Usage (input / output, of which reasoning) | Model latency (sum of calls) | Cost | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| Midnight Mansion (LangChain + LangGraph) | openai / gpt-6-luna | real | 20261205-ui-openai-gpt-6-luna | 02:27:20 to 02:29:02 | 3 questions to a suspect (streamed reply), 1 room searched, case files consulted, accusation confirmed through the interrupt; code judged it wrong ("The killer walks free"), result on the leaderboard | 5 / 0 (5 ok) | 1,063 / 524 (316) | 12.4 s | $0.000368 | `docs/proof/20261205-ui-openai-gpt-6-luna/calls_mystery.json`, `mystery_1_interrogation.jpg` to `mystery_5_result.jpg` |
| Fridge Wars (CrewAI) | openai / gpt-6-luna | real | 20261205-ui-openai-gpt-6-luna | 02:30:42 to 02:31:09 | Walked with WASD, opened the fridge, 5 ingredients, recipe card, sent from the counter; inspector, cook, critic, one redo (code's pass score), served "Golden Potato, Mushroom & Tomato Skillet", critic 7/10 | 5 / 0 (5 ok) | 3,935 / 1,126 (472) | 22.1 s | $0.000956 | `calls_kitchen.json`, `kitchen_1_walk_wasd.jpg` to `kitchen_7_recipe.jpg` |
| Quiz Showdown (Google ADK) | openai / gpt-6-luna | real | 20261205-ui-openai-gpt-6-luna | 02:31:57 to 02:34:21 | Topic Science, 5 rounds answered by selection, every reveal from the server, final standings shown (a four-way tie on 50) and posted to the leaderboard | 30 / 0 (30 ok: 5 writer + 5 x fact checker, host, rookie, professor, joker) | 4,618 / 1,924 (877) | 55.5 s | $0.001424 | `calls_quiz.json`, `quiz_1_topic.jpg` to `quiz_4_final_standings.jpg` |
| All three | google / gemini-3.5-flash-lite | **pending** | - | - | Not run: no Gemini Developer API key on this computer (see `docs/PROGRESS.md` for the exact field to fill) | - | unknown | - | - | - |
| All three | practice (fake) | practice | test suites and fake evals | every commit | The practice model plays the same code paths offline; the tests and `evals/run.py --model fake` use it | - | estimates only (never used in cost reports) | - | $0 | `evals/results/` (mode fake), service test suites |

`00_signed_in_real_model.jpg` shows the header label "Real model: openai" after signing up.

## Effective configuration, as each service reported it

Gateway `/api/health` during play: every game `available: true, provider: "openai", model: "gpt-6-luna",
practice: false`, and `model.games_provider: "openai"`. No key, URL or secret appears in any health response.

## What is still to prove

- A second real provider (Gemini). The code paths exist and are unit-tested without network (`quiz/tests/test_llm_adapter.py`,
  `kitchen/tests/test_llm_adapter.py`, `mystery/tests/test_llm_adapter.py`), but no Gemini call has been made, so
  no Gemini claim is made here.
