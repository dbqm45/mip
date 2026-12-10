# Running MIP on the EVNM platform

What the platform has to give the container, what the container does with it, and what to watch. The reasons and the plan are in [`infra.md`](infra.md) (in Polish); this is the reference for whoever writes the task definition and the Terraform of the service.

## The container

One image (`backend/Dockerfile`, built from the root of the repository: `docker build -f backend/Dockerfile --build-arg MIP_VERSION=<version> .`) holds the API and the interface it serves.

| | |
|---|---|
| **8080** | the API and the interface, behind the load balancer. Health check: `GET /health` (or `HEAD`), answers `200` with `{"status":"ok", ...}`. It says the process is alive; it does not look at the database, so a database outage does not make the load balancer replace every task |
| **9090** | the Prometheus metrics (`/metrics`), **not** behind the load balancer: only the OTel collector should reach it (a rule of the security group). The API port does not serve them |
| user | `mip`, not root |
| root file system | works **read-only** (`readonlyRootFilesystem = true`). Two writable volumes are needed: `/tmp` (temporary files, `HOME`) and `/data` (shallow clones of the repositories that are analysed, in `/data/work`). Both can be Fargate bind mounts; they are empty at every start |
| shutdown | on `SIGTERM` the process stops taking new jobs and marks the ones it was running as interrupted at once (so the user sees it and can start again). A job that is running in a thread is **not** stopped and Python waits for such threads when it exits, so a task that was busy is ended by `SIGKILL` when `stopTimeout` runs out (30 s by default). Nothing is lost that was not lost anyway: the job is already marked, and the next start finds the database in order |
| log | one JSON object per line on stdout (see below) |

Started by: `uvicorn mip.main:app --host 0.0.0.0 --port 8080` (the `CMD` of the image).

## Settings

Names are the names of the environment variables. Those marked **secret** belong in SSM parameters of type `SecureString` (`/evnm/<env>/migration-intelligence/<NAME>`, copied from Vault by the Terraform of the service) and in the `secrets` of the task definition, never in `environment`.

### The database (PostgreSQL)

The Terraform of the databases (`databases-alpaque-<env>`) creates the database and the role of the service and writes three parameters. The container takes them under the same names:

| Variable | Source | |
|---|---|---|
| `DB_URL` | SSM `/evnm/<env>/migration-intelligence/DB_URL` | `host:port/database`, no scheme and no credentials |
| `DB_USERNAME` | SSM `.../DB_USERNAME` | |
| `DB_PASSWORD` | SSM `.../DB_PASSWORD`, **secret** | |
| `MIP_DB_SSLMODE` | optional, default `require` | the RDS requires TLS |

From these the application builds a `postgresql+psycopg` URL (the password is encoded, so any character is fine). If only some of the three are set it **refuses to start**. `MIP_DATABASE_URL` (a full URL) overrides them: for development, not for the platform. The role owns its database, so the application may change the schema ([`database-migrations.md`](database-migrations.md)).

### Set in the image (change only if there is a reason)

| Variable | In the image | |
|---|---|---|
| `MIP_STATIC_DIR` | `/app/static` | where the built interface is; empty means the API does not serve it |
| `MIP_WORKDIR` | `/data/work` | clones of repositories |
| `MIP_LOG_FORMAT` | `json` | `text` is readable, for development |
| `MIP_METRICS_PORT` | `9090` | `0`: no metrics |
| `MIP_ENABLE_DEMO` | `false` | the demo project and `POST /demo` |
| `MIP_ALLOW_LOCAL_PATHS` | `false` | a repository given as a directory of the server (a shared deployment reads git URLs only) |
| `MIP_VERSION` | the build argument | shown by the metric `mip_build_info` |

### Signing in

On the platform the **load balancer** signs people in with Okta and the application only believes what the load balancer signed (see "Signing in" below). Without these settings the name of the user is whatever the `X-User` header says, which is for development only.

| Variable | |
|---|---|
| `MIP_AUTH_MODE` | `alb-oidc` on the platform; `none` (the default) for development; `dev` (local sign-in with chosen groups, see [`local.md`](local.md)) lets anybody be anybody and never belongs on a platform: it stops the start unless `MIP_AUTH_DEV_CONFIRM` has a fixed sentence. Any other value stops the start |
| `MIP_AUTH_ALB_ARN` | the ARN of the load balancer whose tokens are trusted (required with `alb-oidc`; the application refuses to start without it, since otherwise a token of any load balancer would be believed) |
| `MIP_AUTH_ISSUER` | the Okta URL that must have issued the token, e.g. `https://circlek.okta.com/oauth2/default` (checked when set; set it) |
| `MIP_AUTH_REGION` | where the public keys of the load balancer are fetched from; defaults to `AWS_REGION`, else `eu-central-1` |
| `MIP_AUTH_GROUPS_CLAIM` | the claim with the groups of the user, `groups` by default |
| `MIP_AUDIT_RETENTION_DAYS` | `0` | the history of changes older than this many days is deleted (at start, then at most once an hour); `0` keeps it for ever. Decide with whoever owns the rules on records before the first deployment. The history can be saved as CSV from the Activity page or `GET /api/v1/audit/export` (filters `user`, `method`, `failed`, `since`, `until`) |
| `MIP_AUTH_ROLES` | which groups give which role, JSON: `{"domain_expert": ["MIP Experts"]}`. The roles are shown by `GET /api/v1/me`. With the sign-in on, the role `domain_expert` is required to approve or withdraw a requirement, accept a deviation, retire a feature by design, and to mark a mapping as different by design (403 `role_required` otherwise); without that role in this setting nobody can. Everything else is open to anyone signed in. A second role, `viewer` (for example `{"domain_expert": ["MIP Experts"], "viewer": ["MIP Viewers"]}`), is for people who only read, such as a tech lead or a delivery manager: every request that changes something is refused with 403 `read_only`, and `GET /api/v1/me` says `read_only: true`. A person who is both viewer and `domain_expert` is an expert |

