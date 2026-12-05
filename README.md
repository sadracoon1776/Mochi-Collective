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
- Durable local activity history in SQLite. `/activity` shows the latest 20 events; `/activity 1-100` selects how many recent events to display. Goal creation/status changes, task creation/completion, approved plan creation, and execution requests are recorded with UTC timestamps.
- Persistent execution policy controls in SQLite:
  - `/execution-status` — show whether execution is enabled and the configured limits.
  - `/execution-stop` — persistently disable execution; a disable event is recorded when the state changes.
  - `/execution-enable` — currently refuses to enable execution because no task executor exists yet.
  - `/execution-request TASK_ID` — create a durable request for a pending task whose parent goal is active. Creating a request does not approve or run it.
  - `/execution-history` — show the latest 20 execution requests; `/execution-history 1-50` selects the number to display.
  - Execution requests are stored in SQLite with status and lifecycle timestamps. New requests start as `PENDING_APPROVAL`; an open-request constraint prevents duplicate pending/approved/running requests for the same task.
  - Execution defaults to disabled, with a maximum of 1 task per run and 60 seconds per run. Database constraints cap the configurable limits at 5 tasks and 300 seconds. These are policy settings only; no autonomous task execution or request-approval command is implemented.
- AI-assisted goal planning:
  - `/plan GOAL_ID` — ask the currently selected AI provider to propose 3–8 tasks for an active goal.
  - `/show-plan` — display the current unapproved proposal again.
  - `/approve-plan` — save the proposed tasks to the local database in one transaction.
  - `/reject-plan` — discard the proposal without saving tasks.
- A proposed plan is held in application memory only. Closing Mochi discards an unapproved proposal. No proposed task is saved until the user explicitly approves it.
- Memory, goal, and task commands run locally and do not require an AI provider or API key. The `/plan` command does require the selected provider to be configured and available.
- Tasks are durable manual checklists attached to active goals; Mochi does not execute them autonomously.
- The database is created automatically on first launch; existing databases gain new tables through `CREATE TABLE IF NOT EXISTS`.

These are persistence, planning, and manual tracking features. Mochi does **not** yet autonomously execute goals, run scheduled background cycles, operate the filesystem, or control other applications.

## Build and verification

The execution-request-ledger version passed GitHub Actions restore, build, single-file publish, and artifact upload on December 5, 2026:

- [Latest successful execution-request-ledger build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47517409425)
- [Previous successful execution-policy build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47515846688)
- [Previous successful activity-history build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47510943760)
- [Previous successful AI-planning build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47509599044)
- Artifact: `RUN-exe` (download the artifact ZIP from the workflow run; artifacts are retained for 14 days).

Earlier milestones:
- [Successful AI-chat build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47465038384)
- [Successful goal-manager build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47465314196)
- [Successful task-tracking build](https://github.com/sadracoon1776/Mochi-Collective/actions/runs/47509256647)

A successful CI build verifies compilation and publishing, not runtime behavior on the user's PC. OpenAI and Ollama connectivity, planning responses, and local command behaviour still require a target-PC test.

To download the latest verified build, open the latest successful workflow run, download the `RUN-exe` artifact ZIP, extract it, and launch `RUN.exe`.

For a local Windows development publish with the .NET 10 SDK:

```powershell
dotnet publish .\\Mochi.csproj -c Release
```

## Not implemented yet

- Autonomous execution of approved tasks.
- A task executor, scheduled wake-up, and bounded work cycles. The persistent disable control exists, but it cannot stop a worker because no worker is installed.
- Tool permissions and approval gates for file, shell, web, and application actions.
- Agent identities, inboxes, acknowledgements, retries, and multi-agent coordination.
- Automatic memory extraction, source/confidence tracking, and semantic retrieval.
- GitHub backup verification and restore.
- Windows startup and system-tray/background operation.

Mochi cannot silently read, wake, or inject messages into an ordinary hosted ChatGPT browser conversation. Such integration requires a supported connector or explicit user-mediated handoff.

## Planned stages

1. **Desktop and local storage:** complete; target-PC runtime testing remains.
2. **AI chat:** OpenAI and Ollama adapters implemented; target-PC provider testing remains.
3. **Persistent memory, goals, tasks, AI-assisted planning, execution policy, and execution-request ledger:** implemented and CI verified; planning requires explicit user approval before tasks are saved. Execution requests are durable but remain pending approval; execution policy defaults to disabled and no executor exists yet.
4. **Bounded autonomy:** add explicit request approval/rejection, then implement a narrowly scoped task executor with enforced iteration/time budgets and an effective pause/stop mechanism. Execution must remain unavailable until these controls are implemented and verified.
5. **Safe tools:** narrowly scoped tools with approval gates for consequential actions.
6. **Collective:** multiple agent identities, private memory boundaries, durable message delivery and acknowledgements.
7. **Backup and recovery:** verified GitHub mirror and tested restore.
8. **Convenience:** Windows startup, tray mode, updates, and recovery.

A planner is not an autonomous worker yet. Each stage must pass its own checks before expanding Mochi's permissions or autonomy.
