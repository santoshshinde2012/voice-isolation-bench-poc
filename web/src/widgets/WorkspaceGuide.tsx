import { useRef } from "react";
import { WorkspaceIcon } from "../components/WorkspaceIcon";

export function WorkspaceGuide({ local }: { local: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  return <>
    <button type="button" className="rail-item rail-help" aria-haspopup="dialog" title="Workspace guide"
      aria-label="Workspace guide" onClick={() => dialog.current?.showModal()}>
      <WorkspaceIcon name="help" size={19} /><span className="rail-label">Workspace guide</span>
    </button>
    <dialog className="workspace-guide" ref={dialog} aria-labelledby="guide-title">
      <header>
        <h2 id="guide-title">Workspace guide</h2>
        <button type="button" aria-label="Close guide" onClick={() => dialog.current?.close()}>
          <WorkspaceIcon name="close" />
        </button>
      </header>
      {local ? <>
        <h3>Run a benchmark</h3>
        <p>Choose New benchmark to add recordings or try a sample set. Include matching transcripts to measure word error rate. Live Krisp may use API credits when enabled.</p>
      </> : <>
        <h3>Explore the saved demo</h3>
        <p>This preview uses saved results. To test your own recordings and make calls, run <code>make app</code> in the project folder and open <code>http://127.0.0.1:7861</code>.</p>
      </>}
      <h3>Read the results</h3>
      <p>Each score compares configurations within one run. Higher is better. Check the error rate, interruptions and latency before choosing a configuration.</p>
      <h3>Compare audio</h3>
      <p>Open Listen to hear a recording before and after processing. The transcript highlights missed words and background voices.</p>
      <h3>Inspect and export</h3>
      <p>Details shows rankings, routing, cost and deployment checks. Downloads includes the available reports, audio and pipeline files.</p>
      {local && <>
        <h3>Test a call</h3>
        <p>Open Live test for a scripted demo or connect a local voice agent. Review the transcript and notes in Calls.</p>
      </>}
    </dialog>
  </>;
}
