import type { Block, Graph, Config } from "./graph";
import type { Item } from "./api";
import CodeMirror from "@uiw/react-codemirror";
import { json } from "@codemirror/lang-json";
import { useState } from "react";
import { Builder } from "./forms";
import { toast } from "sonner";
const providers: Record<string, string[]> = {
  gmail_trigger: ["gmail"],
  ai_agent: ["openai"],
  telegram: ["telegram"],
  google_sheets: ["google"],
  http_request: ["api_key", "basic", "bearer"],
  webhook_trigger: ["webhook"],
};
const operators = {
  eq: "Equals",
  ne: "Does not equal",
  gt: "Greater than",
  gte: "At least",
  lt: "Less than",
  lte: "At most",
  contains: "Contains",
  excludes: "Does not contain",
  starts: "Starts with",
  ends: "Ends with",
  empty: "Is empty",
  present: "Is not empty",
  true: "Is true",
  false: "Is false",
};
type Condition = { left: string; op: string; right?: unknown };
function Conditions({
  rows,
  change,
}: {
  rows: Condition[];
  change: (v: Condition[]) => void;
}) {
  return (
    <div className="rules">
      {rows.map((row, i) => {
        function patch(p: Partial<Condition>) {
          change(rows.map((x, j) => (i === j ? { ...x, ...p } : x)));
        }
        return (
          <section key={i}>
            <input
              aria-label="Left value"
              value={row.left}
              onChange={(e) => patch({ left: e.target.value })}
            />
            <select
              value={row.op}
              onChange={(e) => patch({ op: e.target.value })}
            >
              {Object.entries(operators).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            {!["empty", "present", "true", "false"].includes(row.op) && (
              <div className="row">
                {typeof row.right === "boolean" ? (
                  <select
                    aria-label="Boolean value"
                    value={String(row.right)}
                    onChange={(e) =>
                      patch({ right: e.target.value === "true" })
                    }
                  >
                    <option>true</option>
                    <option>false</option>
                  </select>
                ) : (
                  <input
                    aria-label="Right value"
                    value={String(row.right ?? "")}
                    onChange={(e) =>
                      patch({
                        right:
                          typeof row.right === "number"
                            ? Number(e.target.value)
                            : typeof row.right === "boolean"
                              ? e.target.value === "true"
                              : e.target.value,
                      })
                    }
                  />
                )}
                <select
                  aria-label="Value type"
                  value={typeof row.right}
                  onChange={(e) =>
                    patch({
                      right:
                        e.target.value === "number"
                          ? Number(row.right) || 0
                          : e.target.value === "boolean"
                            ? true
                            : String(row.right ?? ""),
                    })
                  }
                >
                  <option value="string">Text</option>
                  <option value="number">Number</option>
                  <option value="boolean">Boolean</option>
                </select>
              </div>
            )}
            {rows.length > 1 && (
              <button onClick={() => change(rows.filter((_, j) => i !== j))}>
                Remove
              </button>
            )}
          </section>
        );
      })}
      <button
        className="outlineBtn"
        onClick={() =>
          change([...rows, { left: "{{input.value}}", op: "eq", right: "" }])
        }
      >
        Add condition
      </button>
    </div>
  );
}
const choices: Record<string, string[]> = {
  provider: ["openai", "gemini", "groq"],
  logic: ["AND", "OR"],
  operation: ["read_rows", "append_row", "update_row", "search_rows"],
  parseMode: ["", "HTML", "MarkdownV2"],
  method: ["GET", "POST", "PUT", "PATCH", "DELETE"],
};
export function Json({
  value,
  change,
}: {
  value: unknown;
  change?: (v: unknown) => void;
}) {
  const [invalid, set] = useState<string>();
  return (
    <>
      <CodeMirror
        theme={
          document.documentElement.dataset.theme === "dark" ? "dark" : "light"
        }
        value={invalid ?? JSON.stringify(value, null, 2) ?? "null"}
        extensions={[json()]}
        basicSetup={{ lineNumbers: false, foldGutter: false }}
        maxHeight="300px"
        editable={!!change}
        onChange={(s) => {
          try {
            const parsed = JSON.parse(s);
            change?.(parsed);
            set(undefined);
          } catch {
            set(s);
          }
        }}
      />
      {invalid !== undefined && (
        <small className="failed">Invalid JSON · changes pending</small>
      )}
    </>
  );
}
export function Params({
  n,
  update,
  creds,
  g,
}: {
  n: Block;
  update: (c: Config) => void;
  creds: Item[];
  g: Graph;
}) {
  const c = n.data.config,
    write = (k: string, v: unknown) => update({ ...c, [k]: v });
  const [field, focus] = useState("");
  const upstream: string[] = [];
  let cur = n.id;
  if (n.type === "form_trigger")
    return <Builder key={n.id} config={c} update={update} />;
  while (cur) {
    cur = g.edges.find((e) => e.target === cur)?.source || "";
    if (upstream.includes(cur)) break;
    if (cur) upstream.push(cur);
  }
  return (
    <>
      {n.type === "schedule_trigger" && (
        <select
          aria-label="Frequency"
          value=""
          onChange={(e) => write("cron", e.target.value)}
        >
          <option disabled value="">
            Schedule presets
          </option>
          {Object.entries({
            "Every 5 minutes": "*/5 * * * *",
            Hourly: "0 * * * *",
            Daily: "0 9 * * *",
            Weekly: "0 9 * * 1",
            Monthly: "0 9 1 * *",
          }).map(([k, v]) => (
            <option key={k} value={v}>
              {k}
            </option>
          ))}
        </select>
      )}
      {Object.entries(c)
        .filter(([k]) => k !== "retries")
        .map(([k, v]) => (
          <label key={k}>
            {k === "url"
              ? "URL"
              : k[0].toUpperCase() +
                k.slice(1).replace(/[A-Z]/g, (m) => " " + m.toLowerCase())}
            {k === "conditions" ? (
              <Conditions rows={v as Condition[]} change={(x) => write(k, x)} />
            ) : k === "credentialId" ? (
              <select
                value={String(v)}
                onChange={(e) => write(k, e.target.value)}
              >
                <option value="">Select credential</option>
                {creds
                  .filter((x) => providers[n.type]?.includes(x.provider))
                  .map((x) => (
                    <option value={x.id} key={x.id}>
                      {x.name} · {x.provider}
                    </option>
                  ))}
              </select>
            ) : choices[k] || k === "timezone" ? (
              <select
                value={String(v)}
                onChange={(e) => write(k, e.target.value)}
              >
                {(k === "timezone"
                  ? ["UTC", ...Intl.supportedValuesOf("timeZone")]
                  : n.type === "webhook_trigger"
                    ? ["GET", "POST"]
                    : choices[k]
                ).map((x) => (
                  <option key={x} value={x}>
                    {x || "Plain text"}
                  </option>
                ))}
              </select>
            ) : typeof v === "object" ? (
              <Json value={v} change={(x) => write(k, x)} />
            ) : typeof v === "boolean" ? (
              <input
                type="checkbox"
                checked={v}
                onChange={(e) => write(k, e.target.checked)}
              />
            ) : ["prompt", "system", "message"].includes(k) ? (
              <textarea
                value={String(v)}
                onFocus={() => focus(k)}
                onChange={(e) => write(k, e.target.value)}
              />
            ) : (
              <input
                type={
                  typeof v === "number"
                    ? "number"
                    : ["start", "end"].includes(k)
                      ? "datetime-local"
                      : "text"
                }
                value={String(v)}
                onFocus={() => focus(k)}
                onChange={(e) =>
                  write(
                    k,
                    typeof v === "number"
                      ? Number(e.target.value)
                      : e.target.value,
                  )
                }
              />
            )}
          </label>
        ))}
      {n.type === "google_sheets" && (
        <p>
          Map columns in order using the values array. Use a single row range
          for updates.
        </p>
      )}
      {n.type === "ai_agent" && (
        <p>
          Memory uses up to three previous manual turns on this revision. Leave
          temperature blank for the model default.
        </p>
      )}
      {n.type === "telegram" && <p>Message preview · {String(c.message)}</p>}
      {!n.type.endsWith("trigger") && (
        <select
          aria-label="Insert variable"
          value=""
          onChange={(e) => {
            const value = "{{" + e.target.value + "}}";
            if (field && typeof c[field] === "string")
              write(field, c[field] + value);
            else
              navigator.clipboard
                .writeText(value)
                .then(() => toast.success("Variable copied"));
          }}
        >
          <option disabled value="">
            Insert variable or copy
          </option>
          {[
            "input",
            "trigger.body",
            "execution.id",
            "execution.timestamp",
            ...g.nodes
              .filter(
                (node) =>
                  node.type === "form_trigger" && upstream.includes(node.id),
              )
              .flatMap((node) =>
                ((node.data.config.fields || []) as { key: string }[]).map(
                  (field) => "trigger." + field.key,
                ),
              ),
            ...upstream.map((id) => "nodes." + id + ".output"),
          ].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      )}
      <a className="link" href="/credentials" target="_blank">
        Manage credentials ↗
      </a>
    </>
  );
}
