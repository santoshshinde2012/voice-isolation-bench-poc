import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { createDataSource } from "./data/createDataSource";
import type { BenchmarkDataSource } from "./data/BenchmarkDataSource";
import "./index.css";

function Root() {
  const [source, setSource] = useState<BenchmarkDataSource | null>(null);
  useEffect(() => {
    void createDataSource().then(setSource);
  }, []);
  if (!source) return null;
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
