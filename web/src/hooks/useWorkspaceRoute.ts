import { useEffect, useRef, useState } from "react";
import { readWorkspaceRoute, workspaceHref, type WorkspaceRoute } from "../domain/workspaceRoute";

type Focus = "page" | "section" | "tab";

export function useWorkspaceRoute() {
  const mainHeading = useRef<HTMLHeadingElement>(null);
  const sectionHeading = useRef<HTMLDivElement>(null);
  const target = useRef<Focus | null>(null);
  const [route, setRoute] = useState(() => readWorkspaceRoute(location.search));

  useEffect(() => {
    function restoreRoute() {
      target.current = "page";
      setRoute(readWorkspaceRoute(location.search));
    }
    window.addEventListener("popstate", restoreRoute);
    return () => window.removeEventListener("popstate", restoreRoute);
  }, []);

  useEffect(() => {
    if (target.current === "page") mainHeading.current?.focus({ preventScroll: true });
    if (target.current === "section") {
      const section = sectionHeading.current;
      section?.focus({ preventScroll: true });
      section?.scrollIntoView({ block: "start" });
    }
    target.current = null;
  }, [route]);

  function navigate(next: WorkspaceRoute, focus: Focus = "page") {
    const href = workspaceHref(next);
    if (href === location.pathname + location.search) return;
    target.current = focus;
    window.history.pushState(null, "", href);
    setRoute(next);
    if (focus !== "section") window.scrollTo(0, 0);
  }

  function openRun(runId: string, view = "overview", focus?: Focus) {
    navigate({ screen: "results", runId, view }, focus);
  }

  return { route, navigate, openRun, mainHeading, sectionHeading };
}
