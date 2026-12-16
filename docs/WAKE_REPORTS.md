# MOCHI Wake Reports

Each successful bounded GitHub wake writes a JSON report and uploads it as the
`mochi-wake-report` artifact for 14 days. The report is intended to let an
operator see whether a wake ran, how many cycles completed, whether encrypted
state was saved or temporary state discarded, what untrusted record counts
were restored, and whether human review appears necessary.

## Included fields

- schema version and completed status;
- start and finish timestamps;
- GitHub run ID and event type;
- a fixed task-kind label, never the task text;
- requested and completed cycle counts;
- whether state was encrypted and saved or discarded;
- counts of restored memories, quarantined lessons, objectives, and proposals;
- count of pending learning proposals;
- a boolean human-attention indicator.

## Explicit exclusions

The report does not include the operator's task text, model responses, memory
contents, lesson text, objective text, evidence, provider details, credentials,
or environment variables. It records counts and labels only. Model output is
not printed in the wake summary or uploaded report.

The report is separate from the encrypted private-state artifact. It is not
encrypted because it is designed to contain operational metadata only; do not
add personal or sensitive content to it. Artifact access follows the
repository's Actions artifact access controls. Reports expire after 14 days.

## Limits

A successful report describes the workflow's observed counters; it is not an
independent audit, proof that a model's claims are true, or evidence that
suggested work was implemented. A pending proposal count is not an approval.
A human must inspect candidate records and make authenticated decisions
through the existing review process.

Failed wakes currently report a bounded error class in workflow logs and do
not upload a success report. A future failure-reporting slice may add a
separate minimal failure artifact without exposing exception messages or
provider output.
