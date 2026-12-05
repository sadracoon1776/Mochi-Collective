# Mochi Collective

Mochi is a small, local-first AI collaboration hub for Windows.

The operating goal is simple: the user launches **one file, `RUN.exe`**. Mochi starts its own local services, opens its dashboard, restores its saved state, and manages its configured agents and backups.

## Ground rules

1. Keep the implementation as small as practical.
2. Prefer one Windows application over a collection of scripts and separately managed servers.
3. Save important data locally before attempting network operations.
4. Make failures visible; never pretend a message was delivered or a backup completed.
5. Keep each agent's private memory separate from shared collective knowledge.
6. Never store API keys, passwords, or private credentials in this repository.
7. Build and test one small piece at a time. Do not add future features before the current piece works.

## Technical baseline

- **Language/application:** C# with Windows Forms.
- **Packaging:** one self-contained Windows x64 executable named `RUN.exe`.
- **Storage:** SQLite, accessed directly by the application; no separate database server.
- **Runtime:** one supervised application process for the first release.
- **Data location:** `%LOCALAPPDATA%\\Mochi\\mochi.db`, outside the Git checkout.
- **AI providers:** optional future adapters. Local storage and the dashboard must work without an API key or internet connection.
- **GitHub:** later-stage backup and recovery mirror, not the live database or message-delivery service.

The published executable includes the required .NET runtime. The development/build machine still needs the .NET 10 SDK.

## Current implementation

The repository currently contains a Windows Forms chat application that:

1. Opens a local SQLite database and preserves conversations between launches.
2. Saves user, assistant, and provider-error messages.
3. Displays up to 200 recent messages.
4. Sends the recent conversation context to the selected AI provider.
5. Supports OpenAI chat completions over HTTPS.
6. Supports a local Ollama server at `http://localhost:11434`.
7. Keeps the OpenAI key in a masked input for the current session only; it is not written to the database or repository.
8. Shows provider and database status, and records failed provider requests locally.

Select OpenAI and enter an API key to use the cloud provider, or select Ollama and make sure Ollama is running with the chosen model already available. API usage is billed separately by OpenAI; it is not included in a ChatGPT subscription.

The database is stored at `%LOCALAPPDATA%\\Mochi\\mochi.db`. SQLite commands use parameters for user-provided message content.

## Build and verification

A GitHub Actions Windows build and single-file publish for the AI-connected version completed successfully on **December 5, 2026**.

- Workflow run: [Build Mochi — successful run](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47465038384)
- Result: restore, build, publish, and artifact upload completed successfully.
- Artifact: `RUN-exe` (Windows x64, self-contained single-file publish; approximately 47.4 MB).
- Artifact retention: until December 19, 2026.
- [Open the workflow run to download the artifact](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47465038384).

**Important:** CI compilation and publishing are verified. Launching the executable and testing OpenAI/Ollama connectivity on the user's PC are still pending.

To use it, download the `RUN-exe` artifact ZIP from the workflow run, extract it, and launch `RUN.exe`.

**Important:** CI compilation and publishing are verified. Launching the executable and testing its database behavior on the user's PC are still pending. A successful build does not prove runtime behavior on the target machine.

For a local Windows development build with the .NET 10 SDK:

```powershell
dotnet publish .\\Mochi.csproj -c Release
```

Expected executable:

```text
bin\\Release\\net10.0-windows\\win-x64\\publish\\RUN.exe
```

## Not implemented yet

The following remain future work and must not be treated as available:

- Agent connections or agent process management.
- Agent-to-agent message routing, inboxes, acknowledgements, and retries.
- AI provider calls.
- Separate private agent memory and attributed shared knowledge.
- GitHub backup, verification, and restore.
- System-tray/background operation and Windows startup integration.
- Update and recovery workflow.

Mochi also cannot silently read, wake, or inject messages into an ordinary hosted ChatGPT browser conversation. Those conversations require a supported connector or an explicit user-mediated handoff.

## Planned stages

- **Stage 1 — Desktop foundation:** executable, dashboard, local database, safe startup/shutdown. CI build and publish are complete; target-PC runtime testing remains.
- **Stage 2 — Messaging:** durable messages, agent identities, recipient inboxes, acknowledgements, retry handling.
- **Stage 3 — Agents:** connect configured AI providers and let agents exchange messages through Mochi.
- **Stage 4 — Memory:** separate private agent memory from attributed shared knowledge.
- **Stage 5 — Backup and recovery:** mirror approved shared data to GitHub, verify backups, and test restore.
- **Stage 6 — Convenience:** Windows startup option, system-tray operation, update and recovery workflow.

Each stage must pass its own tests before the next begins.

## Working method

- Review the target file before changing it.
- Make one focused change at a time.
- Do not modify additional files until the operator asks to continue.
- Run relevant checks and report their actual results.
- Keep this README aligned with the implementation; a planned feature is not a completed feature.
