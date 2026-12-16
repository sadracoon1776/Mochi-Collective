# MOCHI Scheduled Wake

## Default behavior

The GitHub Actions workflow supports both manual dispatch and one scheduled
wake per day. The schedule is set to 09:17 UTC. Scheduled execution is disabled
unless the repository Actions variable `MOCHI_SCHEDULED_WAKE_ENABLED` is set
to the exact string `true`.

Manual `workflow_dispatch` remains available regardless of that variable.
A scheduled event that is not explicitly enabled is skipped by the job-level
condition; it does not run MOCHI.

## Enable or disable

To enable scheduled wakes, open the repository's **Settings → Secrets and
variables → Actions → Variables**, create or update
`MOCHI_SCHEDULED_WAKE_ENABLED`, and set its value to `true`.

To disable scheduled wakes, delete that variable or set it to any value other
than the exact string `true`. No secret or key is required to enable the
schedule itself. The separate private-state encryption secrets are still
required for encrypted continuity.

## Limits and safeguards

- The schedule requests one wake per day, not a continuous background process.
- Scheduled wakes default to one reasoning cycle. Manual dispatch remains
  bounded to the workflow's existing one-to-three-cycle choices.
- Scheduled wakes use a fixed, conservative review task; they do not accept
  model-generated workflow instructions.
- The shared concurrency group serializes scheduled and manual wakes and does
  not cancel an active wake.
- The workflow retains read-only repository permissions and Actions artifact
  access. It cannot commit code, merge changes, change repository settings, or
  grant itself permissions.
- Encrypted state remains optional. Without both private-state key secrets,
  a wake uses temporary state and discards it at the end.
- A scheduled wake requires valid model-provider configuration to contact a
  live model. A missing or invalid provider configuration causes the wake to
  fail; it does not silently substitute a different model.
- GitHub Actions schedules can be delayed by GitHub and use UTC, not the
  repository owner's local timezone.

## Operational status

Adding the schedule does not enable it. The repository owner must explicitly
set the Actions variable. Before relying on persistent continuity, perform
and inspect two separate wakes with the private-state secrets configured;
the workflow wiring has not yet been validated end-to-end against live
repository secrets and a live model provider.

MOCHI remains a bounded workflow execution, not an always-running independent
process. Model output cannot edit repository files or invoke tools through
this workflow.
