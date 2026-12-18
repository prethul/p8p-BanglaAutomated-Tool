import { useState, useEffect } from "react";
import {
  ArrowRight,
  ArrowUp,
  Clock3,
  Globe,
  Send,
  Sparkles,
  Sheet,
  Sun,
  Moon,
  Play,
  Check,
  PanelsTopLeft,
  Workflow,
  History,
  ShieldCheck,
  RotateCcw,
  Mail,
  MapPin,
} from "lucide-react";
import { go } from "./api";
export function Logo() {
  return (
    <a className="logo" href="/" aria-label="P8P — বাংলা অটোমেটেড টুল">
      <svg viewBox="0 0 36 36" fill="none" aria-hidden>
        <rect width="36" height="36" rx="11" fill="#7055ED" />
        <path d="M7 24L15 10H29L25.7 15.6H18.4L13.6 24Z" fill="white" />
        <path d="M16.2 26L20.5 18.6H25.9L21.6 26Z" fill="#D9CEFF" />
      </svg>
      <span>
        P8P <em style={{fontSize:'0.65em'}}>— বাংলা অটোমেটেড টুল</em>
      </span>
    </a>
  );
}
export function Theme() {
  const [dark, set] = useState(
    document.documentElement.dataset.theme === "dark",
  );
  return (
    <button
      title="Switch theme"
      aria-label="Switch theme"
      onClick={() => {
        localStorage.theme = dark ? "light" : "dark";
        document.documentElement.dataset.theme = localStorage.theme;
        set(!dark);
      }}
    >
      {dark ? <Sun /> : <Moon />}
      <span>{dark ? "Light mode" : "Dark mode"}</span>
    </button>
  );
}
const sample = [
  [Clock3, "Schedule", "Every day at 9 AM", "schedule_trigger"],
  [Globe, "HTTP Request", "Fetch latest news", "http_request"],
  [Sparkles, "AI Agent", "Summarize articles", "ai_agent"],
  [Send, "Telegram", "Send message", "telegram"],
  [Sheet, "Google Sheets", "Append row", "google_sheets"],
] as const;
function Demo() {
  const [step, set] = useState(0);
  useEffect(() => {
    if (step < 1 || step > 4) return;
    const t = setTimeout(() => set(step + 1), 850);
    return () => clearTimeout(t);
  }, [step]);
  return (
    <div className="demo">
      <div className="row demoHead">
        <i className="pulse" />
        <strong>Daily news digest</strong>
        <small>Interactive demo</small>
        <div className="grow" />
        <button
          className="runDemo"
          onClick={() => set(step > 0 && step < 5 ? 0 : 1)}
        >
          {step === 5 ? <RotateCcw /> : <Play fill="currentColor" />}
          {step === 5 ? "Replay" : step ? "Reset" : "Run demo"}
        </button>
      </div>
      <div className="demoScroll">
        <div className="board dots">
          <svg
            className="links"
            viewBox="0 0 1000 280"
            preserveAspectRatio="none"
          >
            {[
              "M214 140 H281",
              "M462 140 H529",
              "M710 140 C760 140 742 76 791 76",
              "M710 140 C760 140 742 204 791 204",
            ].map((d, i) => (
              <g key={i}>
                <path d={d} stroke="var(--wire)" strokeWidth="2" fill="none" />
                <path
                  d={d}
                  pathLength="100"
                  className={step >= Math.min(i + 1, 3) ? "moving" : "resting"}
                  fill="none"
                  strokeWidth="3"
                  strokeLinecap="round"
                  strokeDasharray="10 90"
                />
              </g>
            ))}
          </svg>
          {sample.map(([Icon, title, desc, kind], i) => {
            const state = step - Math.min(i + 1, 4);
            return (
              <div
                key={title}
                className={
                  "sample " +
                  (state === 0 ? "running" : state > 0 ? "succeeded" : "")
                }
                style={{
                  left: [3.5, 28.1, 52.9, 79.1, 79.1][i] + "%",
                  top: (i < 3 ? 50 : i === 3 ? 27.14 : 72.86) + "%",
                }}
              >
                <b className={"icon " + kind}>
                  <Icon />
                </b>
                <div>
                  <strong>{title}</strong>
                  <small>{desc}</small>
                </div>
                {state > 0 && <Check className="done" />}
                {i > 0 && <i />}
                {i < 3 && <i className="out" />}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
export function Landing() {
  const [prompt, set] = useState("");
  function begin() {
    if (prompt.trim()) localStorage.prompt = prompt;
    go("/register");
  }
  return (
    <div className="landing">
      <nav className="row">
        <Logo />
        <div className="navlinks row">
          <a href="#features">Features</a>
          <a href="#integrations">Integrations</a>
          <a href="/templates">Templates</a>
          <a href="#faq">FAQ</a>
        </div>
        <div className="row">
          <Theme />
          <a className="signin" href="/login">
            Sign in
          </a>
          <a className="primary" href="/register">
            Get Started Free
            <ArrowRight />
          </a>
        </div>
      </nav>
      <div className="hero">
        <svg
          className="waves"
          viewBox="0 0 1440 620"
          preserveAspectRatio="none"
          aria-hidden
        >
          {[0, 1].map((side) => (
            <g
              key={side}
              transform={side ? "translate(1440 0) scale(-1 1)" : ""}
            >
              {Array.from({ length: 23 }, (_, i) => (
                <path
                  key={i}
                  d={`M -20 ${205 + i * 10} C 158 ${158 + i * 11}, 225 ${560 - i * 4}, 570 ${500 + i * 6}`}
                  fill="none"
                  stroke="currentColor"
                  strokeWidth=".85"
                />
              ))}
              {[
                [110, 145],
                [205, 320],
                [320, 410],
                [60, 370],
                [365, 104],
                [260, 205],
              ].map(([x, y], i) => (
                <circle
                  key={i}
                  cx={x}
                  cy={y + side * 42}
                  r={i % 2 ? 3 : 2}
                  fill="#9073fc"
                  style={{ animationDelay: i * 0.45 + "s" }}
                />
              ))}
            </g>
          ))}
        </svg>
        <div className="eyebrow">
          <Sparkles /> AI-powered workflow automation
        </div>
        <h1>
          Describe it. Build it.
          <br />
          <em>Automate it.</em>
        </h1>
        <p>
          Turn everyday tasks into intelligent workflows with
          <br className="wide" /> AI-powered automation.
        </p>
        <form
          className="prompt"
          onSubmit={(e) => {
            e.preventDefault();
            begin();
          }}
        >
          <Sparkles />
          <input
            aria-label="Describe a workflow"
            placeholder="Describe the workflow you want to build..."
            value={prompt}
            onChange={(e) => set(e.target.value)}
          />
          <button aria-label="Build with AI" className="primary">
            <ArrowUp />
          </button>
        </form>
        <div className="row actions">
          <button className="primary" onClick={begin}>
            Start Building Free <ArrowRight />
          </button>
          <a className="outlineBtn" href="/templates">
            <PanelsTopLeft />
            Explore Templates
          </a>
        </div>
        <Demo />
      </div>
      <main className="public">
        <section id="features">
          <h2>From an idea to a running workflow</h2>
          <div className="tiles">
            {(
              [
                [
                  Workflow,
                  "Build visually",
                  "Connect actions on a canvas or use AI to draft a flow you can review.",
                ],
                [
                  History,
                  "Inspect every step",
                  "Follow live runs, compare inputs and outputs, and restore earlier versions.",
                ],
                [
                  ShieldCheck,
                  "Control access",
                  "Keep credentials in an encrypted vault and assign roles in your workspace.",
                ],
              ] as const
            ).map(([Icon, name, desc]) => (
              <article className="card" key={name}>
                <Icon />
                <h3>{name}</h3>
                <p>{desc}</p>
              </article>
            ))}
          </div>
        </section>
        <section id="integrations">
          <h2>Connect your tools</h2>
          <div className="row wrap">
            {sample.slice(1).map(([Icon, name, , type]) => (
              <a href="/templates" className="outlineBtn" key={name}>
                <b className={"icon " + type}>
                  <Icon />
                </b>
                {name}
              </a>
            ))}
          </div>
        </section>
        <section id="faq">
          <h2>Frequently asked questions</h2>
          {[
            [
              "How do I start?",
              "Create a workspace, choose a template or drag a manual trigger onto a new canvas. Connect actions from the output handles.",
            ],
            [
              "Does the demo send messages?",
              "The preview is simulated. Real runs start in your workspace and use your connected accounts.",
            ],
            [
              "When do automations run?",
              "Run manually, or publish a workflow with a schedule or webhook trigger. Edits remain drafts until published again.",
            ],
            [
              "Do I need an AI key?",
              "Manual workflows work without one. AI generation needs a configured OpenAI server key. AI nodes also accept a workspace credential.",
            ],
          ].map(([q, a]) => (
            <details key={q}>
              <summary>{q}</summary>
              <p>{a}</p>
            </details>
          ))}
        </section>
      </main>
      <footer className="site-footer">
        <div className="footer-inner">
          <div className="footer-grid">
            <div className="footer-brand">
              <Logo />
              <p>Collect requests, connect your tools and automate everyday work.</p>
            </div>
            <div className="footer-column">
              <h2>Explore</h2>
              <a href="/templates">Workflow templates</a>
              <a href="#integrations">Integrations</a>
              <a href="#faq">FAQ</a>
            </div>
            <div className="footer-column">
              <h2>Contact</h2>
              <address>
                <a href="mailto:p8pinfo@gmail.com"><Mail aria-hidden="true" />p8pinfo@gmail.com</a>
                <span><MapPin aria-hidden="true" />Gazipur, Dhaka</span>
              </address>
            </div>
          </div>
          <div className="footer-base">
            <small>© {new Date().getFullYear()} P8P</small>
            <a href="/login">Sign in <ArrowRight aria-hidden="true" /></a>
          </div>
        </div>
      </footer>
    </div>
  );
}
