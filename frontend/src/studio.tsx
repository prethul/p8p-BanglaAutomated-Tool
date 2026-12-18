"use client";
import { useState, useEffect } from "react";
import { usePathname } from "next/navigation";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { toast, Toaster } from "sonner";
import {
  LayoutDashboard,
  Workflow,
  History,
  Database,
  Blocks,
  KeyRound,
  Settings,
  PanelsTopLeft,
  PanelLeft,
  LogOut,
  CircleHelp,
  Sparkles,
  Plus,
} from "lucide-react";
import { BarChart, Bar, XAxis, Tooltip, ResponsiveContainer } from "recharts";
import { api, token, setup, auth, go, type Item } from "./api";
import { Button } from "./ui/button";
import { Landing, Logo, Theme } from "./landing";
import { PublicForm } from "./forms";
import Editor from "./editor";
import {
  AutomationForm,
  Connections,
  DatabaseView,
  Templates,
  HistoryView,
} from "./resources";
const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
export default function Studio() {
  const [ready, set] = useState(false);
  useEffect(() => {
    document.documentElement.dataset.theme = localStorage.theme || "light";
    requestAnimationFrame(() => set(true));
  }, []);
  return (
    <QueryClientProvider client={client}>
      <Toaster richColors position="top-center" />
      {ready && <App />}
    </QueryClientProvider>
  );
}
function App() {
  const path = usePathname(),
    [, page, id] = path.split("/");
  const config = useQuery({
    queryKey: ["config"],
    queryFn: async () => {
      const c = await api<Item>("config");
      setup(c.url, c.key);
      return c;
    },
    enabled: !!page,
  });
  const session = useQuery({
    queryKey: ["session"],
    enabled: !!config.data,
    queryFn: async () => {
      if (!(await token())) return null;
      const user = await api("auth/me"),
        spaces = await api<Item[]>("workspaces");
      const w =
        spaces.find((x) => x.id === localStorage.workspace) || spaces[0];
      localStorage.workspace = w.id;
      return { user, w, spaces };
    },
  });
  const [small, toggle] = useState(false);
  if (page === "form" || page === "form-test")
    return <PublicForm id={id} mode={page} />;
  if (!page) return <Landing />;
  if (page === "templates" && !session.data && !session.isPending)
    return (
      <main className="public">
        <Logo />
        <Templates signed={false} />
      </main>
    );
  if (config.error)
    return (
      <ErrorPage message="Could not reach the P8P API. Check that the backend is running." />
    );
  if (!config.data || session.isPending)
    return <div className="loading">Opening P8P…</div>;
  if (page === "reset-password" || !session.data)
    return <Login page={page} error={session.error?.message} />;
  const { user, w, spaces } = session.data;
  if (page === "workflows" && id) return <Editor id={id} />;
  if (!user.goal && page === "dashboard") return <Onboard />;
  return (
    <div className={"shell " + (small ? "small" : "")}>
      <aside>
        <div className="row">
          <Logo />
          <button title="Toggle navigation" onClick={() => toggle(!small)}>
            <PanelLeft />
          </button>
        </div>
        <select
          aria-label="Workspace"
          value={w.id}
          onChange={(e) => {
            localStorage.workspace = e.target.value;
            go("/dashboard");
          }}
        >
          {spaces.map((x) => (
            <option key={x.id} value={x.id}>
              {x.name}
            </option>
          ))}
        </select>
        {nav.map(([name, Icon]) => (
          <a
            key={name}
            title={name}
            className={page === name ? "chosen" : ""}
            href={"/" + name}
          >
            <Icon />
            <span>{name}</span>
          </a>
        ))}
        <div className="grow" />
        <Theme />
        <a href="/#faq" title="Help">
          <CircleHelp />
          <span>Help</span>
        </a>
        <a href="/settings/profile" title={user.email}>
          <b className="avatar">{user.email[0]}</b>
          <span>{user.full_name || user.email}</span>
        </a>
        <button title="Sign out" onClick={() => void logout()}>
          <LogOut />
          <span>Sign out</span>
        </button>
      </aside>
      <main className="inside">
        {page === "templates" ? (
          <Templates signed />
        ) : page === "database" ? (
          <DatabaseView />
        ) : page === "automations" ? (
          <AutomationForm />
        ) : page === "executions" ? (
          <HistoryView id={id} />
        ) : page === "credentials" || page === "integrations" ? (
          <Connections />
        ) : page === "settings" ? (
          <Preferences {...{ id, w, user }} />
        ) : (
          <Dashboard user={user} all={page === "workflows"} />
        )}
      </main>
    </div>
  );
}
const nav = [
  ["dashboard", LayoutDashboard],
  ["workflows", Workflow],
  ["executions", History],
  ["database", Database],
  ["templates", PanelsTopLeft],
  ["integrations", Blocks],
  ["credentials", KeyRound],
  ["settings", Settings],
] as const;
async function logout() {
  await auth?.auth.signOut();
  sessionStorage.removeItem("token");
  go("/login");
}
function ErrorPage({ message }: { message: string }) {
  return (
    <main className="center">
      <Logo />
      <p>{message}</p>
      <button onClick={() => location.reload()}>Try again</button>
    </main>
  );
}
function Login({ page, error }: { page: string; error?: string }) {
  const reg = page === "register",
    forgot = page === "forgot-password",
    reset = page === "reset-password",
    form = useForm<{ email: string; password: string }>();
  return (
    <main className="center dots">
      <div className="card auth">
        <Logo />
        <h2>
          {reg
            ? "Create an account"
            : forgot
              ? "Recover access"
              : reset
                ? "Choose a new password"
                : "Sign in"}
        </h2>
        {error && <p>{error}</p>}
        <form
          onSubmit={form.handleSubmit(async (v) => {
            try {
              if (!reset) z.email().parse(v.email);
              if (!forgot) z.string().min(8).parse(v.password);
              if (!auth) {
                if (reset || forgot)
                  throw Error("Enable Supabase to use password recovery.");
                sessionStorage.setItem(
                  "token",
                  (await api("local/" + (reg ? "register" : "login"), v))
                    .access_token,
                );
              } else {
                const r = forgot
                  ? await auth.auth.resetPasswordForEmail(v.email, {
                      redirectTo: location.origin + "/reset-password",
                    })
                  : reset
                    ? await auth.auth.updateUser({ password: v.password })
                    : reg
                      ? await auth.auth.signUp({
                          ...v,
                          options: {
                            emailRedirectTo: location.origin + "/dashboard",
                          },
                        })
                      : await auth.auth.signInWithPassword(v);
                if (r.error) throw r.error;
                if (forgot || (reg && !(await token()))) {
                  toast.success("Check your email to continue.");
                  return;
                }
              }
              go("/dashboard");
            } catch (e) {
              toast.error(
                e instanceof z.ZodError
                  ? "Use a valid email and at least 8 password characters."
                  : String(e),
              );
            }
          })}
        >
          {!reset && (
            <label>
              Email
              <input required type="email" {...form.register("email")} />
            </label>
          )}
          {!forgot && (
            <label>
              Password
              <input
                required
                type="password"
                minLength={8}
                {...form.register("password")}
              />
            </label>
          )}
          <Button disabled={form.formState.isSubmitting}>
            {forgot
              ? "Send reset link"
              : reset
                ? "Save password"
                : reg
                  ? "Create account"
                  : "Sign in"}
          </Button>
        </form>
        {auth ? (
          <>
            <button
              className="outlineBtn"
              onClick={() =>
                auth?.auth.signInWithOAuth({
                  provider: "google",
                  options: { redirectTo: location.origin + "/dashboard" },
                })
              }
            >
              Continue with Google
            </button>
            <a href="/forgot-password">Forgot password?</a>
          </>
        ) : (
          <small>Local development account</small>
        )}
        <a href={reg || forgot ? "/login" : "/register"}>
          {reg || forgot ? "Sign in" : "Create account"}
        </a>
      </div>
    </main>
  );
}
function Onboard() {
  const [name, set] = useState(""),
    [goal, pick] = useState("Personal productivity");
  function finish(url: string) {
    api("auth/me", { full_name: name, goal }, "PATCH")
      .then(async () => {
        if (url === "/templates" && localStorage.template) {
          const x = await api(
            "templates/" + localStorage.template + "/use",
            {},
          );
          localStorage.removeItem("template");
          go("/workflows/" + x.id);
          return;
        }
        go(url === "/dashboard" ? "/dashboard?welcome=1" : url);
      })
      .catch((e) => toast.error(e.message));
  }
  return (
    <main className="center">
      <div className="card auth">
        <Logo />
        <h2>Welcome to your studio</h2>
        <input
          placeholder="Your name"
          value={name}
          onChange={(e) => set(e.target.value)}
        />
        <label>
          What would you like to automate?
          <select value={goal} onChange={(e) => pick(e.target.value)}>
            {[
              "Business automation",
              "Personal productivity",
              "AI agents",
              "Data processing",
              "Notifications",
              "Other",
            ].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <Button onClick={() => finish("/workflows/new?ai=1")}>
          Generate with AI
        </Button>
        <button onClick={() => finish("/workflows/new")}>
          Create from scratch
        </button>
        <button onClick={() => finish("/templates")}>Use a template</button>
        <button onClick={() => finish("/dashboard")}>Skip</button>
      </div>
    </main>
  );
}
function Preferences({ id, user, w }: { id: string; user: Item; w: Item }) {
  const usage = useQuery({
    queryKey: ["usage"],
    queryFn: () => api("analytics/usage"),
  });
  function form(path: string, fields: Item, method = "PATCH") {
    return (
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            const r = await api(
              path,
              Object.fromEntries(new FormData(e.currentTarget)),
              method,
            );
            if (path === "workspaces") localStorage.workspace = r.id;
            location.reload();
          } catch (e) {
            toast.error(String(e));
          }
        }}
      >
        {Object.entries(fields).map(([k, v]) => (
          <label key={k}>
            {k.replace("_", " ")}
            <input required name={k} defaultValue={v} />
          </label>
        ))}
        <Button>
          {method === "PATCH"
            ? "Save changes"
            : path === "workspaces"
              ? "Create workspace"
              : "Add member"}
        </Button>
      </form>
    );
  }
  return (
    <>
      <h1>Settings</h1>
      <div className="row">
        {["profile", "workspace", "usage"].map((x) => (
          <a className="outlineBtn" key={x} href={"/settings/" + x}>
            {x}
          </a>
        ))}
      </div>
      <section className="card narrow">
        {id === "workspace" ? (
          <>
            <h2>Workspace</h2>
            {w.role !== "viewer" &&
              w.role !== "editor" &&
              form("workspaces/" + w.id, { name: w.name })}
            <h3>New workspace</h3>
            {form("workspaces", { name: "" }, "POST")}
            {w.role === "owner" && (
              <>
                <h3>Add registered account</h3>
                <p>Choose viewer, editor or admin.</p>
                {form(
                  "workspaces/" + w.id + "/members",
                  { email: "", role: "viewer" },
                  "POST",
                )}
              </>
            )}
          </>
        ) : id === "usage" ? (
          <>
            <h2>Usage</h2>
            {Object.entries(usage.data || {}).map(([k, v]) => (
              <p key={k}>
                {k} · {v}
              </p>
            ))}
          </>
        ) : (
          <>
            <h2>{user.email}</h2>
            {form("auth/me", {
              full_name: user.full_name,
              timezone: user.timezone,
              goal: user.goal,
            })}
          </>
        )}
      </section>
    </>
  );
}
function Dashboard({ all, user }: { all: boolean; user: Item }) {
  const [search, set] = useState("");
  const flows = useQuery({
    queryKey: ["flows", search],
    queryFn: () => api<Item[]>("workflows?q=" + encodeURIComponent(search)),
  });
  const stats = useQuery({
    queryKey: ["stats"],
    queryFn: () => api("analytics/overview"),
  });
  const chart = useQuery({
    queryKey: ["chart"],
    queryFn: () => api<Item[]>("analytics/executions"),
  });
  return (
    <>
      <div className="row wrap">
        <h1 className="grow">
          {all
            ? "Workflows"
            : "Welcome" + (user.full_name ? ", " + user.full_name : "")}
        </h1>
        <a className="outlineBtn" href="/workflows/new?ai=1">
          <Sparkles />
          Generate with AI
        </a>
        <a className="primary" href="/workflows/new">
          <Plus />
          Create workflow
        </a>
        <a className="outlineBtn" href="/automations/new">
          <Plus />
          Quick create
        </a>
      </div>
      {!all && (
        <>
          <div className="tiles">
            {Object.entries(stats.data || {}).map(([k, v]) => (
              <div className="card" key={k}>
                <p>{k}</p>
                <h2>{v}</h2>
              </div>
            ))}
          </div>
          <section className="card">
            <h3>Executions · last 14 days</h3>
            {chart.data?.length ? (
              <ResponsiveContainer width="100%" height={165}>
                <BarChart data={chart.data}>
                  <XAxis dataKey="day" fontSize={11} />
                  <Tooltip />
                  <Bar stackId="a" dataKey="succeeded" fill="#7866ed" />
                  <Bar stackId="a" dataKey="failed" fill="#ee616d" />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p>Run a workflow to see activity here.</p>
            )}
          </section>
        </>
      )}
      <section className="card">
        <div className="row wrap">
          <h3 className="grow">{all ? "All workflows" : "Recently edited"}</h3>
          <input
            placeholder="Search workflows"
            value={search}
            onChange={(e) => set(e.target.value)}
          />
        </div>
        {flows.error?.message}
        {flows.data?.slice(0, all ? 100 : 5).map((x) => (
          <div className="line" key={x.id}>
            <Workflow />
            <a className="grow" href={"/workflows/" + x.id}>
              {x.name}
            </a>
            <small>{x.status}</small>
            {all && (
              <>
                <button
                  onClick={() =>
                    api("workflows/" + x.id + "/duplicate", {})
                      .then(() => flows.refetch())
                      .catch((e) => toast.error(e.message))
                  }
                >
                  Duplicate
                </button>
                <button
                  onClick={() => {
                    if (confirm("Archive workflow?"))
                      api("workflows/" + x.id, undefined, "DELETE")
                        .then(() => flows.refetch())
                        .catch((e) => toast.error(e.message));
                  }}
                >
                  Archive
                </button>
              </>
            )}
          </div>
        ))}
        {flows.data?.length === 0 && (
          <p>
            {search
              ? "No matching workflows."
              : "Create your first workflow or choose a template below."}
          </p>
        )}
      </section>
      {!all && (
        <>
          <HistoryView compact />
          <a className="outlineBtn" href="/integrations">
            Connect integrations
          </a>
          <Templates signed compact />
        </>
      )}
    </>
  );
}
