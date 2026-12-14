import { useId, useState, type DragEvent } from "react";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import { isRecording } from "../domain/benchmarkDraft";

export function RecordingInput({ files, onFiles, maxRecordings, busy, inputError }: {
  files: File[];
  onFiles: (files: File[]) => void;
  maxRecordings?: number | null;
  busy: boolean;
  inputError: string | null;
}) {
  const id = useId();
  const [dragging, setDragging] = useState(false);
  const hasUploadError = files.length > 0 && inputError;
  const recordingCount = files.filter(isRecording).length;
  const referenceCount = files.length - recordingCount;
  function hasDraggedFiles(event: DragEvent) {
    return event.dataTransfer.types.includes("Files");
  }

  return (
    <section className="composer-recordings" aria-labelledby={`${id}-recordings`} data-dragging={dragging && !busy}
      onDragOver={(event) => {
        if (!hasDraggedFiles(event)) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = busy ? "none" : "copy";
        if (!busy) setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) {
          setDragging(false);
        }
      }}
      onDrop={(event) => {
        if (!hasDraggedFiles(event)) return;
        event.preventDefault();
        setDragging(false);
        if (!busy && event.dataTransfer.files.length) {
          onFiles([...files, ...Array.from(event.dataTransfer.files)]);
        }
      }}>
      <div className="composer-prompt">
        <span className="composer-audio-icon"><WorkspaceIcon name="audio" size={22} /></span>
        <div>
          <h3 id={`${id}-recordings`}>{dragging ? "Drop files to attach" : "Call recordings"}</h3>
          <p id={`${id}-formats`}>
            Drop WAV, FLAC, OGG, or MP3 files. 40 MB total{maxRecordings != null && `, up to ${maxRecordings} recordings`}.
          </p>
        </div>
        <label className="bench-button composer-attach">
          <span aria-hidden="true">+</span>
          {files.length ? "Add files" : "Choose files"}
          <input type="file" multiple accept=".wav,.flac,.ogg,.mp3,.txt,.json" className="sr-only"
            aria-describedby={`${id}-formats${hasUploadError ? ` ${id}-error` : ""}`}
            onChange={(event) => {
              onFiles([...files, ...Array.from(event.target.files ?? [])]);
              event.target.value = "";
            }} />
        </label>
      </div>
      {files.length > 0 && (
        <div className="composer-attachments">
          <p className="composer-attachment-count" role="status">
            {recordingCount} {recordingCount === 1 ? "recording" : "recordings"}
            {referenceCount > 0 && ` · ${referenceCount} reference ${referenceCount === 1 ? "file" : "files"}`}
          </p>
          <ul aria-label="Attached files">
            {files.map((file, index) => (
              <li key={`${file.name}:${index}`}>
                <span title={file.name}>{file.name}</span>
                <button type="button" aria-label={`Remove ${file.name}`}
                  onClick={() => onFiles(files.filter((_, position) => position !== index))}>
                  <span aria-hidden="true">×</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {hasUploadError && <p id={`${id}-error`} className="composer-error" role="alert">{inputError}</p>}
    </section>
  );
}
