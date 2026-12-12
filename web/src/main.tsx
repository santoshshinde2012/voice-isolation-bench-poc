import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { createDataSource } from "./data/createDataSource";
import type { BenchmarkDataSource } from "./data/BenchmarkDataSource";
import "./index.css";

function Root() {
  const [source, setSource] = useState<BenchmarkDataSource | null>(null);
  useEffect(() => {
    let cancelled = false;
    void createDataSource().then((next) => { if (!cancelled) setSource(next); });
    return () => { cancelled = true; };
  }, []);
  if (!source) {
    return <main className="workspace workspace-main">
      <p className="workspace-message" role="status">Connecting to the benchmark workspace…</p>
    </main>;
  }
  return <App source={source} />;
}

const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <Root />
    </StrictMode>,
  );
}
