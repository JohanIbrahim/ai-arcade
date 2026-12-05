# AI Arcade Player 1.2.1 (Windows x64), 2026-12-05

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
- 1.2.0 was never released: its build was replaced by this one before publishing.

## Files

Built with `py -3.12 scripts\build_player.py --dist "%USERPROFILE%\AIArcadeBuild-1.2.1" --version 1.2.1` from
commit `2e1c328`; the web app was built from the same code in that run.

| File | SHA-256 |
|---|---|
| `AI-Arcade-Setup-1.2.1.exe` (345,086,350 bytes) | `c05b750be25d417fa6acc5575cc368ca450dde493a0bc54a291798c0f36ea338` |
| `ai-arcade-player-windows-x64.zip` (542,329,571 bytes) | `0e57cd3b30dd0b394a5c69ccbd6a0d0ebb2416930b170a9990464576abb357f1` |

Check a download in Command Prompt: `certutil -hashfile AI-Arcade-Setup-1.2.1.exe SHA256`.

These checksums are for the local Windows build tested below. Pushing the `v1.2.1` tag also starts the
`release-player` GitHub Actions workflow, which builds Windows and Linux bundles from the tag and attaches them to
the release under the same names; those files are rebuilt, so their checksums differ from this table.

## Checks run on this build

- The build's own audit (no `.env`, databases, keys, settings, logs or developer data in the bundle): passed.
- The unpacked bundle, started with its own Python and launcher and a fresh data folder on the practice model:
  healthy, memory rate limits, password reset off without email; account registered and signed in; Mansion
  question and the new strikes and statements; a themed kitchen round (basket saved, sent early, dish finished);
  a full quiz including the Final Wager phase; the player on the kitchen and quiz leaderboards; the page served
  (15/15 checks). Stopping it freed all five ports; the data folder held the accounts, games and settings.
- The bundled settings window has the Test key fix.
- Not run: the Setup.exe installer itself (it would install into this computer's Programs folder) and a Linux
  build (made by GitHub Actions from a version tag).
