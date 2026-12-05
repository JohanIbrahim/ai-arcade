# AI Arcade Player 1.2.3 (Windows x64 and Linux x64), 2026-12-05

## Fixed in 1.2.3

- **Fridge Wars works on Google Gemini and Anthropic.** CrewAI reaches those two providers through optional packages that the kitchen did not include, so a real kitchen game on either one failed at once. The kitchen now ships `google-genai` and `anthropic`, and a test checks that every provider in the settings window (OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama, other OpenAI-compatible servers) builds in all three games (Decision 132). All three games were then played on Gemini (`docs/MODEL_AGNOSTIC_PROOF.md`).

## Fixed in 1.2.2

- **The installed app no longer opens terminal windows.** The launcher started the five servers (gateway, three
  games, web) as console programs, so Windows opened a terminal window or tab for each one, and it ran `tasklist`
  every second to check them, which opened another tab each time. Closing those windows stopped the servers, so
  the game never loaded. The servers now start without a window and are checked through Windows itself.
- **A new start tidies up after a run that crashed.** The launcher records the servers it started in the data
  folder; the next start stops any that are still running, but only ones running this install's own Python or node.

## What changed since 1.1.0

- **The immersive games.** Text lives in the scenes (Mansion notebook and evidence board, kitchen chalkboard, recipe
  card and star board, quiz studio screen, podium screens and scoreboard), with a screen-reader copy of each.
- **Midnight Mansion:** Present Evidence (a found clue against a recorded statement, ruled by code), three strikes
  (a wrong accusation costs one), the escape sequence, a flashlight (F), dust and clue glints.
- **Fridge Wars:** a theme per round and a 60-second selection timer kept by the server, an urgent last 10 seconds,
  early serving, the basket kept after a reload, an empty basket ends the round with no cooking, and a skippable
  ten-star reveal.
- **Quiz Showdown:** contestants with their own personalities and thinking and buzz animations, a 2-second suspense
  beat, and the Final Wager (15 seconds, hidden bets, AI bets set by code, settled once), then the champions.
- **Test key works with newer OpenAI models.** The settings window used to fail with HTTP 400 "Unsupported
  parameter: 'max_tokens'"; it now sends `max_completion_tokens` to OpenAI (Decision 131).
- 1.2.0 was never released; 1.2.1 and 1.2.2 were withdrawn because of the problems fixed above.

## Files

Built by the `release-player` GitHub Actions workflow from the `v1.2.3` tag (commit `98b3d68`), each system on its
own runner.

| File | SHA-256 |
|---|---|
| `AI-Arcade-Setup-1.2.3.exe` (342,288,378 bytes) | `7091f744eff1fecc2f2e57aaa1708364df962d5837cb72659db85c578d15f3c5` |
| `ai-arcade-player-windows-x64.zip` (540,576,723 bytes) | `e7bc3a740a8fa27c4172f29736cf1f05e5d877f6fab4fd68e9659b1d7e3d8d1f` |
| `ai-arcade-player-linux-x64.tar.gz` (609,929,170 bytes) | `d545ca67b3795c1589a5b59ddce4a9b3137b47e43bd8bae90633ea97fbef6e97` |

Check a download in Command Prompt: `certutil -hashfile AI-Arcade-Setup-1.2.3.exe SHA256`
(Linux: `sha256sum ai-arcade-player-linux-x64.tar.gz`).

## Checks run

- Both workflow builds passed, including the bundle audit (no `.env`, databases, keys, settings, logs or developer
  data in the bundle).
- The fixed launcher on an installed copy, started from its Start-menu command (`pythonw.exe`): no terminal windows
  or tabs, leftover servers from the earlier crashed run cleared, gateway and all three games healthy.
- New tests: every server starts with no console window, the alive check starts no other program, a crashed run's
  servers are stopped on the next start, and another program's process is never stopped.
- On the 1.2.1 code, which is the same apart from this fix: all 533 service, system and attack tests, the 52-point
  self-check, and a fresh clone set up and played through `DEVELOPING.md`.
- The 1.2.3 kitchen packages on an installed copy: all three games played on Gemini (Mansion won, a dish served after two redos, a full quiz with the Final Wager).
- Not run: installing the downloaded `AI-Arcade-Setup-1.2.3.exe` itself, and the Linux bundle on a Linux desktop.
