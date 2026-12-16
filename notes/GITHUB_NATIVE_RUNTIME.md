# MOCHI GitHub-Native Runtime

## Runtime direction

MOCHI's orchestration can execute inside GitHub Actions. Each scheduled or event-
triggered workflow invocation is a bounded wake cycle: restore permitted state,
load MOCHI's identity and objectives, invoke a configured model adapter, validate
the result, record the outcome, and stop. GitHub-hosted jobs are not a continuous
process; the next invocation starts in a fresh runner.

The existing `AgentAdapter` protocol in `mochi/core.py` is MOCHI's model socket.
It deliberately accepts only a system prompt and user message and returns text.
It does not grant tools, authorize external actions, or replace MOCHI's identity.

## First provider adapter

`mochi/model_provider.py` implements that contract for OpenAI-compatible
`/chat/completions` endpoints. It uses only Python's standard library, so it
does not add a package dependency. A compatible endpoint can be selected through
environment variables:

- `MOCHI_MODEL_BASE_URL`: HTTPS API base URL, usually ending in `/v1`.
- `MOCHI_MODEL_NAME`: model identifier understood by that endpoint.
- `MOCHI_MODEL_API_KEY`: API key supplied as a runtime secret.

The adapter rejects non-HTTPS URLs, URLs containing embedded credentials,
query strings, or fragments. It uses bounded timeouts and response sizes and
does not include provider response bodies or authorization headers in errors.
Provider output remains untrusted text.

## GitHub Actions execution plan

The next slice will add a manually triggerable GitHub Actions wake workflow,
then a conservative schedule after manual operation is verified. Provider
credentials must be stored as GitHub Actions secrets, never committed to the
repository or printed in logs.

Runtime state needs a separate privacy and integrity decision before unattended
wake cycles are enabled. A normal GitHub-hosted runner is ephemeral. Public
repository commits and workflow logs are not acceptable storage for private
agent memories. The workflow must not silently persist private state to the
repository. A later state backend must define encryption, access, retention,
recovery, and audit behavior.

## Boundaries

- The provider is replaceable; identity, personality, memories, objectives,
  permissions, and collective principles remain MOCHI-owned.
- The provider receives only the prompt and message passed to it.
- Model text is untrusted and cannot grant itself capabilities.
- No model response may directly merge code, change permissions, publish
  messages, or perform other consequential actions without the existing review
  and authorization path.
- The initial adapter is not a sandbox. Do not load untrusted Python adapters
  into the host process.
- An OpenAI-compatible API is a common interface, not a guarantee that every
  model provider supports identical parameters or behavior.
