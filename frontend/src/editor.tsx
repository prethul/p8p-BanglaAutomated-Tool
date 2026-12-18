import { Captured } from "./forms";
import "@xyflow/react/dist/style.css";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  addEdge,
  type ReactFlowInstance,
  type NodeProps,
  type Connection,
} from "@xyflow/react";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Undo,
  Redo,
  Plus,
  Play,
  Check,
  TriangleAlert,
  Ellipsis,
  Terminal,
  Sparkles,
  X,
  Settings2,
  Library,
  Save,
  FlaskConical,
} from "lucide-react";
import { toast } from "sonner";
import { motion } from "motion/react";
import { api, go, type Item } from "./api";
import {
  icons,
  names,
  serialize,
  useGraph,
  arrange,
  type Kind,
  type Config,
  type Block,
  type Graph,
} from "./graph";
import { Params, Json } from "./params";
import { useRun, Report } from "./resources";
type Detail = Item & { graph: Graph; links: Item; schedule: Item };
const context = createContext<{
  steps: Item[];
  open: (id: string) => void;
  plus: (id: string, port?: string) => void;
}>({ steps: [], open: () => {}, plus: () => {} });
function Tile({ id, data, type, selected }: NodeProps<Block>) {
  const { steps, open, plus } = useContext(context),
    step = steps.find((x) => x.node_id === id),
    Icon = icons[type],
    branch = type === "if_else";
  const warn =
    (["telegram", "google_sheets"].includes(type) &&
      !data.config.credentialId) ||
    (type === "http_request" && !data.config.url);
  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className={"tile " + (selected ? "selected " : "") + (step?.status || "")}
    >
      {!type.endsWith("trigger") && (
        <Handle type="target" position={Position.Left} />
      )}
      <b className={"icon " + type}>
        <Icon />
      </b>
      <div className="grow">
        <strong>{data.label}</strong>
        <small>
          {step?.status ||
            String(
              type === "form_trigger"
                ? "On Form Submission"
                : data.config.operation || data.config.method || names[type],
            )}{" "}
          {step?.duration_ms != null && step.duration_ms + " ms"}
        </small>
      </div>
      {step?.status === "succeeded" ? (
        <Check />
      ) : warn ? (
        <TriangleAlert />
      ) : null}
      <button title="Configure node" onClick={() => open(id)}>
        <Ellipsis />
      </button>
      {(branch ? ["true", "false"] : [""]).map((port) => (
        <div key={port}>
          <Handle
            id={port || undefined}
            type="source"
            position={Position.Right}
            style={{ top: port === "true" ? "25%" : port ? "75%" : "50%" }}
          />
          <button
            className="endpoint nodrag"
            style={{ top: port === "true" ? "25%" : port ? "75%" : "50%" }}
            title="Connect next node"
            onClick={(e) => {
              e.stopPropagation();
              plus(id, port);
            }}
          >
            {port}
            <Plus />
          </button>
        </div>
      ))}
    </motion.div>
  );
}
const nodeTypes = Object.fromEntries(Object.keys(names).map((k) => [k, Tile]));
export default function Editor({ id }: { id: string }) {
  const { g, set, undo, redo } = useGraph(),
    instance = useRef<ReactFlowInstance<Block> | null>(null),
    file = useRef<HTMLInputElement>(null);
  const [wid, setId] = useState(id === "new" ? "" : id),
    [loaded, load] = useState(!wid),
    [revision, setRevision] = useState(""),
    [saved, mark] = useState(""),
    [panel, show] = useState(location.search.includes("ai=1") ? "ai" : ""),
    [library, lib] = useState(innerWidth > 820),
    [tab, switchTab] = useState("Parameters"),
    [search, filter] = useState(""),
    [prompt, ask] = useState(localStorage.prompt || ""),
    [preview, propose] = useState<Graph>(),
    [busy, wait] = useState(false),
    [manual, watch] = useState({ id: "", at: 0 }),
    [logs, expand] = useState(false);
  const ref = useRef({
      id: wid,
      version: "",
      saving: Promise.resolve(""),
      last: "",
    }),
    copy = useRef<Block[]>([]),
    link = useRef<{ source: string; sourceHandle?: string } | null>(null);
  const path = "workflows/" + wid;
  const detail = useQuery({
    queryKey: [path],
    queryFn: () => api<Detail>(path),
    enabled: !!wid,
  });
  const catalog = useQuery({
    queryKey: ["nodes"],
    queryFn: () => api<Record<Kind, Config>>("nodes"),
  });
  const creds = useQuery({
    queryKey: ["creds"],
    queryFn: () => api<Item[]>("credentials"),
  });
  const versions = useQuery({
    queryKey: ["versions", saved],
    queryFn: () => api<Item[]>(path + "/versions"),
    enabled: !!wid && panel === "settings",
  });
  const recent = useQuery({
    queryKey: ["lastRun", wid],
    enabled: !!wid,
    refetchInterval: 4000,
    queryFn: () => api<Item[]>("executions?limit=1&workflow_id=" + wid),
  });
  const newest = recent.data?.[0];
  const run =
    recent.dataUpdatedAt > manual.at &&
    newest?.workflow_version_id ===
      (revision || detail.data?.current_version_id)
      ? newest?.id || ""
      : manual.id;
  const result = useRun(run);
  const n = g.nodes.find((x) => x.id === panel),
    step = result.data?.steps.find((x) => x.node_id === panel);
  const raw = JSON.stringify(serialize(g)),
    dirty = raw !== saved;
  useEffect(() => {
    if (!loaded && detail.data) {
      const d = detail.data;
      set(d.graph, false);
      ref.current.version = d.current_version_id;
      ref.current.last = JSON.stringify(serialize(d.graph));
      mark(ref.current.last);
      load(true);
    }
  }, [loaded, detail.data, set]);
  function save() {
    const state = ref.current;
    state.saving = state.saving
      .catch(() => state.id)
      .then(async () => {
        const graph = serialize(useGraph.getState().g),
          value = JSON.stringify(graph);
        if (state.last === value) return state.id;
        const d = await api(
          state.id
            ? "workflows/" + state.id + "?base=" + state.version
            : "workflows",
          graph,
          state.id ? "PATCH" : "POST",
        );
        if (!state.id) {
          state.id = d.id;
          setId(d.id);
          history.replaceState(null, "", "/workflows/" + d.id);
        }
        state.version = d.current_version_id;
        setRevision(state.version);
        mark(value);
        state.last = value;
        return d.id;
      });
    return state.saving;
  }
  function fail(e: Error) {
    toast.error(e.message);
  }
  useEffect(() => {
    if (!loaded || !dirty || (!wid && !g.nodes.length)) return;
    const t = setTimeout(() => save().catch(fail), 1100);
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
    }
    window.addEventListener("beforeunload", warn);
    return () => {
      clearTimeout(t);
      window.removeEventListener("beforeunload", warn);
    };
  }, [loaded, dirty, raw, wid, g.nodes.length]);
  function open(id: string) {
    switchTab("Parameters");
    show(id);
  }
  function add(type: Kind, position?: { x: number; y: number }) {
    if (!catalog.data) return;
    const source = g.nodes.find((x) => x.id === link.current?.source);
    const node: Block = {
      id: "n_" + crypto.randomUUID().slice(0, 8),
      type,
      position: position ||
        (source
          ? { x: source.position.x + 330, y: source.position.y }
          : instance.current?.screenToFlowPosition({
              x: innerWidth * 0.44,
              y: innerHeight * 0.42 + (g.nodes.length % 3) * 105,
            })) || { x: 100, y: 100 },
      data: { label: names[type], config: catalog.data[type] },
    };
    const edges =
      source && link.current && !type.endsWith("trigger")
        ? [
            ...g.edges,
            { ...link.current, target: node.id, id: crypto.randomUUID() },
          ]
        : g.edges;
    link.current = null;
    set({ ...g, nodes: [...g.nodes, node], edges });
    open(node.id);
    if (source || !position) fit();
    if (innerWidth < 820) lib(false);
  }
  function change(data: Block["data"]) {
    set({
      ...g,
      nodes: g.nodes.map((x) => (x.id === panel ? { ...x, data } : x)),
    });
  }
  function paste(items: Block[]) {
    const ids = new Map(
      items.map((x) => [x.id, "n_" + crypto.randomUUID().slice(0, 8)]),
    );
    set({
      ...g,
      nodes: [
        ...g.nodes.map((x) => ({ ...x, selected: false })),
        ...items.map((x) => ({
          ...x,
          id: ids.get(x.id)!,
          selected: true,
          position: { x: x.position.x + 40, y: x.position.y + 115 },
        })),
      ],
      edges: [
        ...g.edges,
        ...g.edges
          .filter((e) => ids.has(e.source) && ids.has(e.target))
          .map((e) => ({
            ...e,
            id: crypto.randomUUID(),
            source: ids.get(e.source)!,
            target: ids.get(e.target)!,
          })),
      ],
    });
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") {
        show("");
        link.current = null;
      }
      if (!(e.ctrlKey || e.metaKey)) return;
      const k = e.key.toLowerCase();
      if (k === "s") {
        e.preventDefault();
        save().catch(fail);
        return;
      }
      if ((e.target as HTMLElement).closest("input,textarea,[contenteditable]"))
        return;
      if (k === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      }
      if (k === "c")
        copy.current = g.nodes.filter((x) => x.selected || x.id === panel);
      if (k === "v" && copy.current.length) paste(copy.current);
      if (k === "k") {
        e.preventDefault();
        lib(true);
        setTimeout(() => document.getElementById("filter")?.focus(), 50);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  async function action(kind: string) {
    if (
      ["activate", "execute", "test"].includes(kind) &&
      !confirm(
        kind === "activate"
          ? "Publish this revision and enable automatic runs?"
          : "Run with real connections? External actions may send messages or change data.",
      )
    )
      return;
    const p = "workflows/" + (await save());
    const r = await api(p + "/" + (kind === "test" ? "execute" : kind), {
      test: kind === "test",
    });
    if (["execute", "test"].includes(kind)) {
      watch({ id: r.id, at: Date.now() });
      expand(true);
    } else {
      await detail.refetch();
      toast.success("Workflow updated");
    }
  }
  async function generate() {
    wait(true);
    try {
      const r = await api<{ graph: Graph }>(
        "ai/" + (g.nodes.length ? "modify" : "generate") + "-workflow",
        { prompt, graph: serialize(g) },
      );
      propose(r.graph);
    } catch (e) {
      toast.error(String(e));
    } finally {
      wait(false);
    }
  }
  function fit() {
    setTimeout(
      () => instance.current?.fitView({ padding: 0.35, maxZoom: 1 }),
      120,
    );
  }
  function connect(c: Connection) {
    if (
      c.source === c.target ||
      g.edges.some((e) => e.target === c.target) ||
      g.nodes.find((x) => x.id === c.target)?.type.endsWith("trigger")
    )
      return toast.error("Each action accepts one upstream node");
    set({ ...g, edges: addEdge(c, g.edges) });
  }
  if (!loaded)
    return (
      <div className="center">
        {detail.error?.message || "Loading workflow…"}
      </div>
    );
  const active = detail.data?.status === "active";
  return (
    <div className="studio">
      <header className="row">
        <a href="/workflows" title="Back to workflows">
          <ArrowLeft />
        </a>
        <input
          aria-label="Workflow name"
          value={g.name}
          onChange={(e) => set({ ...g, name: e.target.value })}
        />
        <small>{!wid ? "Draft" : dirty ? "Unsaved" : "Saved"}</small>
        <button title="Save" onClick={() => save().catch(fail)}>
          <Save />
        </button>
        <button title="Undo" onClick={undo}>
          <Undo />
        </button>
        <button title="Redo" onClick={redo}>
          <Redo />
        </button>
        <div className="grow" />
        <button
          onClick={() => action(active ? "deactivate" : "activate").catch(fail)}
        >
          {active ? "● Active" : "○ Inactive"}
        </button>
        {active &&
          detail.data?.published_version_id !==
            (revision || detail.data?.current_version_id) && (
            <button onClick={() => action("activate").catch(fail)}>
              Publish edits
            </button>
          )}
        <button title="Workflow settings" onClick={() => show("settings")}>
          <Settings2 />
        </button>
        <button
          className="outlineBtn"
          onClick={() => action("test").catch(fail)}
        >
          <FlaskConical />
          Test
        </button>
        <button
          className="primary"
          onClick={() => action("execute").catch(fail)}
        >
          <Play />
          Execute
        </button>
      </header>
      <div className="work">
        {library && (
          <section className="library">
            <div className="row">
              <strong className="grow">Node library</strong>
              <button title="Collapse" onClick={() => lib(false)}>
                <X />
              </button>
            </div>
            <input
              id="filter"
              placeholder="Search nodes    ⌘ K"
              value={search}
              onChange={(e) => filter(e.target.value)}
            />
            {catalog.error?.message}
            {Object.entries({
              Triggers: [
                "form_trigger",
                "gmail_trigger",
                "manual_trigger",
                "webhook_trigger",
                "schedule_trigger",
              ],
              Actions: ["http_request", "create_task"],
              Logic: ["if_else"],
              AI: ["ai_agent"],
              Integrations: ["google_sheets", "telegram"],
            }).map(([category, kinds]) => (
              <div key={category}>
                <small>{category}</small>
                {(kinds as Kind[])
                  .filter((k) =>
                    names[k].toLowerCase().includes(search.toLowerCase()),
                  )
                  .map((k) => {
                    const Icon = icons[k];
                    return (
                      <button
                        key={k}
                        draggable
                        onDragStart={(e) => e.dataTransfer.setData("kind", k)}
                        onClick={() => add(k)}
                      >
                        <b className={"icon " + k}>
                          <Icon />
                        </b>
                        {names[k]}
                      </button>
                    );
                  })}
              </div>
            ))}
          </section>
        )}
        <div
          className="canvas"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            const k = e.dataTransfer.getData("kind") as Kind;
            if (names[k])
              add(
                k,
                instance.current?.screenToFlowPosition({
                  x: e.clientX,
                  y: e.clientY,
                }),
              );
          }}
        >
          <context.Provider
            value={{
              steps: result.data?.steps || [],
              open,
              plus: (source, port) => {
                link.current = { source, sourceHandle: port || undefined };
                lib(true);
                filter("");
                toast("Choose the next action");
              },
            }}
          >
            <ReactFlow<Block>
              nodes={g.nodes}
              edges={g.edges.map((e) => ({
                ...e,
                animated: result.data?.steps.some(
                  (x) => x.node_id === e.target && x.status === "running",
                ),
              }))}
              nodeTypes={nodeTypes}
              onInit={(r) => {
                instance.current = r;
              }}
              defaultViewport={g.viewport?.zoom ? g.viewport : undefined}
              fitView={g.nodes.length > 0 && !g.viewport?.zoom}
              fitViewOptions={{ maxZoom: 1 }}
              onMoveEnd={(_, v) => {
                if (_) set({ ...useGraph.getState().g, viewport: v }, false);
              }}
              onConnect={connect}
              onNodesChange={(changes) => {
                const live = useGraph.getState().g;
                set(
                  { ...live, nodes: changes.applyTo(live.nodes) },
                  changes.toArray().some((c) => c.type === "remove"),
                );
              }}
              onNodeDragStart={() => set(g)}
              onEdgesChange={(changes) => {
                const live = useGraph.getState().g;
                set(
                  { ...live, edges: changes.applyTo(live.edges) },
                  changes.toArray().some((c) => c.type === "remove"),
                );
              }}
              onNodeClick={(_, n) => open(n.id)}
              onNodeContextMenu={(e, n) => {
                e.preventDefault();
                open(n.id);
              }}
              onPaneClick={() => {
                show("");
                link.current = null;
              }}
              onPaneContextMenu={(e) => {
                e.preventDefault();
                lib(true);
              }}
              deleteKeyCode={["Delete", "Backspace"]}
            >
              <Background gap={20} />
              <Controls />
              <MiniMap pannable zoomable />
            </ReactFlow>
          </context.Provider>
          {!g.nodes.length && (
            <div className="empty">
              <h2>Start with a trigger</h2>
              <p>Drag a node here or describe your workflow.</p>
            </div>
          )}
          <div className="float row">
            <button title="Node library" onClick={() => lib(!library)}>
              <Library />
              <Plus />
            </button>
            <button className="accent" onClick={() => show("ai")}>
              <Sparkles />
              Build with AI
            </button>
            <button
              onClick={() => {
                set(arrange(g));
                fit();
              }}
            >
              Arrange
            </button>
          </div>
        </div>
        {panel && (
          <motion.section
            initial={{ opacity: 0, x: 14 }}
            animate={{ opacity: 1, x: 0 }}
            className="inspector"
          >
            <div className="row">
              <h3 className="grow">
                {n
                  ? names[n.type]
                  : panel === "ai"
                    ? "AI assistant"
                    : "Workflow settings"}
              </h3>
              <button title="Close panel" onClick={() => show("")}>
                <X />
              </button>
            </div>
            {n ? (
              <>
                <input
                  aria-label="Node name"
                  value={n.data.label}
                  onChange={(e) => change({ ...n.data, label: e.target.value })}
                />
                <div className="tabs">
                  {["Parameters", "Settings", "Input", "Output"].map((x) => (
                    <button
                      className={tab === x ? "chosen" : ""}
                      key={x}
                      onClick={() => switchTab(x)}
                    >
                      {x}
                    </button>
                  ))}
                </div>
                {tab === "Parameters" ? (
                  <>
                    <Params
                      key={n.id}
                      {...{ n, g }}
                      creds={creds.data || []}
                      update={(config) => change({ ...n.data, config })}
                    />
                    {n.type === "form_trigger" && (
                      <>
                        <button onClick={() => action("listen").catch(fail)}>
                          Listen for test event
                        </button>
                        <button
                          onClick={() => action("stop-listening").catch(fail)}
                        >
                          Stop listening
                        </button>
                        {Object.entries(detail.data?.links || {})
                          .filter(([k]) => k.startsWith("form"))
                          .map(([k, url]) => (
                            <div key={k}>
                              <small>
                                {k === "form" ? "Production URL" : "Test URL"}
                              </small>
                              <a href={url} target="_blank" rel="noreferrer">
                                Open form ↗
                              </a>
                              <button
                                onClick={() =>
                                  navigator.clipboard
                                    .writeText(url)
                                    .then(() => toast.success("Copied"))
                                    .catch(fail)
                                }
                              >
                                Copy URL
                              </button>
                            </div>
                          ))}
                      </>
                    )}
                    {n.type === "webhook_trigger" && (
                      <>
                        <button
                          className="outlineBtn"
                          onClick={() => action("listen").catch(fail)}
                        >
                          Listen for 5 minutes
                        </button>
                        {Object.entries(detail.data?.links || {}).map(
                          ([k, v]) => (
                            <button
                              key={k}
                              onClick={() =>
                                navigator.clipboard
                                  .writeText(String(v))
                                  .then(() => toast.success("URL copied"))
                              }
                            >
                              Copy {k} URL
                            </button>
                          ),
                        )}
                      </>
                    )}
                    {n.type === "schedule_trigger" && detail.data?.schedule && (
                      <Json value={detail.data.schedule} />
                    )}
                  </>
                ) : tab === "Settings" ? (
                  <label>
                    Safe retries
                    <input
                      type="number"
                      min="0"
                      max="3"
                      value={Number(n.data.config.retries || 0)}
                      onChange={(e) =>
                        change({
                          ...n.data,
                          config: {
                            ...n.data.config,
                            retries: Number(e.target.value),
                          },
                        })
                      }
                    />
                  </label>
                ) : n.type === "form_trigger" && tab === "Output" ? (
                  <Captured value={step?.output_data} />
                ) : (
                  <Json
                    value={
                      tab === "Input" ? step?.input_data : step?.output_data
                    }
                  />
                )}
                <button
                  className="outlineBtn"
                  onClick={async () => {
                    if (!confirm("Test this node with real connections?"))
                      return;
                    try {
                      const r = await api("nodes/" + n.type + "/test", {
                        node: serialize({ ...g, nodes: [n] }).nodes[0],
                        input: step?.input_data || {},
                      });
                      alert(JSON.stringify(r, null, 2).slice(0, 3000));
                    } catch (e) {
                      toast.error(String(e));
                    }
                  }}
                >
                  Test node
                </button>
                <div className="row">
                  <button onClick={() => paste([n])}>Duplicate</button>
                  <button
                    onClick={() => {
                      set({
                        ...g,
                        nodes: g.nodes.filter((x) => x.id !== n.id),
                        edges: g.edges.filter(
                          (e) => ![e.source, e.target].includes(n.id),
                        ),
                      });
                      show("");
                    }}
                  >
                    Delete
                  </button>
                </div>
              </>
            ) : panel === "ai" ? (
              <>
                <textarea
                  placeholder="Describe the workflow you want to build…"
                  value={prompt}
                  onChange={(e) => ask(e.target.value)}
                />
                <button
                  className="primary"
                  disabled={busy || !prompt}
                  onClick={generate}
                >
                  {busy ? "Planning and validating…" : "Generate preview"}
                </button>
                {preview && (
                  <>
                    <h3>{preview.name}</h3>
                    <p>{preview.description}</p>
                    {preview.nodes.map((n, i) => (
                      <motion.div
                        key={n.id}
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        transition={{ delay: i * 0.1 }}
                        className="line"
                      >
                        {n.data.label}
                      </motion.div>
                    ))}
                    <Json value={preview} />
                    <button
                      className="primary"
                      onClick={() => {
                        set(preview);
                        propose(undefined);
                        localStorage.removeItem("prompt");
                        show("");
                        fit();
                      }}
                    >
                      Apply to canvas
                    </button>
                  </>
                )}
              </>
            ) : (
              <>
                <textarea
                  placeholder="Description"
                  value={g.description || ""}
                  onChange={(e) => set({ ...g, description: e.target.value })}
                />
                <button
                  onClick={() => {
                    const a = document.createElement("a");
                    a.href = URL.createObjectURL(new Blob([raw]));
                    a.download = "flowpilot.json";
                    a.click();
                    URL.revokeObjectURL(a.href);
                  }}
                >
                  Export JSON
                </button>
                <button onClick={() => file.current?.click()}>
                  Import JSON
                </button>
                <input
                  hidden
                  type="file"
                  accept=".json"
                  ref={file}
                  onChange={async (e) => {
                    try {
                      const r = await api(
                        "workflows/import",
                        JSON.parse(await e.target.files![0].text()),
                      );
                      go("/workflows/" + r.id);
                    } catch (e) {
                      toast.error(String(e));
                    }
                  }}
                />
                <h3>Version history</h3>
                {versions.data?.map((v) => (
                  <button
                    key={v.id}
                    onClick={() => {
                      if (confirm("Restore this revision?"))
                        api(path + "/restore/" + v.id, {})
                          .then(() => location.reload())
                          .catch(fail);
                    }}
                  >
                    Restore v{v.version_number} ·{" "}
                    {new Date(v.created_at).toLocaleString()}
                  </button>
                ))}
              </>
            )}
          </motion.section>
        )}
      </div>
      <footer>
        <button onClick={() => expand(!logs)}>
          <Terminal />
          Execution console · {result.data?.status || "Idle"}
        </button>
        {logs &&
          (run ? (
            <Report run={result.data} />
          ) : (
            <p>Run the workflow to inspect step data.</p>
          ))}
      </footer>
    </div>
  );
}
