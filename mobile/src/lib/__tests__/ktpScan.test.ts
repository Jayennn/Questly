import { describe, expect, it } from "@jest/globals";

import {
  canLeavePhotoStep,
  describeOcrFlag,
  isoToFormDate,
  ktpScanState,
  ktpStepAction,
  ocrFormValues,
} from "@/lib/ktpScan";
import type { KtpOcrExtraction } from "@/lib/types";

/**
 * The e-KTP photo step reads its whole state from these helpers: whether the
 * scan is running, what was read, why a card was refused, and which button
 * leads. The screen only draws the answer.
 */

function extraction(over: Partial<KtpOcrExtraction> = {}): KtpOcrExtraction {
  return {
    nik: "6471056203980002",
    full_name: "RINA PUTRI",
    birth_date: "1998-03-22",
    gender: "PEREMPUAN",
    address: null,
    ocr_confidence: 0.93,
    ocr_flags: [],
    ...over,
  };
}

const base = { hasDocument: true, isPending: false, isError: false };

describe("ktpScanState", () => {
  it("is idle before a photo exists", () => {
    const state = ktpScanState({ ...base, hasDocument: false, data: undefined });
    expect(state).toEqual({ kind: "idle" });
    expect(ktpStepAction(state)).toBe("capture");
    expect(canLeavePhotoStep(state)).toBe(false);
  });

  it("holds the user on step one while the scan runs", () => {
    const state = ktpScanState({ ...base, isPending: true, data: undefined });
    expect(state.kind).toBe("scanning");
    expect(ktpStepAction(state)).toBe("processing");
    expect(canLeavePhotoStep(state)).toBe(false);
  });

  it("previews NIK and name on a clean read and lets the user continue", () => {
    const state = ktpScanState({ ...base, data: extraction() });
    expect(state).toEqual({
      kind: "read",
      nik: "6471056203980002",
      fullName: "RINA PUTRI",
      birthDate: "22/03/1998",
      notes: [],
    });
    expect(ktpStepAction(state)).toBe("continue");
    expect(canLeavePhotoStep(state)).toBe(true);
  });

  it("makes retake primary for a blurry card, with a specific reason", () => {
    const state = ktpScanState({
      ...base,
      data: extraction({
        nik: null,
        full_name: null,
        ocr_flags: ["blurry_or_unreadable", "nik_not_found"],
      }),
    });
    expect(state.kind).toBe("unreadable");
    if (state.kind === "unreadable") {
      expect(state.reasons).toHaveLength(2);
      expect(state.reasons[1]).toMatch(/NIK kurang jelas/);
    }
    expect(ktpStepAction(state)).toBe("retake");
    // Advisory only: the user may still continue and type the data.
    expect(canLeavePhotoStep(state)).toBe(true);
  });

  it("treats a missing NIK as unreadable even without a flag", () => {
    const state = ktpScanState({ ...base, data: extraction({ nik: "12345" }) });
    expect(state.kind).toBe("unreadable");
  });

  it("keeps a date mismatch as a note rather than a refusal", () => {
    const state = ktpScanState({
      ...base,
      data: extraction({ ocr_flags: ["nik_date_mismatch"] }),
    });
    expect(state.kind).toBe("read");
    if (state.kind === "read") {
      expect(state.notes).toEqual([describeOcrFlag("nik_date_mismatch")]);
    }
  });

  it("falls back to manual entry when the request fails", () => {
    const state = ktpScanState({ ...base, isError: true, data: undefined });
    expect(state.kind).toBe("failed");
    expect(ktpStepAction(state)).toBe("continue");
    expect(canLeavePhotoStep(state)).toBe(true);
  });
});

describe("ocrFormValues", () => {
  it("fills only usable fields", () => {
    expect(ocrFormValues(extraction({ full_name: "  ", birth_date: "bad" }))).toEqual(
      { idNumber: "6471056203980002", legalName: null, birthDate: null },
    );
    expect(ocrFormValues(undefined)).toEqual({
      idNumber: null,
      legalName: null,
      birthDate: null,
    });
  });

  it("converts the API date to the form mask", () => {
    expect(isoToFormDate("1998-03-22")).toBe("22/03/1998");
    expect(isoToFormDate(null)).toBeNull();
  });
});

describe("describeOcrFlag", () => {
  it("has a generic Indonesian fallback", () => {
    expect(describeOcrFlag("something_new")).toMatch(/tidak terbaca/);
  });
});
