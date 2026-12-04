# Stage 5 notes: Fridge Wars (CrewAI)

## kitchen/rules.py
- Plain-Python rules with no model: what an ingredient looks like (pattern, blocked words like "score" or "ignore", at most 12), the pass score 7, the minimum serve score 5, and at most 3 attempts (1 + 2 redos).
- `unsafe(text, allergies)` finds allergens by whole word, plurals and synonyms (groundnut, casein, prawn...), after removing safe look-alikes such as "coconut milk", "eggplant", "nutmeg" and "butternut squash".
- Code owns allergies: whatever the nutritionist says, this check decides.

## kitchen/models.py
- The fixed shapes every agent must return: PantryReport (usable, rejected), Recipe (title, ingredients, steps), Nutrition (calories, tip, allergens_found) and Verdict (score 1-10, comment, improvement). CrewAI validates each answer against them.

## kitchen/llm.py
- With the fake provider, a CrewAI `BaseLLM` subclass answers from the practice model, choosing the step by the agent's role. No network call.
- With a real provider, `crewai.LLM(model="provider/model")` routes to OpenAI, Anthropic, Gemini, Ollama, OpenRouter or a custom base URL.

## kitchen/crew.py
- Four agents with their own role, goal and backstory: pantry inspector, chef, nutritionist and critic.
- `run` kicks off a sequential crew, checks every answer has the right shape, retries once, then gives up; each crew run is one recorded model call.
- The chef and nutritionist are one crew run (step "cook"). The critic gets only the finished recipe, inside `<dish_to_judge>` tags, never the player's words or allergies.

## kitchen/flow.py
- The CrewAI Flow: inspect_pantry, cook, check_and_judge (router), then serve or refuse.
- check_and_judge runs the allergy check in code first; then the critic scores. Below the pass mark it sends the dish back ("redo") with the critic's improvement, at most twice. After that it serves the best attempt if it scored 5 or more, otherwise refuses.

## kitchen/jobs.py and kitchen/main.py
- Cooking runs as a background job with stages (inspecting, cooking, judging, done, failed), saved in SQLite so a finished order survives a restart.
- One running job per player (a second order gets 409 job_in_progress). A model failure marks the job failed and nothing is served.
- When a job ends, the result (points = critic score if served, effort = redos) is pushed to the gateway, retried on the next GET if it failed.