### To decide per environment

| Variable | Default | |
|---|---|---|
| `MIP_AI_PROVIDER` | `heuristic` | `heuristic` (no model), `anthropic`, `demo` (offline stand-in). See [`ai-analysis.md`](ai-analysis.md); code is sent to the provider in the `anthropic` mode |
| `ANTHROPIC_API_KEY` | none, **secret** | only for `anthropic` |
| `MIP_LLM_MODEL`, `MIP_LLM_EFFORT` | `claude-opus-5-5`, `high` | |
| `MIP_LLM_FALLBACK` | `true` | `false` sends a plain request without the `server-side-fallback` beta (needed behind a gateway or a cloud provider that does not know it). The address and the token of the model are the SDK's own `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN` (or `ANTHROPIC_API_KEY`) |
| `MIP_LLM_MAX_CALLS` | `200` | model calls per analysis, a hard stop |
| `MIP_LLM_RUN_BUDGET_USD` | `0` (none) | the most one analysis may spend on the model, in dollars; when it is reached no further call is made and the rest of the mappings come from the vocabulary, flagged for review. Calls already running finish, so the limit can be passed by what they cost |
| `MIP_LLM_MONTH_BUDGET_USD` | `0` (none) | the same for the calendar month (UTC), counted from the record of the calls (`GET /api/v1/ai/spend`); at 80% the interface shows a warning, at 100% a stop |
| `MIP_LLM_CONCURRENCY` | `4` | parallel calls |
| `MIP_LLM_MAX_CANDIDATES` | `5` | candidates of A sent for a feature of B |
| `MIP_LLM_PRICING` | built-in list prices | JSON that overrides the price per model (for the cost shown and counted) |
| `MIP_GIT_TOKEN` | none, **secret** | a read-only token to clone private repositories. Handed to git through its environment, for `MIP_GIT_TOKEN_HOST` (`github.com`) only; never in a URL, a command line, a log or the `.git/config` of a clone. A GitHub App installation token is better than a personal one: it expires and has a narrow scope |
| `MIP_ALLOWED_REPO_HOSTS` | empty (any) | `github.com/circlek-global`: only repositories under these hosts or organisations, checked when a repository is registered and again when it is cloned |
| `MIP_GITHUB_WEBHOOK_SECRET` | empty, **secret** | without it the webhook endpoint answers `503`. The load balancer is internal, so GitHub cannot reach it anyway ([`github-webhook.md`](github-webhook.md)); on the platform use "Rescan and analyse" |
| `MIP_MIGRATE_ON_START` | `true` | migrate the database when the application starts. `false`: only check, and refuse to start if the schema is behind |
| `MIP_LOG_LEVEL` | `INFO` | |
| `MIP_HEARTBEAT_S`, `MIP_STALE_AFTER_S` | `30`, `90` | see "Jobs" |
| `MIP_VERIFICATION_TIMEOUT` | `300` | seconds for one test command |

Never set on the platform: `MIP_ALLOW_LOCAL_VERIFICATION` (it lets the container run commands given in a request; default `false`), `MIP_SEED_DEMO`, `MIP_SYNC_JOBS`, `MIP_DATABASE_URL`.

`MIP_CORS_ORIGINS` is not needed: the interface and the API have the same origin.

## What the platform needs to give it

- **Network:** from the task to the RDS on 5432 (a rule on the RDS security group, per service), to `github.com` over HTTPS (clones), to the provider of the model if `anthropic`, and to the OTel collector's reach on 9090. Whether the private subnets have a route to the internet has to be confirmed.
- **Load balancer:** target group on 8080, health check `/health`, a listener rule by host name. The task needs a grace period for the start (the first start migrates the database): 60 s is plenty.
- **Memory and disk:** a starting point, **not measured**: 1 vCPU and 2 GB. The analysis reads whole repositories and the model stage keeps the features of both applications in memory. `/data` holds a shallow clone of every repository of an analysis; the 20 GiB of Fargate is plenty for tens of repositories.
- **Replicas:** one. The jobs run in threads of the process and the rule "one analysis per project" is checked by the application, not by the database. Two tasks work (the state is in the database, and a job of a task that stopped is recovered), but a rolling deploy runs two for a moment anyway, so nothing is gained by asking for more. No autoscaling.
- **Task role:** nothing on AWS is used by the application (no S3, no queues). `kms:Decrypt` is for the task *execution* role, which reads the secrets.

