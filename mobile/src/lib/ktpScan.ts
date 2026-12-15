import type { KtpOcrExtraction } from "@/lib/types";
import { maskBirthDate, NIK_LENGTH } from "@/lib/verification";

/**
 * What the e-KTP step shows about the server's RapidOCR read.
 *
 * The OCR result is advisory: it pre-fills the form, it never decides. So every
 * state except `scanning` lets the user continue — a card the model could not
 * read is still a card a reviewer can judge, and a typed NIK is still accepted.
 * `unreadable` only changes which action is *primary* (retake), not whether the
 * other one exists.
 */
export type KtpScanState =
  | { kind: "idle" }
  | { kind: "scanning" }
  | {
      kind: "read";
      nik: string | null;
      fullName: string | null;
      /** `DD/MM/YYYY`, ready for the form. */
      birthDate: string | null;
      /** Non-blocking notes, e.g. the NIK and the printed date disagree. */
      notes: string[];
    }
  | { kind: "unreadable"; reasons: string[] }
  /** The request itself failed (network, 503, oversize): fill in by hand. */
  | { kind: "failed" };

/** The one primary action the step-one footer offers in each state. */
export type KtpStepAction = "capture" | "processing" | "continue" | "retake";

const FLAG_REASONS: Record<string, string> = {
  blurry_or_unreadable:
    "Foto buram atau terkena pantulan cahaya, sehingga tulisan sulit dibaca.",
  nik_not_found: "Tulisan NIK kurang jelas atau tertutup pantulan cahaya.",
  nik_date_mismatch:
    "Tanggal lahir di kartu tidak cocok dengan NIK — periksa kembali angkanya.",
  name_mismatch: "Nama di kartu tidak cocok dengan nama yang diisi.",
};

/** Flags that mean the card could not be read well enough to pre-fill the NIK. */
const BLOCKING_FLAGS = new Set(["blurry_or_unreadable", "nik_not_found"]);

/** Indonesian sentence for an OCR flag; unknown flags get a generic one. */
export function describeOcrFlag(flag: string): string {
  return FLAG_REASONS[flag] ?? "Sebagian data e-KTP tidak terbaca dengan jelas.";
}

/** `YYYY-MM-DD` from the API to the `DD/MM/YYYY` the form types, or null. */
export function isoToFormDate(iso: string | null | undefined): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso ?? "");
  if (!match) {
    return null;
  }
  return maskBirthDate(`${match[3]}${match[2]}${match[1]}`);
}

/** The fields an OCR read can fill, each only when it looks usable. */
export function ocrFormValues(extracted: KtpOcrExtraction | undefined): {
  idNumber: string | null;
  legalName: string | null;
  birthDate: string | null;
} {
  const nik = extracted?.nik?.replace(/\D/g, "") ?? "";
  const name = extracted?.full_name?.trim() ?? "";
  return {
    idNumber: nik.length === NIK_LENGTH ? nik : null,
    legalName: name.length > 0 ? name : null,
    birthDate: isoToFormDate(extracted?.birth_date),
  };
}

export function ktpScanState({
  hasDocument,
  isPending,
  isError,
  data,
}: {
  hasDocument: boolean;
  isPending: boolean;
  isError: boolean;
  data: KtpOcrExtraction | undefined;
}): KtpScanState {
  if (!hasDocument) {
    return { kind: "idle" };
  }
  if (isPending) {
    return { kind: "scanning" };
  }
  if (isError || data === undefined) {
    return { kind: "failed" };
  }

  const values = ocrFormValues(data);
  const flags = data.ocr_flags ?? [];
  const blocking = flags.filter((flag) => BLOCKING_FLAGS.has(flag));

  if (values.idNumber === null || blocking.length > 0) {
    const reasons = (blocking.length > 0 ? blocking : ["nik_not_found"]).map(
      describeOcrFlag,
    );
    return { kind: "unreadable", reasons: [...new Set(reasons)] };
  }

  return {
    kind: "read",
    nik: values.idNumber,
    fullName: values.legalName,
    birthDate: values.birthDate,
    notes: flags
      .filter((flag) => !BLOCKING_FLAGS.has(flag))
      .map(describeOcrFlag),
  };
}

/** Which action leads the step-one footer. */
export function ktpStepAction(state: KtpScanState): KtpStepAction {
  switch (state.kind) {
    case "idle":
      return "capture";
    case "scanning":
      return "processing";
    case "unreadable":
      return "retake";
    case "read":
    case "failed":
      return "continue";
  }
}

/** Whether step two may be opened. Only an in-flight read holds it back. */
export function canLeavePhotoStep(state: KtpScanState): boolean {
  return state.kind !== "idle" && state.kind !== "scanning";
}
