"""Local e-KTP OCR extraction and deterministic Indonesian KTP parser.

Uses RapidOCR + ONNX Runtime (CPU-only) behind a lazy-loaded, thread-safe
singleton so the ONNX models are loaded at most once per worker process.

Privacy rules:
- Never log raw NIKs, legal names, birth dates, addresses, or image bytes.
- Only non-PII diagnostic metadata (confidence score, flag names) may be logged.
"""

from __future__ import annotations

import io
import logging
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

MAX_IMAGE_WIDTH = 1280
LOW_CONFIDENCE_THRESHOLD = 0.55

_ENGINE_LOCK = threading.Lock()
_ENGINE: Any = None

# Flag constants recorded on `VerificationSubmission.ocr_flags`.
FLAG_BLURRY_OR_UNREADABLE = "blurry_or_unreadable"
FLAG_NIK_NOT_FOUND = "nik_not_found"
FLAG_NIK_DATE_MISMATCH = "nik_date_mismatch"
FLAG_NAME_MISMATCH = "name_mismatch"

_NIK_CONFUSION_TABLE = str.maketrans(
    {
        "O": "0",
        "o": "0",
        "Q": "0",
        "D": "0",
        "I": "1",
        "l": "1",
        "|": "1",
        "Z": "2",
        "S": "5",
        "s": "5",
        "B": "8",
    }
)

_DATE_PATTERN = re.compile(r"\b(\d{2})[-/.](\d{2})[-/.](\d{4})\b")
_STOP_LABELS = (
    "PROVINSI",
    "KABUPATEN",
    "KOTA",
    "NIK",
    "NAMA",
    "TEMPAT",
    "TGL LAHIR",
    "JENIS KELAMIN",
    "GOL. DARAH",
    "GOL DARAH",
    "ALAMAT",
    "RT/RW",
    "KEL/DESA",
    "KECAMATAN",
    "AGAMA",
    "STATUS PERKAWINAN",
    "PEKERJAAN",
    "KEWARGANEGARAAN",
    "BERLAKU HINGGA",
)


@dataclass(frozen=True)
class OcrLine:
    """One recognized text line and its confidence score (0.0 to 1.0)."""

    text: str
    score: float


@dataclass(frozen=True)
class KtpOcrResult:
    """Structured fields extracted from an Indonesian e-KTP photograph."""

    nik: str | None = None
    full_name: str | None = None
    birth_date: date | None = None
    gender: str | None = None
    address: str | None = None
    ocr_confidence: float = 0.0
    ocr_flags: list[str] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        return {
            "nik": self.nik,
            "full_name": self.full_name,
            "birth_date": self.birth_date.isoformat() if self.birth_date else None,
            "gender": self.gender,
            "address": self.address,
            "ocr_confidence": self.ocr_confidence,
            "ocr_flags": list(self.ocr_flags),
        }


def _get_engine() -> Any:
    """Return the process-wide lazy-loaded RapidOCR instance."""
    global _ENGINE
    if _ENGINE is None:
        with _ENGINE_LOCK:
            if _ENGINE is None:
                from rapidocr import RapidOCR

                _ENGINE = RapidOCR()
    return _ENGINE


def preprocess_image(image_bytes: bytes) -> Image.Image:
    """Auto-orient via EXIF and resize proportionally to max width 1280px."""
    with Image.open(io.BytesIO(image_bytes)) as opened:
        oriented = ImageOps.exif_transpose(opened)
        rgb = oriented.convert("RGB")
        if rgb.width > MAX_IMAGE_WIDTH:
            scale = MAX_IMAGE_WIDTH / rgb.width
            new_height = max(1, round(rgb.height * scale))
            rgb = rgb.resize((MAX_IMAGE_WIDTH, new_height), Image.Resampling.LANCZOS)
        return rgb


