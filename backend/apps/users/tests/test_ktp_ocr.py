"""Tests for local RapidOCR e-KTP parsing, NIK validation, and extract endpoint."""

import io
import json
from datetime import date
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import SimpleTestCase, TestCase
from PIL import Image
from rest_framework.test import APIClient

from apps.users.services.ktp_ocr import (
    FLAG_BLURRY_OR_UNREADABLE,
    FLAG_NAME_MISMATCH,
    FLAG_NIK_DATE_MISMATCH,
    FLAG_NIK_NOT_FOUND,
    MAX_IMAGE_WIDTH,
    OcrLine,
    decode_nik_birth_info,
    extract_ktp,
    parse_ktp_lines,
    preprocess_image,
)
from apps.users.tests.test_verification import make_user


def _make_jpeg_bytes(width: int = 800, height: int = 500) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(240, 244, 250)).save(buf, format="JPEG")
    return buf.getvalue()


class KtpOcrParserTests(SimpleTestCase):
    def test_decode_nik_male_and_female_plus_40(self) -> None:
        male_date, male_gender = decode_nik_birth_info("6471051405970001")
        self.assertEqual(male_date, date(1997, 5, 14))
        self.assertEqual(male_gender, "LAKI-LAKI")

        # Female encodes day + 40: 22 + 40 = 62 -> 22 Mar 1998.
        female_date, female_gender = decode_nik_birth_info("6471056203980002")
        self.assertEqual(female_date, date(1998, 3, 22))
        self.assertEqual(female_gender, "PEREMPUAN")

    def test_decode_nik_rejects_invalid_calendar_date(self) -> None:
        bad_date, bad_gender = decode_nik_birth_info("6471053915970001")
        self.assertIsNone(bad_date)
        self.assertIsNone(bad_gender)

    def test_parse_ktp_lines_extracts_all_fields_cleanly(self) -> None:
        lines = [
            OcrLine("PROVINSI KALIMANTAN TIMUR", 0.96),
            OcrLine("KOTA BALIKPAPAN", 0.95),
            OcrLine("NIK : 6471051405970001", 0.94),
            OcrLine("Nama : RIZKY PRATAMA PUTRA", 0.93),
            OcrLine("Tempat/Tgl Lahir : BALIKPAPAN, 14-05-1997", 0.92),
            OcrLine("Jenis Kelamin : LAKI-LAKI", 0.95),
            OcrLine("Alamat : JL. SOEKARNO HATTA KM 15", 0.91),
        ]

        result = parse_ktp_lines(
            lines,
            expected_name="Rizky Pratama Putra",
            expected_birth_date=date(1997, 5, 14),
        )

        self.assertEqual(result.nik, "6471051405970001")
        self.assertEqual(result.full_name, "RIZKY PRATAMA PUTRA")
        self.assertEqual(result.birth_date, date(1997, 5, 14))
        self.assertEqual(result.gender, "LAKI-LAKI")
        self.assertEqual(result.address, "JL. SOEKARNO HATTA KM 15")
        self.assertGreater(result.ocr_confidence, 0.9)
        self.assertEqual(result.ocr_flags, [])

    def test_parse_ktp_lines_recovers_ocr_digit_lookalikes_in_nik(self) -> None:
        lines = [
            OcrLine("NIK : 647lO562O398OOOZ", 0.88),
            OcrLine("Nama", 0.90),
            OcrLine("RINA PUTRI MAHARANI", 0.91),
        ]

        result = parse_ktp_lines(lines)

        self.assertEqual(result.nik, "6471056203980002")
        self.assertEqual(result.birth_date, date(1998, 3, 22))
        self.assertEqual(result.gender, "PEREMPUAN")
        self.assertEqual(result.full_name, "RINA PUTRI MAHARANI")

    def test_parse_ktp_lines_flags_blurry_and_missing_nik(self) -> None:
        result = parse_ktp_lines([OcrLine("KABUR", 0.31)])

        self.assertIsNone(result.nik)
        self.assertIn(FLAG_BLURRY_OR_UNREADABLE, result.ocr_flags)
        self.assertIn(FLAG_NIK_NOT_FOUND, result.ocr_flags)

    def test_parse_ktp_lines_flags_date_and_name_mismatches(self) -> None:
        lines = [
            OcrLine("NIK : 6471051405970001", 0.91),
            OcrLine("Nama : BUDI SANTOSO", 0.90),
            OcrLine("Tempat/Tgl Lahir : SAMARINDA, 01-01-1990", 0.89),
        ]

        result = parse_ktp_lines(
            lines,
            expected_name="ANDI WIJAYA",
            expected_birth_date=date(1990, 1, 1),
        )

        self.assertIn(FLAG_NIK_DATE_MISMATCH, result.ocr_flags)
        self.assertIn(FLAG_NAME_MISMATCH, result.ocr_flags)

    def test_preprocess_image_resizes_wide_image_to_1280px(self) -> None:
        wide_bytes = _make_jpeg_bytes(2560, 1600)
        processed = preprocess_image(wide_bytes)

        self.assertEqual(processed.width, MAX_IMAGE_WIDTH)
        self.assertEqual(processed.height, 800)

    def test_extract_ktp_uses_mocked_rapidocr_output(self) -> None:
        fake_output = SimpleNamespace(
            txts=(
                "NIK : 6471051405970001",
                "Nama : RIZKY PRATAMA",
                "Tempat/Tgl Lahir : BALIKPAPAN, 14-05-1997",
            ),
            scores=(0.95, 0.92, 0.91),
        )
        with patch(
            "apps.users.services.ktp_ocr._get_engine",
            return_value=lambda _img: fake_output,
        ):
            result = extract_ktp(_make_jpeg_bytes())

        self.assertEqual(result.nik, "6471051405970001")
        self.assertEqual(result.full_name, "RIZKY PRATAMA")
        self.assertEqual(result.birth_date, date(1997, 5, 14))
        self.assertEqual(result.ocr_flags, [])


class KtpExtractEndpointTests(TestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()

    def test_extract_endpoint_requires_authentication(self) -> None:
        response = cast(HttpResponse, self.api.post("/api/v1/users/kyc/extract-ktp/"))
        self.assertEqual(response.status_code, 401)

    def test_extract_endpoint_returns_parsed_ktp_fields(self) -> None:
        fake_output = SimpleNamespace(
            txts=(
                "NIK : 6471056203980002",
                "Nama : RINA PUTRI",
                "Tempat/Tgl Lahir : BALIKPAPAN, 22-03-1998",
            ),
            scores=(0.94, 0.93, 0.91),
        )
        upload = SimpleUploadedFile(
            "ktp.jpg", _make_jpeg_bytes(), content_type="image/jpeg"
        )
        with patch(
            "apps.users.services.ktp_ocr._get_engine",
            return_value=lambda _img: fake_output,
        ):
            self.api.force_authenticate(self.user)
            response = cast(
                HttpResponse,
                self.api.post(
                    "/api/v1/users/kyc/extract-ktp/",
                    {"file": upload},
                    format="multipart",
                ),
            )

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)["data"]
        self.assertEqual(data["nik"], "6471056203980002")
        self.assertEqual(data["full_name"], "RINA PUTRI")
        self.assertEqual(data["birth_date"], "1998-03-22")
        self.assertEqual(data["gender"], "PEREMPUAN")
        self.assertEqual(data["ocr_flags"], [])
