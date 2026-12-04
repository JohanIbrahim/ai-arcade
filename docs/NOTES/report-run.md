# Real-model report run (temperature fix)

- `quiz/llm.py`: `get_model` now passes `drop_params=True` to LiteLlm. LiteLLM knows which models reject a custom
  temperature and drops it only for those, so the quiz agents keep their tuned temperatures everywhere else.
- `kitchen/llm.py`: `get_llm` no longer sets `temperature=0.7`. CrewAI talks to OpenAI with its own client here,
  which cannot drop the value, and reasoning models refuse anything but the default. Code still decides every outcome.
- Why: the first real run with OpenAI gpt-6-luna failed in both games with HTTP 400 (Decision 123); the mystery
  never set a temperature and worked.
