# GitHub webhook

MIP can learn that an analysed repository changed, without polling.

1. Set a shared secret for the API: `MIP_GITHUB_WEBHOOK_SECRET=<long random string>`. Without it the endpoint answers `503` and records nothing.
2. In GitHub, repository (or organisation) **Settings > Webhooks > Add webhook**:
   - Payload URL: `https://<mip-host>/api/v1/webhooks/github`
   - Content type: `application/json`
   - Secret: the same string
   - Events: **Just the push event**
3. The repository URL registered in MIP must be the same repository as GitHub reports (https, ssh, with or without `.git` and a trailing slash all match).

## What a push does

- The push is stored as a change of that repository (once per GitHub delivery). Only pushes to the branch MIP analyses count; if no branch is set on the repository, any branch does.
- **Nothing is analysed automatically.** The project shows a banner: "N pushes since the last analysis. Results may be out of date."
- **Rescan and analyse** (or `POST /api/v1/projects/{id}/refresh`) rescans only the repositories that changed, keeps the latest snapshot of the others, and runs a new analysis. Earlier analyses stay as they are. Requirements whose assessment changed after a person accepted it return to review.
- The **Timeline** page lists analyses, decisions, readiness statements and pushes, newest first.

The signature (`X-Hub-Signature-256`) is the only proof of the sender, so requests without a valid one are rejected with `401`.
