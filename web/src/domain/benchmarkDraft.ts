import type { Catalog, FormState, KrispMode } from "./types";

const AUDIO = /\.(wav|flac|ogg|mp3)$/i;
const SIDECAR = /\.(txt|json)$/i;
const UPLOAD_LIMIT = 40 * 1024 * 1024;

export function newBenchmarkDraft(catalog: Catalog): FormState {
  return {
    scenario: catalog.scenarios[0]?.id ?? "any",
    budgetMs: 100,
    telephony: false,
    monthlyHours: catalog.defaultMonthlyHours,
    network: catalog.defaultNetwork,
    compliance: [],
    transcripts: "",
    krisp: "off",
  };
}

export function isRecording(file: Pick<File, "name">) {
  return AUDIO.test(file.name);
}

export function validateRecordings(files: readonly Pick<File, "name" | "size">[], maxRecordings?: number | null): string | null {
  if (files.some((file) => !isRecording(file) && !SIDECAR.test(file.name))) {
    return "Use WAV, FLAC, OGG, or MP3 for audio and TXT or JSON for supplemental files.";
  }
  if (files.some((file) => isRecording(file) && !file.size)) {
    return "An audio file is empty. Remove it or choose a recording with audio.";
  }
  const names = files.map((file) => file.name.normalize("NFC").toLowerCase());
  if (new Set(names).size !== names.length) {
    return "Two files have the same name. Remove or rename one before running.";
  }
  const stems = files.filter(isRecording).map((file) => file.name.replace(AUDIO, "").normalize("NFC").toLowerCase());
  if (new Set(stems).size !== stems.length) {
    return "Give each recording a unique name before the extension.";
  }
  if (maxRecordings != null && stems.length > maxRecordings) {
    return `This benchmark supports up to ${maxRecordings} recordings. Remove recordings before running.`;
  }
  if (files.reduce((total, file) => total + file.size, 0) > UPLOAD_LIMIT) {
    return "The upload limit is 40 MB. Remove files before running.";
  }
  return stems.length ? null : "Add at least one audio recording.";
}

export function availableKrispMode(status: Catalog["krisp"]): KrispMode {
  switch (status?.status) {
    case "ready": return "live";
    case "key_required": return "published";
    case "offline": return "cached";
    default: return "off";
  }
}
