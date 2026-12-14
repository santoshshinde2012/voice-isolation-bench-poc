import { describe, expect, it } from "vitest";
import { validateRecordings } from "./benchmarkDraft";

const file = (name: string, size = 100) => ({ name, size });

describe("benchmark uploads", () => {
  it("accepts an audio file and its transcript and labels", () => {
    expect(validateRecordings([file("call.WAV"), file("call.txt"), file("call.segments.json")])).toBeNull();
  });

  it("rejects duplicate filenames and audio stems", () => {
    expect(validateRecordings([file("call.wav"), file("CALL.WAV")])).toMatch(/same name/);
    expect(validateRecordings([file("call.wav"), file("call.mp3")])).toMatch(/unique name/);
  });

  it("checks audio presence, supported formats and the total upload size", () => {
    expect(validateRecordings([file("empty.wav", 0)])).toMatch(/empty/);
    expect(validateRecordings([file("call.txt")])).toMatch(/at least one/);
    expect(validateRecordings([file("call.exe")])).toMatch(/WAV/);
    expect(validateRecordings([file("call.wav"), file("other.wav")], 1)).toMatch(/up to 1/);
    expect(validateRecordings([file("call.wav", 40 * 1024 * 1024), file("call.txt")])).toMatch(/40 MB/);
  });
});
