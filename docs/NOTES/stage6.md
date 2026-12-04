# Stage 6 notes: Quiz Showdown (Google ADK)

## quiz/rules.py
- The rules with no model: 5 rounds, 30 seconds (+2 grace) per answer, 10 points, 3 tries for the writer, and the allowed topic shape.
- `shuffled` mixes the four options and moves the right-answer index with them, because models like to put the right answer first.
- `in_time` and `score` are the server's clock and scoreboard. Code owns the key, the timer, the rounds and the points.

## quiz/models.py
- The shapes ADK validates: Question (text, four different options, correct 0-3), Answer (choice 0-3, reason), HostLine and FactCheck.

## quiz/llm.py
- With the fake provider, an ADK `BaseLlm` subclass answers from the practice model, one instance per agent so it knows its step.
- With a real provider, `LiteLlm("provider/model")` (OpenAI, Anthropic, Ollama, OpenRouter, custom base URL) or ADK's native Gemini.

## quiz/quiz_agents/agent.py
- The question writer, and the panel: fact checker, host and three contestants (rookie, professor, joker) with their own personas and temperatures.
- The panel is an ADK Workflow that starts all five in parallel and joins their answers. Every agent has `include_contents="none"`, so it sees only its instruction and the question block.
- Model callbacks record each agent's call and tokens. `root_agent` lets `adk web` show the panel.

## quiz/engine.py and quiz/main.py
- `Game`: next_round runs the writer in its own session, shuffles, keeps the key on the server only, and starts the clock. answer checks the owner, one answer per round and the timer. finish_round runs the panel in a fresh session with only the question, scores in code, then reveals the key.
- If the writer or the panel fails, the round is not changed and the player can try again; the scoreboard stays intact.
- Games are saved in SQLite (key included, never sent to the page); the finished result is pushed to the gateway.
- `writer_then_panel` is the leak exercise: sharing the writer's session leaks the key, a fresh session does not.