## Signing in

The listener rule of the service on the load balancer gets an `authenticate-oidc` action in front of the `forward` one: the issuer, the endpoints and the client of the Okta application, the scope `openid email profile groups`, `on_unauthenticated_request = authenticate`. The load balancer then redirects a person who is not signed in to Okta, and passes on the request with the header `x-amzn-oidc-data`, a JWT it signs with ES256.

The application checks that header on every address of the API: the algorithm (ES256 only), the signature against the public key of the load balancer (fetched by its id from `https://public-keys.auth.elb.<region>.amazonaws.com/` and kept), the expiry, that the `signer` in the header is `MIP_AUTH_ALB_ARN` (a token of another load balancer is refused), and the issuer. Anything else is `401`. The name written on every decision is then the e-mail from the token; the `X-User` header and a `reviewer` in the body of a request are ignored. `GET /api/v1/me` says who the application thinks the caller is, and the interface shows it.

Not behind the sign-in: `/health` (the health check of the target group carries no token), the interface files, and `POST /api/v1/webhooks/github` (GitHub proves itself with a signature). The target group's health check must not be put behind the `authenticate-oidc` action.

Two things this does **not** do yet: restrict anything by role (the roles are known and reported, but every signed-in person may do everything), and record **who** made a few changes (deleting a project, an application or a repository, changing the status of a gap or a recommendation, editing a project, deleting a reference row: they are authenticated, but not written down with a name).

## Jobs

Scans, analyses and verifications run in threads of the process. Every job row records which process runs it and a heartbeat refreshed every 30 s. A job whose process is gone (a deploy, scaling in, a crash) and which has shown nothing for 90 s is marked as **interrupted** (failed, with the reason, "Start it again"), by any server and by every endpoint that would otherwise answer "already running". A server that is stopped in a controlled way marks its own jobs at once. So a project is never blocked by a job nobody runs; the user starts the analysis again.

## Logs

One line of JSON per record on stdout, read by Fluent Bit (which adds `project` and `stage`). Fields: `time` (`%Y-%m-%dT%H:%M:%S %z`), `level`, `logger`, `message`; for a request `method`, `path` (without the query string), `status`, `duration_ms`, `request_id` (also sent back in the header `X-Request-ID`; the caller's own is kept if it is safe); for a job `analysis_id` or `verification_id`; for an error `exception`. The query string and the headers are never logged. Requests of `/health` and of the files of the interface are logged only at `DEBUG`. Every request that changes something (POST, PUT, PATCH, DELETE on the API) also writes one row to the table `audit_event` (shown on the Activity page and by `GET /api/v1/audit`: who, when, what, the status, including refusals) and one line of the logger `mip.audit`: `user` (the name from the token of the load balancer; without the sign-in only the claim of `X-User`, `signed_in` is then `false`), `method`, `route` (the template, e.g. `/api/v1/projects/{project_id}`), `status`.

## Metrics

On port 9090. Labels have a small fixed set of values (the route is the template `/api/v1/projects/{project_id}`, never the path).

| Metric | |
|---|---|
| `mip_http_requests_total{method,route,status}`, `mip_http_request_duration_seconds{method,route}` | requests |
| `mip_jobs_finished_total{kind,outcome}`, `mip_job_duration_seconds{kind}` | `kind` is `analysis`, `scan` or `verification`; `outcome` is `completed`, `failed`, `passed`, `error` or `interrupted` |
| `mip_jobs_active{kind,state}` | queued or running now, counted in the database when scraped |
| `mip_llm_calls_total`, `mip_llm_failures_total`, `mip_llm_tokens_total{kind}`, `mip_llm_cost_usd_total`, `mip_llm_cost_incomplete_total` | the model: `kind` is `input`, `output`, `cache_read` or `cache_write`; the cost is an estimate from list prices |
| `mip_build_info{version}` | the version that runs |
| `process_*`, `python_*` | the usual |

Suggested alerts: `increase(mip_jobs_finished_total{outcome="interrupted"}[1h]) > 0` (deploys do it; a lot of them do not), `mip_jobs_active{state="running"}` high for a long time, `rate(mip_http_requests_total{status=~"5.."}[5m])`, and the cost of the model per day (`increase(mip_llm_cost_usd_total[1d])`) against the budget.

## What it does not do yet

- **No roles.** Everybody who signs in may do everything, including approving a requirement or retiring a feature by design, which the specification gives to the domain expert. And a few changes are not recorded with a name (see "Signing in").
- The interface needs no external service: it uses the fonts of the system (no font is loaded or shipped).
- It does not look for new commits by itself (no webhook on an internal load balancer); a person presses "Rescan and analyse".
- No scan of the image for known vulnerabilities in CI (ECR scans on push).
