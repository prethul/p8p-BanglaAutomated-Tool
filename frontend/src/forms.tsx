import { useState, useRef, type FormEvent } from "react";
import { toast } from "sonner";
import { useQuery } from "@tanstack/react-query";
import { motion, Reorder } from "motion/react";
import { base } from "./api";
import type { Config } from "./graph";
const types = [
  "text",
  "email",
  "number",
  "password",
  "textarea",
  "dropdown",
  "radio",
  "checkbox",
  "date",
  "hidden",
];
type Field = {
  type: string;
  key: string;
  label: string;
  required?: boolean;
  options?: string[];
  default?: string;
  help?: string;
  placeholder?: string;
  min?: number;
  max?: number;
};
export type FormSettings = {
  title: string;
  description: string;
  fields: Field[];
  submitLabel: string;
  successMessage: string;
  errorMessage: string;
  responseMode: string;
  listenerMinutes: number;
};
async function request(id: string, body?: unknown) {
  const res = await fetch(base + "/api/v1/forms/" + encodeURIComponent(id), {
    method: body ? "POST" : "GET",
    cache: "no-store",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string" ? data.detail : "Check your submission.",
    );
  return data;
}
function Renderer({ config: c, id }: { config: FormSettings; id?: string }) {
  const [busy, setBusy] = useState(false),
    [done, setDone] = useState(""),
    [error, setError] = useState("");
  const key = useRef(""),
    sending = useRef(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (sending.current) return;
    const data = new FormData(e.currentTarget);
    const values = Object.fromEntries(
      c.fields.map((f) => [
        f.key,
        f.type === "checkbox" ? data.has(f.key) : (data.get(f.key) ?? ""),
      ]),
    );
    sending.current = true;
    setBusy(true);
    setError("");
    try {
      key.current ||= crypto.randomUUID();
      setDone(
        id
          ? (
              await request(id, {
                submissionId: key.current,
                website: data.get("__website"),
                values,
              })
            ).message
          : c.successMessage,
      );
    } catch (err) {
      setError(String(err));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }
  if (done)
    return (
      <section role="status" className="card">
        <h2>{done}</h2>
        {!id && <button onClick={() => setDone("")}>Reset preview</button>}
      </section>
    );
  return (
    <form className="card" onSubmit={submit}>
      <h2>{c.title}</h2>
      <p>{c.description}</p>
      {c.fields.map((f, i) => {
        const props = {
          name: f.key,
          required: f.required,
          placeholder: f.placeholder,
          defaultValue: f.default,
        };
        return (
          <div key={i}>
            {f.type === "hidden" ? (
              <input type="hidden" {...props} />
            ) : f.type === "radio" ? (
              <fieldset>
                <legend>
                  {f.label}
                  {f.required ? " *" : ""}
                </legend>
                {f.options?.map((s, j) => (
                  <label key={j}>
                    <input
                      type="radio"
                      name={f.key}
                      required={f.required}
                      value={s}
                      defaultChecked={s === f.default}
                    />
                    {s}
                  </label>
                ))}
              </fieldset>
            ) : (
              <label>
                {f.label}
                {f.required ? " *" : ""}
                {f.type === "textarea" ? (
                  <textarea {...props} />
                ) : f.type === "dropdown" ? (
                  <select {...props}>
                    <option value="">Select…</option>
                    {f.options?.map((s, j) => (
                      <option key={j}>{s}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    {...props}
                    type={f.type}
                    step={f.type === "number" ? "any" : undefined}
                    min={f.min}
                    max={f.max}
                    defaultChecked={
                      f.type === "checkbox" && f.default === "true"
                    }
                  />
                )}
              </label>
            )}
            {f.help && <small>{f.help}</small>}
          </div>
        );
      })}
      <input hidden tabIndex={-1} name="__website" autoComplete="off" />
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>
        {busy ? "Submitting…" : c.submitLabel}
      </button>
    </form>
  );
}
export function Captured({ value }: { value: unknown }) {
  const [view, set] = useState("JSON");
  if (!value || typeof value !== "object")
    return <p>Waiting for a form submission…</p>;
  const entries = Object.entries(value);
  return (
    <>
      <div className="tabs">
        {["JSON", "Table", "Schema"].map((x) => (
          <button key={x} onClick={() => set(x)}>
            {x}
          </button>
        ))}
      </div>
      {view === "JSON" ? (
        <pre style={{ overflow: "auto" }}>{JSON.stringify(value, null, 2)}</pre>
      ) : (
        <table>
          <tbody>
            {entries.map(([k, v]) => (
              <tr key={k}>
                <th>{k}</th>
                <td>
                  {view === "Schema"
                    ? typeof v
                    : typeof v === "object"
                      ? JSON.stringify(v)
                      : String(v)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <button
        onClick={() =>
          navigator.clipboard
            .writeText(JSON.stringify(value, null, 2))
            .then(() => toast.success("Output copied"))
            .catch((e) => toast.error(String(e)))
        }
      >
        Copy output
      </button>
    </>
  );
}
export function PublicForm({ id, mode }: { id: string; mode: string }) {
  const q = useQuery({
    queryKey: ["public-form", id],
    queryFn: () => request(id),
    retry: false,
  });
  return (
    <main style={{ maxWidth: 620, margin: "6vh auto", padding: 16 }}>
      <p>P8P — বাংলা অটোমেটেড টুল</p>
      {q.isPending ? (
        "Loading form…"
      ) : q.error || q.data?.mode !== mode ? (
        <h2>Form unavailable</h2>
      ) : (
        <>
          {mode === "form-test" && <p>Test form</p>}
          <Renderer config={q.data} id={id} />
        </>
      )}
    </main>
  );
}
export function Builder({
  config,
  update,
}: {
  config: Config;
  update: (v: Config) => void;
}) {
  const c = config as FormSettings,
    [preview, setPreview] = useState(""),
    [ids, setIds] = useState(() => c.fields.map(() => crypto.randomUUID()));
  const patch = (key: string, v: unknown) => update({ ...config, [key]: v });
  const fields = c.fields;
  function change(i: number, v: Partial<Field>) {
    patch(
      "fields",
      fields.map((f, j) => (i === j ? { ...f, ...v } : f)),
    );
  }
  function insert(f?: Field) {
    const key = "field_" + crypto.randomUUID().slice(0, 8);
    setIds([...ids, crypto.randomUUID()]);
    patch("fields", [
      ...fields,
      f
        ? { ...f, key, label: f.label + " copy" }
        : { type: "text", label: "New field", key },
    ]);
  }
  function reorder(next: string[]) {
    patch(
      "fields",
      next.map((id) => fields[ids.indexOf(id)]),
    );
    setIds(next);
  }
  return (
    <>
      <label>
        Form title
        <input
          value={c.title}
          onChange={(e) => patch("title", e.target.value)}
        />
      </label>
      <label>
        Description
        <textarea
          value={c.description}
          onChange={(e) => patch("description", e.target.value)}
        />
      </label>
      <Reorder.Group axis="y" values={ids} onReorder={reorder}>
        {fields.map((f, i) => (
          <Reorder.Item value={ids[i]} key={ids[i]}>
            <details>
              <summary>
                {f.label} · {f.type}
              </summary>
              <label>
                Label
                <input
                  value={f.label}
                  onChange={(e) => {
                    const label = e.target.value,
                      slug = (v: string) =>
                        v
                          .trim()
                          .toLowerCase()
                          .replace(/[^a-z0-9]+/g, "_")
                          .replace(/^([^a-z])/, "field_$1");
                    change(i, {
                      label,
                      ...((f.key.startsWith("field_") ||
                        f.key === slug(f.label)) &&
                      slug(label)
                        ? { key: slug(label) }
                        : {}),
                    });
                  }}
                />
              </label>
              <label>
                Key
                <input
                  value={f.key}
                  onChange={(e) => change(i, { key: e.target.value })}
                />
              </label>
              <label>
                Type
                <select
                  value={f.type}
                  onChange={(e) =>
                    change(i, {
                      type: e.target.value,
                      default: "",
                      options: ["Option 1"],
                    })
                  }
                >
                  {types.map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>
              {(["placeholder", "help", "default"] as const)
                .filter((k) => f.type !== "password" || k !== "default")
                .map((k) => (
                  <label key={k}>
                    {k}
                    <input
                      value={f[k] || ""}
                      onChange={(e) => change(i, { [k]: e.target.value })}
                    />
                  </label>
                ))}
              {["radio", "dropdown"].includes(f.type) && (
                <label>
                  Options (one per line)
                  <textarea
                    value={f.options?.join("\n") || ""}
                    onChange={(e) =>
                      change(i, { options: e.target.value.split("\n") })
                    }
                  />
                </label>
              )}
              {f.type === "number" &&
                (["min", "max"] as const).map((k) => (
                  <label key={k}>
                    {k}
                    <input
                      type="number"
                      value={f[k] ?? ""}
                      onChange={(e) =>
                        change(i, {
                          [k]: e.target.value
                            ? Number(e.target.value)
                            : undefined,
                        })
                      }
                    />
                  </label>
                ))}
              <label>
                <input
                  type="checkbox"
                  checked={!!f.required}
                  onChange={(e) => change(i, { required: e.target.checked })}
                />
                Required
              </label>
              <div className="row wrap">
                <button
                  disabled={!i}
                  onClick={() =>
                    reorder([
                      ...ids.slice(0, i - 1),
                      ids[i],
                      ids[i - 1],
                      ...ids.slice(i + 1),
                    ])
                  }
                >
                  Move up
                </button>
                <button onClick={() => insert(f)}>Duplicate</button>
                <button
                  onClick={() => {
                    setIds(ids.filter((_, j) => j !== i));
                    patch(
                      "fields",
                      fields.filter((_, j) => j !== i),
                    );
                  }}
                >
                  Remove
                </button>
              </div>
            </details>
          </Reorder.Item>
        ))}
      </Reorder.Group>
      <motion.button whileTap={{ scale: 0.98 }} onClick={() => insert()}>
        Add form element
      </motion.button>
      {(["submitLabel", "successMessage", "errorMessage"] as const).map((k) => (
        <label key={k}>
          {k}
          <input value={c[k]} onChange={(e) => patch(k, e.target.value)} />
        </label>
      ))}
      <label>
        Response mode
        <select
          value={c.responseMode}
          onChange={(e) => patch("responseMode", e.target.value)}
        >
          <option value="immediately">Immediately</option>
          <option value="finished">When workflow finishes</option>
        </select>
      </label>
      <label>
        Test listener minutes
        <input
          type="number"
          min="1"
          max="60"
          value={c.listenerMinutes}
          onChange={(e) => patch("listenerMinutes", Number(e.target.value))}
        />
      </label>
      <button onClick={() => setPreview("desktop")}>Preview form</button>
      {preview && (
        <dialog
          open
          className="card"
          style={{
            position: "fixed",
            zIndex: 100,
            inset: 0,
            margin: "auto",
            height: "fit-content",
            maxHeight: "90vh",
            overflow: "auto",
            width: preview === "mobile" ? 320 : 620,
            maxWidth: "95vw",
          }}
        >
          <button
            onClick={() =>
              setPreview(preview === "mobile" ? "desktop" : "mobile")
            }
          >
            Switch preview size
          </button>
          <button onClick={() => setPreview("")}>Close preview</button>
          <Renderer config={c} />
        </dialog>
      )}
    </>
  );
}
