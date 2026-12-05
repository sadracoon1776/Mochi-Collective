# Mochi Collective

Mochi is a local-first AI assistant and future multi-agent collaboration hub for Windows.

The first-release goal is one self-contained Windows x64 application: `RUN.exe`. Important data lives on the PC in SQLite under `%LOCALAPPDATA%\\Mochi\\mochi.db`. GitHub is a source and later backup/recovery mirror, not the live database or real-time message bus.

## Ground rules

1. Keep the implementation as small as practical.
2. Save important data locally before network operations.
3. Make failures visible; never claim an action succeeded without confirmation.
4. Keep credentials out of the repository and database.
5. Keep private agent memory separate from shared collective knowledge.
6. Build and test one small piece at a time. A feature is not complete just because code was committed.

## Technical baseline

- C# / Windows Forms on .NET 10.
- Self-contained, single-file Windows x64 publish named `RUN.exe`.
- SQLite local storage; no separate database server.
- OpenAI cloud chat adapter and local Ollama chat adapter.
- OpenAI API key is currently entered into a masked field and kept only in application memory for that session. It is not saved to disk.
- Ollama must be installed, running locally, and have the selected model available.

## Current implementation

- Persistent local chat history.
- OpenAI chat completions over HTTPS.
- Local Ollama chat at `http://localhost:11434/api/chat`.
- Explicit long-term memories in a separate SQLite table. Use `/remember your fact here` to save one and `/memories` to list them. The most recent 40 saved memories are included in the AI system context.
- Persistent local goal and task tracking in separate SQLite tables:
  - `/goal description` — create an active goal (maximum 500 characters).
  - `/goals` — list goals and their IDs/status.
  - `/pause ID` — pause an active goal.
  - `/resume ID` — resume a paused goal.
  - `/done ID` — mark a goal completed.
  - `/task GOAL_ID description` — add a pending task to an active goal (maximum 500 characters).
  - `/tasks` or `/tasks GOAL_ID` — list pending and completed tasks.
  - `/task-done ID` — complete a pending task while its parent goal is active.
- Memory, goal, and task commands run locally and do not require an AI provider or API key.
- Tasks are durable manual checklists attached to active goals; they are not generated or executed autonomously.
- The database is created automatically on first launch; existing databases gain new tables through `CREATE TABLE IF NOT EXISTS`.

These are persistence and manual tracking features. Mochi does **not** yet autonomously execute goals, run scheduled background cycles, operate the filesystem, or control other applications.

## Build and verification

The AI-connected source version passed GitHub Actions restore, build, single-file publish, and artifact upload on December 5, 2026:

- [Successful AI-chat build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47465038384)
- Artifact: `RUN-exe`, approximately 47.4 MB, retained for 14 days after that run.

The goal-manager and task-tracking changes also passed Windows restore, build, single-file publish, and artifact upload:

- [Successful goal-manager build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47465314196)
- [Latest task-tracking build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47465314196)

A successful CI build verifies compilation and publishing, not runtime behavior on the user's PC. OpenAI and Ollama connectivity and local command behaviour still require a target-PC test.

To download the latest verified build, open the relevant successful workflow run, download the `RUN-exe` artifact ZIP, extract it, and launch `RUN.exe`.

For a local Windows development publish with the .NET 10 SDK:

```powershell
dotnet publish .\\Mochi.csproj -c Release
```

## Not implemented yet

- Automatic goal breakdown and autonomous execution.
- Scheduled wake-up / bounded work cycles and a reliable stop switch.
- Tool permissions and approval gates for file, shell, web, and application actions.
- Agent identities, inboxes, acknowledgements, retries, and multi-agent coordination.
- Automatic memory extraction, source/confidence tracking, and semantic retrieval.
- GitHub backup verification and restore.
- Windows startup and system-tray/background operation.

Mochi cannot silently read, wake, or inject messages into an ordinary hosted ChatGPT browser conversation. Such integration requires a supported connector or explicit user-mediated handoff.

## Planned stages

1. **Desktop and local storage:** complete; target-PC runtime testing remains.
2. **AI chat:** OpenAI and Ollama adapters implemented; target-PC provider testing remains.
3. **Persistent memory, goals, and task lists:** explicit local memory, goal-state tracking, and manual tasks attached to goals implemented; CI verified.
4. **Bounded autonomy:** task breakdown, scheduled cycles, iteration/time budgets, pause/stop controls, and durable execution logs.
5. **Safe tools:** narrowly scoped tools with approval gates for consequential actions.
6. **Collective:** multiple agent identities, private memory boundaries, durable message delivery and acknowledgements.
7. **Backup and recovery:** verified GitHub mirror and tested restore.
8. **Convenience:** Windows startup, tray mode, updates, and recovery.

A goal manager is not an autonomous worker yet. Each stage must pass its own checks before expanding Mochi's permissions or autonomy.
