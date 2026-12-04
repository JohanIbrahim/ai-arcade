# Stage 16: the hand-in documents

## README.md
Player instructions first: which file to download, how to install it on Windows or Linux, the first-run pop-up
field by field, how to switch provider without code, and where data and the key are kept. Then the rules and
ranking of each game (taken from the code: gateway/results.py, case.py, kitchen/rules.py, quiz/rules.py), the
cost table to fill from reports/summary.json, a short developer quickstart and a troubleshooting table.

## DEVELOPING.md
Everything a collaborator needs: prerequisites, setup/start/stop, the folder map, ports, why each service has its
own virtualenv, every test/eval/attack command, the steps to add a fourth game, and the pull-request rules
(branch, run tests + evals + secret scan, never commit .env).

## ARCHITECTURE.md
The diagram (browser, Caddy, Nuxt, gateway, three games, harness, model adapters, databases), one click followed
step by step with the headers that carry it (cookie, x-forwarded-for, x-internal-secret, x-player-id,
x-request-id, /internal/results), the failure table (what is caught where and what the player sees), every
endpoint, and where each kind of data lives in each build.

## SECURITY.md
The threat model, each control with the test that proves it, the response-scan and attack results, the steps
for the HTTP-versus-HTTPS Wireshark screenshots, why Caddy 2.11.9 is pinned, and what npm audit, pip-audit and
the secret scan found and what was done.

## PRODUCTION.md
Brief section 9: eval gates in CI and which cases block a release, live sampling, the dashboard and alert
thresholds, budgets and timeouts (marked "built" where they already exist), the log fields, the never-log rules
and the retention of logs and traces.
