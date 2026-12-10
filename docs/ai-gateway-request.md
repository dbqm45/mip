# Request to the owner of the AI gateway (draft)

A text to send (ServiceNow, "Request Cloud Infrastructure Consulting", or a message to the AIGW product owner). It has not been sent. Edit the names and the date before sending.

## Before this: the intake

The AI Center of Enablement approved only a proof of concept for one path: developer, Claude Code, Claude API Gateway, AWS Bedrock, Claude models. Every use of AI has to be reported on the form "AI Project Intake", and an approval for a tool in one case does not cover another. MIP (an application that calls a model) is a different case, so the intake comes first and this text goes with it or after it. The Claude Apps Gateway is meant for signing in users; Enterprise Architecture is building a platform for AI agents, which may be the right place for MIP in the end. GitHub Copilot, which offers Anthropic models, is another route to ask about.

## Subject

Access to the Claude gateway for an application (EVNM Migration Intelligence), not for a person

## Context

Migration Intelligence (MIP) is an internal web application that compares two code bases (an old application and its replacement) and proposes which feature of one is covered by which feature of the other. It will run on the EVNM platform (ECS Fargate, private ALB, test and prod AWS accounts). For each feature it sends a few code fragments (endpoints, entities, short descriptions) to Claude and gets back a structured judgement.

We have read "How-to Connect to Claude apps gateway". It describes access for people (Claude Code, Claude Desktop, Okta sign-in, VPN or office network). We could not find how an application can use the gateway.

## Questions

1. Is there access for an application without an interactive login (a service account, or a token issued through Okta for a service)? How is it requested and who owns it?
2. Does the gateway offer an endpoint compatible with the Anthropic SDK (a base URL and a bearer token: `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`)? Which models are available?
3. Which API features work through it? We use structured output (`output_config` with a JSON schema), prompt caching (`cache_control`) and no beta. If a beta is not supported we switch it off (`MIP_LLM_FALLBACK=false`).
4. May traffic come from the EVNM AWS VPC (private subnets of the test and prod accounts)? Today the gateway is reachable only from Fortinet VPN and the Warsaw office network.
5. The gateway logs full prompts. Is that acceptable for fragments of company source code, and who can read those logs and for how long?
6. If the answer to 1–4 is no: may we call Bedrock directly from the EVNM account, with an IAM role of the ECS task and no key? Who approves that?
7. Cost and limits: is there a budget or a quota per application or per group?

## Expected use

- Up to 200 model calls per analysis (`MIP_LLM_MAX_CALLS`), 4 in parallel (`MIP_LLM_CONCURRENCY`), a few analyses a week at first.
- Model `claude-opus-5-5`, effort `high` (both configurable).
- Input: code fragments and descriptions of one feature of each application, a few thousand tokens per call. The repositories are not uploaded.
- Until the answer comes the application runs without a model (`MIP_AI_PROVIDER=heuristic`), so nothing is blocked.

## What we need back

An endpoint and a way to get a token (or the decision to use Bedrock), the list of supported features, the network path from AWS, and the written approval to send source code (task 30 of the project).
