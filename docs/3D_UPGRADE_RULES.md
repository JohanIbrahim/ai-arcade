# 3D upgrade rules

These rules hold for every 3D stage (Prompts 17-26). They add to CLAUDE.md; they replace none of it.

1. **One path for data:** browser -> existing Nuxt API (`/api/...`) -> gateway -> existing game services. The 3D
   code calls no other endpoint and talks to no service directly.
2. **Python stays the authority** for outcomes, guilt, allergens, limits, timers, scores, retries and ownership.
   The scene only shows public state.
3. **Keep what the project is built on:** the three AI frameworks (LangGraph, CrewAI, ADK), provider independence,
   `LLM_PROVIDER=fake` as the default, the cookies, the service boundaries, the leaderboards, and the
   report/eval contracts.
4. **One logical game controller per game**, used by the scene's picks and its anchored cards (Decision 121). The renderer displays
   public state and emits explicit intentions (`select suspect s2`, `search room r3`, `answer 1`); the controller
   performs the request. Request ownership lives outside the disposable canvas.
5. **Never from rendering:** no game creation, POST, model call or polling from a render loop, hover, camera
   movement, animation callback, quality change or view toggle.
6. **No blind retries of state-changing requests.** After an uncertain result (network drop, timeout, aborted
   stream) reconcile first with the existing safe read (GET); only then offer the player a next step.
7. **No secrets on the client:** no solution, answer key, undiscovered evidence, private case data or server
   modules in client code, assets, scene data, data attributes, mesh or material names, or bundles.
8. **Always playable when graphics fail:** every pickable thing also has a focusable hotspot button (keyboard,
   screen reader, touch), and text entry, dialogs and confirmations are HTML cards anchored in the scene. There is
   no gameplay panel (Decision 121). Walking (WASD, E) is an extra way in, never the only one (Decision 122). There is no Classic view or 2D fallback (removed by the
   redesign, Decision 119): when 3D is unsupported, fails, stalls or loses its context, the game shell shows a
   helpful message and a Retry button in place of the stage, keeps the game, its pending request and any
   deadline as they are, and Retry rebuilds only the picture.
9. **No real-model calls** unless the user asks for them in that same message. 3D work runs on the practice model
   (`python scripts/start.py --practice`).
10. **Keep versions and tools:** the installed Nuxt/Vue versions and npm. New dependencies only where justified
    (three, its types, a test runner); no unrelated rewrites or upgrades.
11. **Local assets only:** everything the scene needs ships in the web build and works in `start.py`, Docker and
    the Player bundle/Setup.exe. No CDN, remote font, model or decoder URL (the CSP forbids them anyway).
12. **Backend changes only when a verified integration problem needs one**, as small as possible, documented in
    DECISIONS.md and covered by a test of the affected contract. Never change game rules to make visuals easier.
13. **Git:** follow CLAUDE.md (commit locally when a stage passes its checks, leave unrelated user changes out,
    never push, tag or publish).
