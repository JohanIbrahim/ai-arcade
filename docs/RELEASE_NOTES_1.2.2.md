# AI Arcade Player 1.2.2 (Windows x64 and Linux x64), 2026-12-05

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
- 1.2.0 was never released, and 1.2.1 was withdrawn because of the terminal-window problem fixed above.

## Files

Built by the `release-player` GitHub Actions workflow from the `v1.2.2` tag (commit `cda0f82`), each system on its
own runner.

| File | SHA-256 |
|---|---|
| `AI-Arcade-Setup-1.2.2.exe` (340,183,035 bytes) | `8bc0f4cae6a0487b65d477416e2519df9278fb580945c78944c7eb969de23b09` |
| `ai-arcade-player-windows-x64.zip` (536,026,581 bytes) | `8a2fa71e08a575cbf846392d3ca4894b1b5578ebcf338d78e1286fd8c8b9fb50` |
| `ai-arcade-player-linux-x64.tar.gz` (606,715,745 bytes) | `f43e075fd9e68a87d65757192ac20d0c2b1b804d48a5f62590e38c3f18d9463c` |

Check a download in Command Prompt: `certutil -hashfile AI-Arcade-Setup-1.2.2.exe SHA256`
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
- Not run: installing the downloaded `AI-Arcade-Setup-1.2.2.exe` itself, and the Linux bundle on a Linux desktop.
