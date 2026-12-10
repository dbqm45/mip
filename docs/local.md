# Running MIP on your machine

```
python scripts/dev.py
```

That is all. The first run makes the Python environment of the backend (`backend/.venv`) and installs the packages of the backend and of the interface; later runs start at once. Then:

- the interface is at **http://localhost:5173**, the API and its documentation at http://localhost:8000/docs;
- a demo project is made from the sample repositories in `samples/` (11 microservices, an analysis, reviewer decisions), so there is something to look at;
- **Ctrl+C** stops both.

Needs Python 3.11 or newer and Node.js 20 or newer. Works on Windows, macOS and Linux.

| Option | |
|---|---|
| `--reset` | start with a fresh database (`backend/mip-dev.db`; your development database `backend/mip.db` is never touched) |
| `--no-demo` | do not make the demo project |
| `--no-auth` | no sign-in at all: a name field in the sidebar, nothing is restricted |
| `--open` | open the interface in the browser |
| `--api-port N`, `--ui-port N` | other ports, when 8000 or 5173 are taken. Another copy of the interface in the same folder needs `--bypass-lock`, which goes to vite |

Anything you set in the environment first is kept: for example `MIP_AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` (see [`ai-analysis.md`](ai-analysis.md)).

## Signing in locally

The platform signs people in through the load balancer and Okta (see [`deployment.md`](deployment.md)); there is no load balancer on a laptop. So the script starts MIP in the **local sign-in** (`MIP_AUTH_MODE=dev`):

- in the sidebar you write a name and tick the groups you belong to;
- the roles follow from the groups as they would from the company sign-in: tick **MIP Experts** to be a domain expert, who may approve or withdraw a requirement, accept a deviation, retire a feature by design and mark a mapping as different by design. Without it those buttons are disabled and the API answers 403;
- what you do is written to the history of changes (the **Activity** page) under your name.

This is **no real sign-in**: anybody can be anybody, with any group. That is why it refuses to start unless `MIP_AUTH_DEV_CONFIRM` carries a fixed sentence (the script sets it), and why it must never be set on a platform. The container image does not set it.

## Without the script

```
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\...
.venv/bin/python -m uvicorn mip.main:app --port 8000
cd ../frontend && npm install && npm run dev
```

`scripts/demo.sh` does the same for bash with its own demo database.