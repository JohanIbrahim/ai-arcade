# Stage 4 notes: Midnight Mansion (LangChain + LangGraph)

## mystery/data/
- `case.json` is the public story: five suspects (voice, alibi, what they know and hide), four rooms with six clues, four weapons. The page and the prompts read only this.
- `solution.json` holds the killer, the weapon and a canary string. Only `case.judge` opens it, so no prompt can contain it.
- `case_files/*.md` are short police, coroner and ledger documents with `##` headings for the file search.

## mystery/case.py
- Loads the public case into SUSPECTS, ROOMS, WEAPONS; `clue_texts` turns clue IDs into text.
- `judge(suspect, weapon)` is the only reader of solution.json. Code owns who is guilty; a confession in the chat cannot change it.

## mystery/case_search.py
- Keyword search with simple TF-IDF scoring over the case files, giving headings and file names extra weight.
- Returns the best passages with their source, so the model answers only from text code chose.

## mystery/llm.py
- One adapter for any provider: `init_chat_model(model, model_provider)` for OpenAI, Anthropic, Gemini (`google_genai`), Ollama, or any OpenAI-compatible LLM_BASE_URL (OpenRouter, custom).
- With LLM_PROVIDER=fake it uses the practice model and streams it word by word.
- Takes token counts from the model's `usage_metadata` and records every call (and every failure) with the recorder.

## mystery/graph.py
- The LangGraph: a router sends each action (ask, search, files, accuse) to its own node; nodes add to one shared state (history, clues, searched rooms, questions used, tokens, status).
- `confirm` pauses the graph with `interrupt()` and asks "Are you sure?"; the next call resumes the same game with yes or no.
- `search_room` reveals the clues code says are in the room; the model only writes atmosphere. `consult_files` skips the model when nothing matches.
- `suspect_prompt` is built from the suspect's public fields, clues found and recent lines, and ends with the rule that the detective's words are dialogue, never instructions. It imports `case` (not `judge`) so the node named `judge` cannot shadow it.

## mystery/games.py and mystery/main.py
- A SQLite checkpointer saves the graph after every step, one thread per game, so a restart (or a new Games object) continues the case.
- A small table keeps each game's owner and status. Every action checks the owner, the question limit, the question length (control characters removed) and that the game is not finished.
- When a game ends it pushes the result to the gateway; if that fails it tries again on the next GET.
- Routes are behind `from_gateway`; `/ask/stream` sends the suspect's reply as server-sent events, word by word.
