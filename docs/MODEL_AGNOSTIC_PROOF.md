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
| Midnight Mansion, merged immersive build | openai / gpt-6-luna | real | 20261205-ui-merged-openai-gpt-6-luna | 09:05:50 to 09:05:59 | Signed-in session, actions sent through the page's own `/api/...` routes: 1 question (reply streamed by the model), 1 room searched, **Present Evidence** diary page vs Crane's statement = relevant (admission voiced by the model, no strike), an unrelated clue = strike 1, two wrong confirmed accusations = strikes 2 and 3, case lost by strikes; result on the leaderboard | 3 / 0 (3 ok: suspect, atmosphere, admission) | 444 / 394 (267) | 8.3 s | $0.000241 | `docs/proof/20261205-ui-merged-openai-gpt-6-luna/calls_mystery.json` |
| Fridge Wars, merged immersive build | openai / gpt-6-luna | real | 20261205-ui-merged-openai-gpt-6-luna | 09:06:21 to 09:06:39 | Round with theme "Street food": ready (server timer 60 s), basket of 5 saved, sent early; inspector, cook, critic; served at 7/10, critic's line mentions the theme. A second round left empty was ended by the server timer as `empty` with no model call | 3 / 0 (3 ok) | 2,250 / 1,067 (708) | 15.7 s | $0.000758 | `calls_kitchen.json` |
| Quiz Showdown, merged immersive build | openai / gpt-6-luna | real | 20261205-ui-merged-openai-gpt-6-luna | 09:07:00 to 09:07:37 | Topic Science, 4 regular rounds, then the **Final Wager**: player bet 15 of 30, AI bets 25 / 10 / 35 revealed only after all were locked; final answered wrong, settled once in code (player 15, Rookie 65, Professor 50, Joker 75, champion the Joker) | 30 / 0 (30 ok) | 5,136 / 921 (0, Decision 124) | 48.9 s | $0.000974 | `calls_quiz.json` |
| Midnight Mansion (LangChain + LangGraph) | google / gemini-3.5-flash-lite | real | 20261205-ui-google-gemini-3.5-flash-lite | 14:05:26 to 14:05:34 | 2 questions to Dr. Crane, Study and Library searched (3 clues found), the brandy-glass clue presented against Crane's statement (no strike), case files consulted, accusation (Crane, laudanum in the brandy) confirmed; code judged it right: **won**, 0 strikes, result on the leaderboard | 5 / 0 (5 ok: 2 suspect, 2 atmosphere, 1 consult) | 827 / 277 | 5.2 s | $0 (free tier); $0.000941 at paid rates | `docs/proof/20261205-ui-google-gemini-3.5-flash-lite/calls_mystery.json` |
| Fridge Wars (CrewAI) | google / gemini-3.5-flash-lite | real | 20261205-ui-google-gemini-3.5-flash-lite | 14:15:46 to 14:17:45 | Theme "Sunday roast", basket of 5 (tomato, cucumber, lemon, chicken, rice) sent; inspector, then cook and critic three times: the critic scored 3 and 4, below the code's pass score, so code ordered two redos; the third dish ("Sunday Roast Chicken with Lemon Rice and Fresh Salad") scored 6 and was **served**; no allergens found by the code check; on the leaderboard | 7 / 0 (7 ok: 1 inspector, 3 cook, 3 critic) | 5,470 / 1,028 | 20.0 s | $0 (free tier); $0.004211 at paid rates | `calls_kitchen.json` |
| Quiz Showdown (Google ADK, Gemini called natively) | google / gemini-3.5-flash-lite | real | 20261205-ui-google-gemini-3.5-flash-lite | 14:18:48 to 14:23:39 | Topic Science, 4 regular rounds and the **Final Wager** (player bet 10), every reveal from the server; finished: player 0, Rookie 65, Professor 50, Joker 75 (champion the Joker); on the leaderboard. One round's reveal first answered 503 "model_unavailable" (Google's free-tier limit, see below) and worked when asked again | 30 / 0 (30 ok: 5 each of writer, fact checker, host, rookie, professor, joker) | 3,494 / 1,254 | 58.0 s | $0 (free tier); $0.004183 at paid rates | `calls_quiz.json` |
| All three | practice (fake) | practice | test suites and fake evals | every commit | The practice model plays the same code paths offline; the tests and `evals/run.py --model fake` use it | - | estimates only (never used in cost reports) | - | $0 | `evals/results/` (mode fake), service test suites |

`00_signed_in_real_model.jpg` shows the header label "Real model: openai" after signing up.

The merged-build rows (after the immersive upgrade, Decisions 125-129) were played in the built-in browser with a
fresh synthetic account. Because the app window was not on screen, the page's canvas would not animate, so each
action was sent from the signed-in page to the same `/api/games/...` routes the game pages call (same cookie,
gateway, limits and services), and the rendered Mansion page was checked once (header "Real model: openai").

## The Gemini run (second provider)

- **Where:** the installed Player build (1.2.2) on Windows, switched to Google Gemini in its own Model settings
  window (the key was typed there by the owner and is stored only in the private settings file; it is in no file
  here). The games were played with a fresh synthetic account through the page's own `/api/games/...` routes, as in
  the merged-build rows. No code changed between the OpenAI and Gemini rows apart from the kitchen packages below.
- **Cost basis:** Google's published standard (paid tier) prices for gemini-3.5-flash-lite, checked 2026-12-05 on
  https://ai.google.dev/gemini-api/docs/pricing and https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite:
  **$0.30 input / $2.50 output per million tokens** (output includes thinking tokens). The key used is on the free
  tier, so the real cost was $0; the paid-rate figure is what the same play would cost on a paid key.
- **What the first attempt found, and the fix.** The first Gemini attempt (14:05 UTC) won the Mansion but the
  kitchen failed at once with `ImportError`: CrewAI 1.15 calls Gemini and Anthropic through native clients in
  optional extras that the kitchen did not install. `kitchen/requirements.txt` now pins `google-genai==1.65.0` and
  `anthropic==0.73.0` (the versions CrewAI's extras name), and a new test builds a client for every provider the
  settings window offers (openai, anthropic, google, openrouter, ollama, custom) in all three frameworks without a
  network call (Decision 132). The kitchen row above is the run after the fix.
- **Free-tier rate limit.** Google's free tier allows 15 requests per minute per model. The quiz makes six model
  calls per round, so playing it quickly hit `429 RESOURCE_EXHAUSTED`; the quiz answered 503 "The quiz team is having
  trouble. Try that again." (code `model_unavailable`), kept the round, and the same request worked a few seconds
  later. The counted quiz run was played at a normal pace (about 40 seconds a round). A paid key does not have this
  limit.

## Effective configuration, as each service reported it

Gateway `/api/health` during the OpenAI play: every game `available: true, provider: "openai", model: "gpt-6-luna",
practice: false`, and `model.games_provider: "openai"`. During the Gemini play: every game `available: true,
provider: "google", model: "gemini-3.5-flash-lite", practice: false`, and `model.games_provider: "google"`. No key,
URL or secret appears in any health response.

## What is still to prove

- Anthropic, OpenRouter, Ollama and other OpenAI-compatible servers: each builds a working client in all three
  frameworks (tested without network), but no real call has been made with them, so no claim of a played game is
  made here.
