export type WorkspaceRoute =
  | { screen: "library" }
  | { screen: "setup" }
  | { screen: "live-test" }
  | { screen: "calls"; callId?: string }
  | { screen: "results"; runId: string; view: string };

export function readWorkspaceRoute(search: string): WorkspaceRoute {
  const params = new URLSearchParams(search);
  const runId = params.get("run");
  if (runId) return { screen: "results", runId, view: params.get("view") || "overview" };
  if (params.get("screen") === "setup") return { screen: "setup" };
  if (params.get("screen") === "live-test") return { screen: "live-test" };
  if (params.get("screen") === "calls") {
    const callId = params.get("call");
    return callId ? { screen: "calls", callId } : { screen: "calls" };
  }
  return { screen: "library" };
}

export function workspaceHref(route: WorkspaceRoute, pathname = typeof location === "undefined" ? "/" : location.pathname): string {
  const params = new URLSearchParams();
  if (route.screen === "setup" || route.screen === "live-test") params.set("screen", route.screen);
  if (route.screen === "calls") {
    params.set("screen", "calls");
    if (route.callId) params.set("call", route.callId);
  }
  if (route.screen === "results") {
    params.set("run", route.runId);
    if (route.view !== "overview") params.set("view", route.view);
  }
  const query = params.toString();
  return pathname + (query ? `?${query}` : "");
}
