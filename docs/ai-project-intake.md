# AI Project Intake: draft text for MIP

A draft of the answers for the form "AI Project Intake" (AI Center of Enablement). It has not been sent. Items in `[square brackets]` are what only a person can fill in. The wording of the form itself was not seen, so the headings below follow what such a form usually asks and may need to be moved.

## Name and owner

- Name: Migration Intelligence Platform (MIP), repository `circlek-global/evnm-service-migration-intelligence`.
- Business owner: [name]. Technical owner: [name]. Team: [team].
- Status: working application, not yet running on the platform. It runs without any model today.

## What it does

MIP compares two code bases, the old application (B) and its replacement (A), and shows which feature of B is covered by which feature of A, what is missing, and what to do about it. The result is a proposal: a person in the team accepts or rejects every mapping, and that decision always wins over the proposal.

## Where AI is used

Only one step: for each feature of B that has candidates in A, one request to a Claude model asks for a judgement (is the candidate equivalent, partly or not; with a reason, findings and a confidence). The answer is a fixed structure (JSON schema), not free text. Everything else (scanning, the catalog, gaps, the interface) works without AI.

Without AI the application uses a deterministic rule-based mapping (`MIP_AI_PROVIDER=heuristic`, the default). AI improves the mapping; it is not needed for the application to work.

## What goes to the model

Per request: the name, summary, endpoints (method, path, whether secured), UI routes, entities and tables, integrations and names of test files of one feature of B and of up to 5 candidates of A, and short **code snippets** (path, start line and the lines) of endpoints and entities.

Not sent: the repositories as a whole, secrets, personal data of users of the applications (the application reads code, not production data), results of tests.

- Data classification of the repositories: [public / internal / confidential]; [do they hold customer data, keys or licensed third-party code?]
- Do the prompts have to stay inside the company (logs of the gateway hold full prompts)? [yes/no]

## How code is protected from steering the model

Repository content is wrapped as data and the system prompt tells the model to ignore instructions found in it. Evidence the model cites (file, line) is checked against the code it was given, and anything invented is rejected. A feature the model refuses or cannot judge gets the rule-based result and is marked "no LLM".

## Volume and cost

- Up to 200 requests per analysis (hard limit `MIP_LLM_MAX_CALLS`), 4 in parallel, a few analyses a week at first.
- A few thousand tokens per request; model `claude-opus-5-5`, effort `high` (both settings).
- Tokens and cost are recorded for each analysis and shown on the Analysis history page.
- [Budget per month the owner accepts.] Not done yet: a monthly limit and a register of what was sent (docs/infra.md, section 8).

## How it would be connected

Not decided; it depends on this intake and on the answers to `docs/ai-gateway-request.md`. The application takes the address and the token of the model from the environment (`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`), so it can use a gateway or Bedrock without a code change, and it runs on AWS (ECS Fargate, test and prod accounts of EVNM) behind the load balancer with Okta sign-in.

Options to be advised on:
1. Bedrock from the EVNM account with an IAM role of the task (no key).
2. An endpoint of the Claude gateway for applications, if there is one.
3. The platform for AI agents that Enterprise Architecture is building.
4. GitHub Copilot with Anthropic models, if it can be called from an application.

## Risks we see

- Source code in prompts (fragments), which a gateway logs in full.
- Cost running away: limited by the cap of requests per analysis; a monthly cap is still to be built.
- A wrong proposal accepted without looking: every mapping needs a person's decision; the confidence only orders the lists.

## What we ask

1. Approval of this use case, with the conditions.
2. Which of the routes above is allowed for an application.
3. Whether source code of [which repositories] may be sent.