def _normalize_engine_output(raw: Any) -> list[OcrLine]:
    """Normalize RapidOCR v3 (`RapidOCROutput`) or tuple `(rows, elapse)` output."""
    if raw is None:
        return []

    # RapidOCR v3 returns an object with `.txts` and `.scores`.
    txts = getattr(raw, "txts", None)
    scores = getattr(raw, "scores", None)
    if txts is not None:
        score_seq = list(scores) if scores is not None else [1.0] * len(txts)
        lines: list[OcrLine] = []
        for idx, text in enumerate(txts):
            cleaned = str(text).strip()
            if not cleaned:
                continue
            raw_score = float(score_seq[idx]) if idx < len(score_seq) else 0.0
            lines.append(OcrLine(text=cleaned, score=max(0.0, min(1.0, raw_score))))
        return lines

    # Fallback for RapidOCR v1/v2 tuple shape: ([[box, text, score], ...], elapse)
    rows = raw[0] if isinstance(raw, tuple) and raw else raw
    if isinstance(rows, list):
        lines = []
        for item in rows:
            if isinstance(item, (list, tuple)) and len(item) >= 3:
                cleaned = str(item[1]).strip()
                if cleaned:
                    lines.append(
                        OcrLine(
                            text=cleaned,
                            score=max(0.0, min(1.0, float(item[2]))),
                        )
                    )
        return lines

    return []


def decode_nik_birth_info(nik: str) -> tuple[date | None, str | None]:
    """Decode birth date and gender from digits 7..12 of a 16-digit Indonesian NIK.

    Digits 7-8 are day of birth (`01..31` for male, `+40` i.e. `41..71` for female),
    digits 9-10 are month (`01..12`), and digits 11-12 are 2-digit year.
    """
    if not re.fullmatch(r"\d{16}", nik):
        return None, None

    raw_day = int(nik[6:8])
    month = int(nik[8:10])
    year_two = int(nik[10:12])

    if raw_day > 40:
        gender = "PEREMPUAN"
        day = raw_day - 40
    else:
        gender = "LAKI-LAKI"
        day = raw_day

    today = date.today()
    current_yy = today.year % 100
    year = 2000 + year_two if year_two <= current_yy else 1900 + year_two

    try:
        parsed_date = date(year, month, day)
    except ValueError:
        return None, None

    if parsed_date > today or parsed_date < date(1900, 1, 1):
        return None, None

    return parsed_date, gender


def _extract_nik(lines: Sequence[OcrLine]) -> str | None:
    """Locate a 16-digit NIK across OCR lines, tolerating common digit confusions."""
    # Pass 1: exact 16-digit match after removing spaces/dashes.
    for line in lines:
        compact = re.sub(r"[\s\-:]", "", line.text)
        match = re.search(r"\d{16}", compact)
        if match:
            return match.group(0)

    # Pass 2: lines near a "NIK" label or mostly numeric with OCR lookalikes.
    for idx, line in enumerate(lines):
        upper = line.text.upper()
        candidates = [line.text]
        if "NIK" in upper and idx + 1 < len(lines):
            candidates.append(lines[idx + 1].text)
        for raw in candidates:
            after_colon = raw.split(":", 1)[-1]
            normalized = re.sub(
                r"[^0-9]", "", after_colon.translate(_NIK_CONFUSION_TABLE)
            )
            match = re.search(r"\d{16}", normalized)
            if match:
                return match.group(0)

    return None


def _is_label_line(text: str) -> bool:
    upper = text.upper().strip()
    return any(upper.startswith(prefix) for prefix in _STOP_LABELS)


def _extract_labeled_value(
    lines: Sequence[OcrLine],
    label_prefixes: tuple[str, ...],
) -> str | None:
    for idx, line in enumerate(lines):
        upper = line.text.upper().strip()
        for prefix in label_prefixes:
            if upper.startswith(prefix):
                # Same-line value after ":" or after the label itself.
                remainder = line.text[len(prefix) :].lstrip(" :.-").strip()
                if remainder and not _is_label_line(remainder):
                    return remainder
                # Otherwise look at the immediate next line.
                if idx + 1 < len(lines):
                    nxt = lines[idx + 1].text.lstrip(" :.-").strip()
                    if nxt and not _is_label_line(nxt):
                        return nxt
    return None


def _extract_birth_date(lines: Sequence[OcrLine]) -> date | None:
    for line in lines:
        match = _DATE_PATTERN.search(line.text)
        if not match:
            continue
        day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            parsed = date(year, month, day)
        except ValueError:
            continue
        if date(1900, 1, 1) <= parsed <= date.today():
            return parsed
    return None


