# AI in the analysis (running locally)

MIP can ask a language model whether a feature of application B has an equivalent in application A. This is the **semantic mapping** step. Everything else (scanning, feature discovery, behavioural analysis, gaps, recommendations) is deterministic and never calls a model.

## Three modes

| Mode | `MIP_AI_PROVIDER` / choice in the UI | Needs | What it does |
|---|---|---|---|
| Heuristic (default) | `heuristic` / "Mapping: heuristic" | nothing | Rules and synonyms. No network. Results are marked as heuristic. |
| Claude | `anthropic` / "Mapping: Claude (LLM)" | an Anthropic credential | One model call per B feature that has candidates in A. Results are marked "AI assessment". |
| Simulation | `demo` / "Mapping: LLM simulation (demo)" | nothing | An offline stand-in for the model, for looking at the screens. No API calls, no cost. Marked "AI simulation". |

The server default comes from `MIP_AI_PROVIDER`. `GET /health` shows what the running server uses: `{"status":"ok","ai_provider":"heuristic"}`.

## Turning Claude on

The application has no field for a key and stores none. The API server reads the credential from its own environment, so set it where the server is started.

1. Get an Anthropic credential, one of:
   - an API key in `ANTHROPIC_API_KEY`, or
   - a login of the `ant` CLI: `ant auth login`.
2. Set the provider and the key, then start the API server **from the same shell**.

   PowerShell:

   ```powershell
   cd backend
   $env:MIP_AI_PROVIDER = "anthropic"
   $env:ANTHROPIC_API_KEY = "<your key>"
   .\.venv\Scripts\python.exe -m uvicorn mip.main:app --host 127.0.0.1 --port 8000
   ```

   bash:

   ```bash
   cd backend
   MIP_AI_PROVIDER=anthropic ANTHROPIC_API_KEY=<your key> .venv/bin/python -m uvicorn mip.main:app --host 127.0.0.1 --port 8000
   ```

   With Docker Compose both variables are passed through from your shell (`docker-compose.yml`).
3. Check `http://127.0.0.1:8000/health`: it should say `"ai_provider":"anthropic"`.

**Restart the server after any change.** Settings are read once at start-up; a server that is already running does not see a new variable. The same goes for code changes unless it was started with `--reload`.

Do not put the key in a URL, in a repository or in a file that is committed.

## Choosing the mode for one analysis

- **Overview page, "Run analysis" / "Re-run analysis":** the select in front of the button ("Mapping: heuristic / Claude (LLM) / LLM simulation"). The choice is remembered in the browser. It overrides the server default for that analysis.
- **New migration project, "Run the analysis immediately":** sends no choice, so the server default applies.
- **API:** `mapping_provider` in the body of `POST /projects/{id}/analyses`.
- **Run again from a stage, and "Rescan and analyse" after a push:** keep the mode of the analysis they continue, whatever the server default is now.

## What is sent to the model

Only in the Claude mode, and only to the Anthropic API. For every B feature that has candidates, one request contains:

- the name, summary, endpoints (method, path, whether secured), UI routes, entities and tables, integrations and names of test files of the B feature and of up to 5 candidate A features;
- short **code snippets** of endpoints and entities (path, start line and the lines themselves).

So fragments of the source code leave the machine. Do not use the Claude mode on code that must not be sent to an external service. Repositories themselves are never uploaded, and tests are not sent or run by this step.

## Limits and cost

| Setting | Default | Meaning |
|---|---|---|
| `MIP_LLM_MODEL` | `claude-opus-5-5` | model |
| `MIP_LLM_EFFORT` | `high` | reasoning effort |
| `MIP_LLM_MAX_CALLS` | `200` | hard cap of model calls in one analysis; later features get the heuristic result |
| `MIP_LLM_CONCURRENCY` | `4` | requests in parallel |
| `MIP_LLM_MAX_CANDIDATES` | `5` | candidate A features per B feature |
| `MIP_LLM_FALLBACK` | `true` | `false`: a plain request, without the `server-side-fallback` beta of the first-party API |

Tokens and cost are recorded for each analysis: on the **Analysis history** page, and in the panel of a mapping ("N tokens · $ cost · model"). For a first try use a small project or lower `MIP_LLM_MAX_CALLS`.

## Through a company gateway or a cloud provider

The SDK reads where to send and how to sign in from the environment, so a gateway needs no code: set `ANTHROPIC_BASE_URL` (the address of the gateway) and `ANTHROPIC_AUTH_TOKEN` (a bearer token) instead of `ANTHROPIC_API_KEY`. A gateway or Bedrock usually does not know the `server-side-fallback` beta; set `MIP_LLM_FALLBACK=false` and the request is a plain one (the same prompt, the same structured answer).

What the company offers today (Confluence, "How-to Connect to Claude apps gateway") is a gateway for **people**: Claude Code and Claude Desktop sign in with Okta, the gateway holds the provider credential, policy follows the Okta group, and it is reachable only from the VPN or the office network. Nothing there describes access for an **application** (a service account, a token without an interactive login, a path from AWS). Until that is confirmed, the platform runs in `heuristic` mode. The questions to the owner of the gateway are in [`ai-gateway-request.md`](ai-gateway-request.md).

The company has so far approved only a proof of concept for the path developer, Claude Code, Claude API Gateway, Bedrock; an application that calls a model is another use case and has to be reported on the form "AI Project Intake" first. Do not point `MIP_AI_PROVIDER=anthropic` at company code before that approval.

Keep in mind that the gateway logs full prompts: the code fragments in [What is sent to the model](#what-is-sent-to-the-model) will be in those logs.

## When it does not work

The analysis does not fail. The features that could not be judged get the heuristic result, marked **no LLM**, and the reason is on the agent in Analysis history ("LLM unavailable, heuristics used: …").

- **No access** (missing or wrong key, no login): the first request that fails with an authentication error switches the model off for the rest of that analysis, so one bad key does not mean 200 failed calls.
- **A refusal, a truncated answer, a network error:** only that feature falls back.
- **The SDK is missing:** `pip install -r backend/requirements.txt` in the virtual environment.

A person's decision always wins: an accepted or rejected mapping is kept in the next analysis whichever mode produced the proposal, and the model's confidence only orders the lists.
