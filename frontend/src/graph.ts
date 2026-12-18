import { create } from "zustand";
import type { Node, Edge, Viewport } from "@xyflow/react";
import {
  ClipboardList,
  Mail,
  ListPlus,
  Clock3,
  Webhook,
  MousePointerClick,
  Globe,
  Split,
  Sparkles,
  Send,
  Sheet,
} from "lucide-react";
export const icons = {
  form_trigger: ClipboardList,
  gmail_trigger: Mail,
  create_task: ListPlus,
  manual_trigger: MousePointerClick,
  schedule_trigger: Clock3,
  webhook_trigger: Webhook,
  http_request: Globe,
  if_else: Split,
  ai_agent: Sparkles,
  telegram: Send,
  google_sheets: Sheet,
};
export type Kind = keyof typeof icons;
export type Config = Record<string, unknown>;
export type Block = Node<{ label: string; config: Config }, Kind> & {
  type: Kind;
};
export type Graph = {
  name: string;
  description?: string;
  schemaVersion: number;
  nodes: Block[];
  edges: Edge[];
  viewport?: Viewport;
};
export const names = {
  form_trigger: "Form Trigger",
  gmail_trigger: "Gmail Trigger",
  create_task: "Create task",
  manual_trigger: "Manual trigger",
  schedule_trigger: "Schedule",
  webhook_trigger: "Webhook",
  http_request: "HTTP request",
  if_else: "If / Else",
  ai_agent: "AI agent",
  telegram: "Telegram",
  google_sheets: "Google Sheets",
};
export const blank: Graph = {
  schemaVersion: 1,
  name: "Untitled workflow",
  nodes: [],
  edges: [],
};
export function serialize(g: Graph) {
  return {
    ...g,
    nodes: g.nodes.map(({ id, type, position, data }) => ({
      id,
      type,
      position,
      data,
    })),
    edges: g.edges.map(({ id, source, target, sourceHandle }) => ({
      id,
      source,
      target,
      sourceHandle,
    })),
  };
}
export function arrange(g: Graph) {
  const levels: Record<string, number> = {},
    counts: Record<number, number> = {};
  for (let i = 0; i < g.nodes.length; i++)
    for (const e of g.edges) levels[e.target] = (levels[e.source] || 0) + 1;
  return {
    ...g,
    nodes: g.nodes.map((n) => {
      const x = levels[n.id] || 0;
      counts[x] = (counts[x] || 0) + 1;
      return {
        ...n,
        position: { x: 100 + x * 310, y: 170 * (counts[x] - 1) + 130 },
      };
    }),
  };
}
type State = {
  g: Graph;
  past: Graph[];
  future: Graph[];
  set: (g: Graph, record?: boolean) => void;
  undo: () => void;
  redo: () => void;
};
export const useGraph = create<State>((set, get) => ({
  g: blank,
  past: [],
  future: [],
  set: (g, record = true) =>
    set(
      record
        ? { g, past: [...get().past.slice(-49), get().g], future: [] }
        : { g },
    ),
  undo: () => {
    const { g, past, future } = get();
    if (past.length)
      set({ g: past.at(-1)!, past: past.slice(0, -1), future: [g, ...future] });
  },
  redo: () => {
    const { g, past, future } = get();
    if (future.length)
      set({ g: future[0], future: future.slice(1), past: [...past, g] });
  },
}));