def _extract_gender(lines: Sequence[OcrLine]) -> str | None:
    for line in lines:
        upper = line.text.upper()
        if "PEREMPUAN" in upper:
            return "PEREMPUAN"
        if "LAKI" in upper:
            return "LAKI-LAKI"
    return None


def _names_match(ocr_name: str, expected_name: str) -> bool:
    """Token-overlap check resilient to minor OCR punctuation/casing noise."""

    def _tokens(value: str) -> set[str]:
        return {tok for tok in re.findall(r"[A-Z]+", value.upper()) if len(tok) >= 2}

    ocr_tokens = _tokens(ocr_name)
    exp_tokens = _tokens(expected_name)
    if not ocr_tokens or not exp_tokens:
        return False
    overlap = len(ocr_tokens & exp_tokens)
    return (overlap / max(len(ocr_tokens), len(exp_tokens))) >= 0.5


def parse_ktp_lines(
    lines: Sequence[OcrLine],
    *,
    expected_name: str | None = None,
    expected_birth_date: date | None = None,
) -> KtpOcrResult:
    """Deterministically parse e-KTP fields and quality flags from OCR lines."""
    if not lines:
        return KtpOcrResult(
            ocr_confidence=0.0,
            ocr_flags=[FLAG_BLURRY_OR_UNREADABLE, FLAG_NIK_NOT_FOUND],
        )

    avg_confidence = round(sum(line.score for line in lines) / len(lines), 4)
    flags: list[str] = []

    if avg_confidence < LOW_CONFIDENCE_THRESHOLD:
        flags.append(FLAG_BLURRY_OR_UNREADABLE)

    nik = _extract_nik(lines)
    nik_date: date | None = None
    nik_gender: str | None = None

    if nik is None:
        flags.append(FLAG_NIK_NOT_FOUND)
    else:
        nik_date, nik_gender = decode_nik_birth_info(nik)
        if nik_date is None:
            flags.append(FLAG_NIK_DATE_MISMATCH)

    full_name = _extract_labeled_value(lines, ("NAMA",))
    if full_name:
        full_name = re.sub(r"[^A-Za-z\s'.-]", "", full_name).strip()
        full_name = re.sub(r"\s+", " ", full_name) or None

    parsed_birth_date = _extract_birth_date(lines)
    birth_date = parsed_birth_date or nik_date

    # Check consistency between NIK-encoded date and printed/submitted birth date.
    if nik_date is not None:
        dates_disagree = any(
            other is not None and other != nik_date
            for other in (parsed_birth_date, expected_birth_date)
        )
        if dates_disagree and FLAG_NIK_DATE_MISMATCH not in flags:
            flags.append(FLAG_NIK_DATE_MISMATCH)

    gender = _extract_gender(lines) or nik_gender
    address = _extract_labeled_value(lines, ("ALAMAT",))

    if expected_name and full_name and not _names_match(full_name, expected_name):
        flags.append(FLAG_NAME_MISMATCH)

    return KtpOcrResult(
        nik=nik,
        full_name=full_name,
        birth_date=birth_date,
        gender=gender,
        address=address,
        ocr_confidence=avg_confidence,
        ocr_flags=flags,
    )


def extract_ktp(
    image_bytes: bytes,
    *,
    expected_name: str | None = None,
    expected_birth_date: date | None = None,
) -> KtpOcrResult:
    """Preprocess an e-KTP image and extract structured fields via RapidOCR.

    Never raises on OCR failure: returns an empty result flagged as unreadable
    so KYC submission can still proceed for manual admin review.
    """
    try:
        image = preprocess_image(image_bytes)
        engine = _get_engine()
        raw = engine(image)
        lines = _normalize_engine_output(raw)
        result = parse_ktp_lines(
            lines,
            expected_name=expected_name,
            expected_birth_date=expected_birth_date,
        )
        logger.info(
            "KTP OCR completed (confidence=%.2f, flags=%s)",
            result.ocr_confidence,
            result.ocr_flags,
        )
        return result
    except Exception:
        logger.warning("KTP OCR extraction failed", exc_info=True)
        return KtpOcrResult(
            ocr_confidence=0.0,
            ocr_flags=[FLAG_BLURRY_OR_UNREADABLE, FLAG_NIK_NOT_FOUND],
        )
