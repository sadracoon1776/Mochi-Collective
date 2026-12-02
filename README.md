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

## Proposed technical baseline

This is the simplest proposed starting point, subject to the operator's approval:

- **Language/application:** C# with a Windows Forms desktop application.
- **Packaging:** one self-contained Windows executable named `RUN.exe`.
- **Storage:** SQLite, accessed directly by the application; no separate database server.
- **Runtime:** one supervised application process for the first release; no separate Node.js services, containers, or background servers.
- **Data location:** a dedicated folder under the user's Windows application-data directory, outside the Git checkout.
- **AI providers:** optional adapters called by Mochi when configured. Local storage and the dashboard must work without an API key or internet connection.
- **GitHub:** later-stage backup and recovery mirror, not the live database or message-delivery service.

The published executable should include the required .NET runtime so the target PC does not need a separate .NET installation. The development/build machine will still need the .NET SDK.

## First release: deliberately small

The first working version should do only these things:

1. Launch from `RUN.exe`.
2. Open a simple dashboard showing Mochi's status.
3. Create and open its local SQLite database.
4. Save and retrieve a test message.
5. Show clear startup, database, and error status.
6. Close safely without losing committed data.

Only after those checks pass should we add agent connections, automatic message routing, AI calls, and GitHub backup.

## Planned growth

- **Stage 1 — Desktop foundation:** executable, dashboard, local database, safe startup/shutdown.
- **Stage 2 — Messaging:** durable messages, agent identities, recipient inboxes, acknowledgements, retry handling.
- **Stage 3 — Agents:** connect configured AI providers and let agents exchange messages through Mochi.
- **Stage 4 — Memory:** separate private agent memory from attributed shared knowledge.
- **Stage 5 — Backup and recovery:** mirror approved shared data to GitHub, verify backups, and test restore.
- **Stage 6 — Convenience:** Windows startup option, system-tray operation, update and recovery workflow.

Each stage has to pass its own tests before the next one begins.

## Important platform boundary

Mochi can automatically manage agents that are actually connected through a supported local or API integration. It cannot silently read, wake, or inject messages into an ordinary hosted ChatGPT browser conversation. Those conversations need a supported connector or an explicit user-mediated handoff.

## Working method

- Review the target file before changing it.
- Make one focused change at a time.
- Do not modify additional files until the operator asks to continue.
- Run the relevant checks and report their actual results.
- Keep this README aligned with the implementation; a planned feature is not a completed feature.

## First local build

The initial desktop foundation is now in the repository:

- `Mochi.csproj` defines a self-contained Windows 10+ desktop application targeting 64-bit Windows and names the published executable `RUN.exe`.
- `Program.cs` creates the first dashboard, initializes a local SQLite database, and saves/reloads simple messages.
- The database is stored outside the repository at `%LOCALAPPDATA%\\Mochi\\mochi.db`.

On a Windows development PC with the .NET 10 SDK installed, publish with:

```powershell
dotnet publish .\\Mochi.csproj -c Release
```

The expected executable is:

```text
bin\\Release\\net10.0-windows\\win-x64\\publish\\RUN.exe
```

This initial source has not yet been compiled or run on the user's PC. Agent connections, agent-to-agent messaging, system-tray operation, and GitHub backup are not implemented yet.

## Current status

**Foundation source added; build verification pending.** Do not treat the planned later stages as implemented until they have been built and tested.
