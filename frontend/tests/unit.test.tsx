// @vitest-environment jsdom
import React from "react";
import { test, expect } from "vitest";
import { render, fireEvent } from "@testing-library/react";
import { Theme } from "../src/landing";
import { blank, useGraph, arrange, serialize, type Graph } from "../src/graph";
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
