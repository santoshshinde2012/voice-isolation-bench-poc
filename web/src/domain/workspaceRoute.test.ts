import { describe, expect, it } from "vitest";
import { readWorkspaceRoute, workspaceHref, type WorkspaceRoute } from "./workspaceRoute";

describe("benchmark browser routes", () => {
  it("keeps the library, setup, live test, and result pages distinct", () => {
    expect(readWorkspaceRoute("")).toEqual({ screen: "library" });
    expect(readWorkspaceRoute("?screen=setup")).toEqual({ screen: "setup" });
    expect(readWorkspaceRoute(workspaceHref({ screen: "live-test" }, "/").slice(1))).toEqual({ screen: "live-test" });
    expect(readWorkspaceRoute("?run=enterprise-demo")).toEqual({
      screen: "results", runId: "enterprise-demo", view: "overview",
    });
  });

  it("links to a call without exposing its identifier as a route parameter", () => {
    const route: WorkspaceRoute = { screen: "calls", callId: "call+example" };
    expect(readWorkspaceRoute("?screen=calls")).toEqual({ screen: "calls" });
    expect(workspaceHref(route, "/")).toBe("/?screen=calls&call=call%2Bexample");
    expect(readWorkspaceRoute(workspaceHref(route, "/").slice(1))).toEqual(route);
  });

  it("links directly to downloadable results without an SPA path rewrite", () => {
    const route: WorkspaceRoute = { screen: "results", runId: "enterprise-demo", view: "downloads" };
    const href = workspaceHref(route, "/");
    expect(href).toBe("/?run=enterprise-demo&view=downloads");
    expect(readWorkspaceRoute(href.slice(1))).toEqual(route);
  });
});
