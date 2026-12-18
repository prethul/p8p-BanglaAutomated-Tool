import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowRight,
  Database,
  History,
  KeyRound,
  RefreshCw,
} from "lucide-react";
import { api, base, go, token, type Item } from "./api";
import { icons, names, type Graph, type Kind } from "./graph";
import { Json } from "./params";
type Run = {
  id: string;
  status: string;
  steps: Item[];
  error_message?: string;
  duration_ms?: number;
  output_data?: unknown;
};
export function useRun(id: string) {
  const q = useQuery({
    queryKey: ["run", id],
    enabled: !!id,
    queryFn: () => api<Run>("executions/" + id),
    refetchInterval: (q) =>
      ["queued", "running"].includes(q.state.data?.status || "") ? 1500 : false,
  });
  const { refetch } = q;
  useEffect(() => {
    if (!id) return;
    let socket: WebSocket,
      done = false,
      last = 0,
      timer: ReturnType<typeof setTimeout>;
    async function connect() {
      const t = await token();
      if (done) return;
      socket = new WebSocket(
        base.replace(/^http/, "ws") + "/ws/executions/" + id,
      );
      socket.onopen = () =>
        socket.send(JSON.stringify({ token: t, after: last }));
      socket.onmessage = (e) => {
        const x = JSON.parse(e.data);
        if (x.seq <= last) return;
        last = x.seq;
        void refetch();
        if (
          [
            "execution.completed",
            "execution.failed",
            "execution.cancelled",
          ].includes(x.type)
        ) {
          done = true;
          socket.close();
        }
      };
      socket.onclose = () => {
        if (!done) timer = setTimeout(connect, 3000);
      };
    }
    void connect();
    return () => {
      done = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, [id, refetch]);
  return q;
}
export function Report({ run }: { run?: Run }) {
  const [table, toggle] = useState(false);
  if (!run) return <p>Retrieving execution…</p>;
  return (
    <section>
      <div className="row wrap">
        <a className="link" href={"/executions/" + run.id}>
          {run.status} · {run.duration_ms ?? "…"} ms
        </a>
        <button onClick={() => toggle(!table)}>
          {table ? "JSON" : "Table"}
        </button>
        {["queued", "running"].includes(run.status) && (
          <button
            onClick={() =>
              api("executions/" + run.id + "/cancel", {}).catch((e) =>
                toast.error(e.message),
              )
            }
          >
            Cancel
          </button>
        )}
        {run.status === "failed" && (
          <button
            onClick={() =>
              api("executions/" + run.id + "/retry", {})
                .then((r) => go("/executions/" + r.id))
                .catch((e) => toast.error(e.message))
            }
          >
            Retry
          </button>
        )}
      </div>
      <p className="failed">{run.error_message}</p>
      {table ? (
        <table>
          <thead>
            <tr>
              <th>Step</th>
              <th>Status</th>
              <th>Duration</th>
            </tr>
          </thead>
          <tbody>
            {run.steps.map((x) => (
              <tr key={x.id}>
                <td>{x.node_type}</td>
                <td>{x.status}</td>
                <td>{x.duration_ms} ms</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        run.steps.map((x) => (
          <details key={x.id}>
            <summary>
              {x.node_type} · {x.status} · {x.duration_ms ?? "…"} ms
            </summary>
            <Json
              value={{
                input: x.input_data,
                output: x.output_data,
                error: x.error_message,
              }}
            />
          </details>
        ))
      )}
    </section>
  );
}
export function HistoryView({
  id,
  compact,
}: {
  id?: string;
  compact?: boolean;
}) {
  const [filter, set] = useState("");
  const q = useQuery({
    queryKey: ["executions", filter],
    enabled: !id,
    queryFn: () => api<Item[]>("executions?status=" + filter),
    refetchInterval: 5000,
  });
  const r = useRun(id || "");
  return (
    <section className="card">
      <div className="row">
        <History />
        <h3 className="grow">
          {id
            ? "Execution details"
            : compact
              ? "Recent executions"
              : "Executions"}
        </h3>
        {!id && !compact && (
          <select value={filter} onChange={(e) => set(e.target.value)}>
            <option value="">All statuses</option>
            {["running", "queued", "succeeded", "failed", "cancelled"].map(
              (s) => (
                <option key={s}>{s}</option>
              ),
            )}
          </select>
        )}
      </div>
      {(q.error || r.error)?.message}
      {id && !r.error ? (
        <Report run={r.data} />
      ) : (
        q.data?.slice(0, compact ? 5 : 50).map((x) => (
          <a className="line" key={x.id} href={"/executions/" + x.id}>
            <b className="grow">{x.name}</b>
            <small>{x.trigger_type}</small>
            <span className={x.status}>{x.status}</span>
            <small>{new Date(x.created_at).toLocaleString()}</small>
          </a>
        ))
      )}
      {q.data?.length === 0 && <p>No executions yet.</p>}
    </section>
  );
}
export function Templates({
  signed,
  compact,
}: {
  signed: boolean;
  compact?: boolean;
}) {
  const q = useQuery({
    queryKey: ["templates"],
    queryFn: () =>
      api<Array<{ id: string; definition_json: Graph; category: string }>>(
        "templates",
      ),
  });
  return (
    <>
      <h1>{compact ? "Quick start" : "Workflow templates"}</h1>
      {q.error?.message}
      <div className="tiles">
        {q.data
          ?.slice(0, compact ? 3 : 100)
          .map(({ id, definition_json: g, category }) => (
            <section key={id} className="card template">
              <small>{category}</small>
              <h3>{g.name}</h3>
              <div className="row wrap">
                {g.nodes.map((n, i) => {
                  const Icon = icons[n.type];
                  return (
                    <div className="row" key={n.id}>
                      {i > 0 && <ArrowRight />}
                      <b className={"icon " + n.type} title={names[n.type]}>
                        <Icon />
                      </b>
                    </div>
                  );
                })}
              </div>
              <p>{g.description}</p>
              <small>
                Review{" "}
                {Array.from(
                  new Set(g.nodes.slice(1).map((n) => names[n.type])),
                ).join(", ")}{" "}
                settings and connect any required credentials.
              </small>
              <button
                className="outlineBtn"
                onClick={() => {
                  if (!signed) {
                    localStorage.template = id;
                    go("/register");
                    return;
                  }
                  api("templates/" + id + "/use", {})
                    .then((r) => go("/workflows/" + r.id))
                    .catch((e) => toast.error(e.message));
                }}
              >
                Use template <ArrowRight />
              </button>
            </section>
          ))}
      </div>
    </>
  );
}
export function AutomationForm() {
  const [trigger, setTrigger] = useState<Kind>("manual_trigger");
  const [cron, setCron] = useState("0 9 * * *");
  const [saving, setSaving] = useState(false);
  return (
    <>
      <h1>Create an automation</h1>
      <p>Set up the basics, then add actions in the workflow editor.</p>
      <section className="card narrow">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            const config =
              trigger === "schedule_trigger"
                ? { cron, timezone: "Asia/Dhaka", start: "", end: "" }
                : trigger === "webhook_trigger"
                  ? { method: "POST", credentialId: "" }
                  : { input: {}, test: {} };
            const graph: Graph = {
              schemaVersion: 1,
              name: String(form.get("name")),
              description: String(form.get("description") || ""),
              nodes: [
                {
                  id: "trigger",
                  type: trigger,
                  position: { x: 100, y: 100 },
                  data: { label: names[trigger], config },
                },
              ],
              edges: [],
            };
            setSaving(true);
            try {
              const workflow = await api<Item>("workflows", graph);
              go("/workflows/" + workflow.id);
            } catch (e) {
              toast.error(String(e));
              setSaving(false);
            }
          }}
        >
          <label>
            Automation name
            <input
              name="name"
              required
              maxLength={120}
              placeholder="e.g. Daily status reminder"
            />
          </label>
          <label>
            Description
            <textarea
              name="description"
              maxLength={500}
              placeholder="What should this automation do?"
            />
          </label>
          <label>
            Start when
            <select
              value={trigger}
              onChange={(e) => setTrigger(e.target.value as Kind)}
            >
              <option value="manual_trigger">Manually run</option>
              <option value="schedule_trigger">On a schedule</option>
              <option value="webhook_trigger">
                When a webhook is received
              </option>
            </select>
          </label>
          {trigger === "schedule_trigger" && (
            <label>
              Schedule
              <select value={cron} onChange={(e) => setCron(e.target.value)}>
                <option value="*/5 * * * *">Every 5 minutes</option>
                <option value="0 * * * *">Hourly</option>
                <option value="0 9 * * *">Daily at 9 AM</option>
                <option value="0 9 * * 1">Weekly on Monday at 9 AM</option>
              </select>
            </label>
          )}
          <small>
            This creates an inactive draft. Add at least one action, then
            publish it from the editor to enable automatic runs.
          </small>
          <button className="primary" disabled={saving}>
            {saving ? "Creating…" : "Create automation"}
          </button>
        </form>
      </section>
    </>
  );
}
type DataRow = Record<string, unknown>;
type TableName = "workflows" | "executions" | "tasks";
const tableColumns: Record<TableName, [string, string][]> = {
  workflows: [
    ["name", "Name"],
    ["description", "Description"],
    ["status", "Status"],
    ["created_at", "Created"],
  ],
  executions: [
    ["name", "Workflow"],
    ["trigger_type", "Trigger"],
    ["status", "Status"],
    ["duration_ms", "Duration (ms)"],
    ["created_at", "Created"],
  ],
  tasks: [
    ["title", "Title"],
    ["details", "Details"],
    ["priority", "Priority"],
    ["done", "Completed"],
    ["created_at", "Created"],
  ],
};
function display(value: unknown) {
  if (value == null || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}
export function DatabaseView() {
  const [table, setTable] = useState<TableName>("workflows");
  const workflows = useQuery({
    queryKey: ["database", "workflows"],
    queryFn: () => api<DataRow[]>("workflows"),
  });
  const executions = useQuery({
    queryKey: ["database", "executions"],
    queryFn: () => api<DataRow[]>("executions"),
  });
  const tasks = useQuery({
    queryKey: ["database", "tasks"],
    queryFn: async () => {
      const [open, completed] = await Promise.all([
        api<DataRow[]>("tasks?done=false"),
        api<DataRow[]>("tasks?done=true"),
      ]);
      return [...open, ...completed];
    },
  });
  const queries = { workflows, executions, tasks };
  const rows = queries[table].data || [];
  const columns = tableColumns[table];
  return (
    <>
      <div className="row wrap">
        <Database />
        <h1 className="grow">Database</h1>
        <button
          title="Refresh database records"
          onClick={() => void queries[table].refetch()}
        >
          <RefreshCw />
          Refresh
        </button>
      </div>
      <p>
        Read-only workspace records. Credentials and private account data are
        not shown.
      </p>
      <div className="row wrap">
        {(["workflows", "executions", "tasks"] as TableName[]).map((name) => (
          <button
            key={name}
            className={table === name ? "chosen" : "outlineBtn"}
            onClick={() => setTable(name)}
          >
            {name[0].toUpperCase() + name.slice(1)}
            {" ("}
            {queries[name].data?.length ?? "…"}
            {")"}
          </button>
        ))}
      </div>
      <section className="card">
        {queries[table].error?.message}
        {queries[table].isPending ? (
          <p>Loading records…</p>
        ) : rows.length ? (
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead>
                <tr>
                  {columns.map(([, label]) => (
                    <th key={label}>{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={String(row.id)}>
                    {columns.map(([key]) => (
                      <td key={key}>{display(row[key])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No {table} records in this workspace yet.</p>
        )}
      </section>
    </>
  );
}
export function Connections() {
  const q = useQuery({
    queryKey: ["credentials"],
    queryFn: () => api<Item[]>("credentials"),
  });
  const [provider, set] = useState("telegram");
  return (
    <>
      <h1>Connections & credentials</h1>
      <section className="card">
        <h3>Workspace vault</h3>
        <p>
          Secrets are encrypted on the server. Workspace editors can use
          connected accounts.
        </p>
        {q.error?.message}
        {q.data?.map((x) => (
          <div className="line" key={x.id}>
            <KeyRound />
            <b className="grow">{x.name}</b>
            <small>{x.provider}</small>
            <button
              onClick={() =>
                api("credentials/" + x.id + "/test", {})
                  .then((r) => toast.success(r.message))
                  .catch((e) => toast.error(e.message))
              }
            >
              Test
            </button>
            <button
              onClick={() => {
                if (confirm("Disconnect this account?"))
                  api("credentials/" + x.id, undefined, "DELETE")
                    .then(() => q.refetch())
                    .catch((e) => toast.error(e.message));
              }}
            >
              Disconnect
            </button>
          </div>
        ))}
      </section>
      <section className="card narrow">
        <h3>Add a connection</h3>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            try {
              await api("credentials", Object.fromEntries(new FormData(f)));
              f.reset();
              await q.refetch();
              toast.success("Saved securely");
            } catch (e) {
              toast.error(String(e));
            }
          }}
        >
          <label>
            Type
            <select
              name="provider"
              value={provider}
              onChange={(e) => set(e.target.value)}
            >
              {[
                "telegram",
                "openai",
                "webhook",
                "bearer",
                "basic",
                "api_key",
              ].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <p>
            {
              {
                telegram:
                  "Create a bot with @BotFather using /newbot. Start a chat with it, then get the chat ID from getUpdates. Enter the ID on the Telegram node.",
                openai:
                  "Use an OpenAI project key for AI nodes. The assistant uses the server key.",
                webhook: "Use a random secret and send it as X-Webhook-Secret.",
                basic: "Enter username:password.",
                bearer: "Paste the token without the Bearer prefix.",
                api_key:
                  "Sent as X-API-Key to the configured HTTPS destination.",
              }[provider]
            }
          </p>
          {["basic", "bearer", "api_key"].includes(provider) && (
            <label>
              Allowed HTTPS hostname
              <input name="hostname" required placeholder="api.example.org" />
            </label>
          )}
          <label>
            Connection name
            <input required name="name" />
          </label>
          <label>
            Secret
            <input
              type="password"
              autoComplete="new-password"
              name="secret"
              required
            />
          </label>
          <button className="primary">Save connection</button>
        </form>
        <h3>Gmail</h3>
        <button
          onClick={() =>
            api("integrations/google/authorize?service=gmail")
              .then((r) => go(r.url))
              .catch((e) => toast.error(e.message))
          }
        >
          Connect Gmail
        </button>
        <h3>Google Sheets</h3>
        <p>
          Authorize access, then enter the spreadsheet ID, tab name and range on
          the Sheets node.
        </p>
        <button
          className="outlineBtn"
          onClick={() =>
            api("integrations/google/authorize")
              .then((r) => go(r.url))
              .catch((e) => toast.error(e.message))
          }
        >
          Connect Google Sheets
        </button>
      </section>
    </>
  );
}
