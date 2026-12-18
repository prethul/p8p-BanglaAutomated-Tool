# Execution model

Every node has a stable ID, type, position and data containing label and config. Version 1 uses source and target edge IDs and an optional sourceHandle of true or false as a string. A draft may be incomplete. Executions require a connected directed acyclic graph with one trigger and at most one incoming edge per action. Independent ready nodes run concurrently, up to four per workflow.

A run pins its revision. A conditional update claims queued work once. Events are persisted before Redis notification. The scheduler scans due rows, coalesces missed ticks, redispatches old queued jobs and fails stale running jobs. It does not automatically replay a possibly delivered write. Cancelling prevents subsequent steps. In-flight external operations can still finish.

## Mapping

Use double braces. A full expression preserves the value type. Embedded expressions interpolate text. Supported examples include `{{trigger.body.email}}`, `{{input.amount}}`, `{{nodes.n2.output.rows[0][1]}}`, `{{execution.id}}` and `{{input.optional ?? "fallback"}}`. Only ancestor outputs, direct input, trigger output and execution metadata are available to graph mappings. No code evaluation is performed. Missing required variables fail the step.

Manual input fields appear at top level. IF/Else passes through the input with a matched boolean. HTTP outputs contain status, body, headers and durationMs. Sheets reads return rows. AI responses include text, usageCount and optionally json. When invoking an individual node, references to other steps require a full run.

For a scheduled workflow choose a five-field cron and IANA time zone. Start and end values are interpreted in that zone. Scheduled and production webhook traffic stays on the published revision until Publish edits. Manual execution and Test use the current draft.

OpenAI planning uses a bounded LangGraph validation and correction loop. The model emits typed node plans. The server assigns positions, checks the topology, validates parameters and removes invented resource IDs. Optional AI memory reuses up to three prior manual turns for the same node and immutable workspace revision. Test, webhook and scheduled runs have no memory. Leave temperature blank for provider defaults. The agent graph can request a single approved UTC clock tool when structured schema mode is off. It has no write tools. Model output is untrusted. Review all destinations before granting activation.
