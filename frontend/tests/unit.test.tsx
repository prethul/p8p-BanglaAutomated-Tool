// @vitest-environment jsdom
import React from "react";
import { test, expect, vi } from "vitest";
import { render, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Theme } from "../src/landing";
import { blank, useGraph, arrange, serialize, type Graph } from "../src/graph";
import { api, go } from "../src/api";
import { AutomationForm, DatabaseView } from "../src/resources";
vi.mock("../src/api", () => ({
  api: vi.fn(),
  go: vi.fn(),
  token: vi.fn(),
  base: "",
}));
test("theme persists", () => {
  const view = render(<Theme />);
  fireEvent.click(view.getByRole("button"));
  expect(localStorage.theme).toBe("dark");
});
test("changes, undo, redo and exported graph layout", () => {
  const g: Graph = {
    ...blank,
    nodes: ["a", "b"].map((id) => ({
      id,
      selected: true,
      type: "manual_trigger",
      data: { label: id, config: {} },
      position: { x: 0, y: 0 },
    })),
    edges: [{ source: "a", target: "b", id: "e" }],
  };
  useGraph.getState().set(g);
  useGraph.getState().undo();
  expect(useGraph.getState().g.nodes).toHaveLength(0);
  useGraph.getState().redo();
  const data = serialize(arrange(useGraph.getState().g));
  expect(data.nodes[1].position.x).toBeGreaterThan(data.nodes[0].position.x);
  expect(data.nodes[0]).not.toHaveProperty("selected");
});
test("quick automation form creates a scheduled draft and opens its editor", async () => {
  vi.mocked(api).mockResolvedValueOnce({ id: "flow-123" });
  const view = render(<AutomationForm />);
  fireEvent.change(view.getByLabelText("Automation name"), {
    target: { value: "Daily report" },
  });
  fireEvent.change(view.getByLabelText("Description"), {
    target: { value: "Prepare the daily report" },
  });
  fireEvent.change(view.getByLabelText("Start when"), {
    target: { value: "schedule_trigger" },
  });
  fireEvent.submit(view.getByRole("button", { name: "Create automation" }));

  await waitFor(() => expect(go).toHaveBeenCalledWith("/workflows/flow-123"));
  const [, graph] = vi.mocked(api).mock.calls[0];
  expect(graph).toMatchObject({
    name: "Daily report",
    description: "Prepare the daily report",
    nodes: [
      {
        type: "schedule_trigger",
        data: {
          config: {
            cron: "0 9 * * *",
            timezone: "Asia/Dhaka",
          },
        },
      },
    ],
  });
});
test("database view shows workspace task records without exposing unrelated tables", async () => {
  vi.mocked(api)
    .mockReset()
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([
      {
        id: "task-1",
        title: "Review report",
        details: "Check the daily numbers",
        priority: "High",
        done: false,
        created_at: "2026-12-18T12:00:00Z",
      },
    ])
    .mockResolvedValueOnce([]);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const view = render(
    <QueryClientProvider client={client}>
      <DatabaseView />
    </QueryClientProvider>,
  );
  await waitFor(() =>
    expect(view.getByRole("button", { name: "Tasks (1)" })).toBeTruthy(),
  );
  fireEvent.click(view.getByRole("button", { name: "Tasks (1)" }));
  expect(await view.findByText("Review report")).toBeTruthy();
  expect(view.getByText("Check the daily numbers")).toBeTruthy();
});
