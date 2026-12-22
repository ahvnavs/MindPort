# Move an engineering task between coding assistants

This walkthrough uses one synthetic Git project and two separate MCP client
sessions. Each assistant gets project memory from MindPort's local store, not
from the prior assistant's conversation.

## Prepare the project

```sh
python -m pip install 'mindport[mcp]'
git init agent-demo
cd agent-demo
printf 'def refresh_token():\n    return True\n' > auth.py
git add auth.py && git -c user.name=Demo -c user.email=demo@example.invalid commit -m 'Add token refresh'
mindport init
mindport scan
mindport task start 'Harden refresh handling' --goal 'Preserve supported token behavior' \
  --criterion 'Refresh succeeds for valid credentials' --criterion 'Expired credentials fail safely' --file auth.py
mindport task decision 'Keep token parsing separate from persistence' --file auth.py
mindport connect codex
```

Merge the generated configuration in the assistant's project or user settings.
Start a client session, verify its MCP status, then ask it to inspect status,
task details, `refresh_token`, and potential impact. The tool calls are
read-only.

## End Session A

Use MindPort's local CLI to record progress and evidence. This keeps mutation
authorization in an explicit developer command:

```sh
mindport checkpoint --summary 'Added input validation around refresh' \
  --completed 'Rejected empty token values' \
  --unfinished 'Add regression coverage for expired credentials' \
  --next-action 'Test the expiry boundary and rerun the auth suite'
mindport evidence --command 'python -m unittest tests.test_auth' \
  --outcome 'User-reported success; not executed by MindPort' --exit-code 0 \
  --provenance user-reported
```

Exit the first assistant. MindPort does not read or retain its conversation.

## Start Session B

Start a second assistant configured for this same project. Ask it for
`project_status`, `task_details` for the selected task, `resume`, and
`handoff_preview`. It can retrieve the same objective, criteria, decision,
checkpoint, next action, and attributed verification record. Search or impact
tools can then locate source references and static relationships.

The result does not certify that a command ran. The evidence provenance says
`user-reported`; static import relationships remain candidates. Ask the local
CLI to refresh a stale index before relying on code facts:

```sh
mindport status
mindport scan
mindport resume --format json --budget 8192
mindport handoff --format json --budget 8192
```

To connect a different documented client, use `mindport connect claude`,
`mindport connect gemini`, or `mindport connect antigravity`. To move context
to a client without MCP, explicitly export and review a Markdown or JSON
handoff. No model inference is needed to test MCP protocol compatibility.
