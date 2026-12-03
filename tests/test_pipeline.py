from __future__ import annotations

import argparse
import contextlib
import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from src import __main__ as cli
from src import pipeline
from src.models import DecodeHit


class PipelineTest(unittest.TestCase):
    def test_resolve_input_dir_defaults_to_invoice_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            default_input = Path(tmp) / "01_invoice"

            with patch.object(pipeline, "_DEFAULT_INPUT", default_input):
                resolved = pipeline._resolve_input_dir(argparse.Namespace(input=None))

        self.assertEqual(resolved, default_input)

    def test_resolve_output_path_defaults_to_invoice_results_in_input_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp)
            resolved = pipeline._resolve_output_path(input_dir, argparse.Namespace(output=None))

        self.assertEqual(resolved, input_dir / "invoice_results.csv")

    def test_resolve_output_path_keeps_relative_output_inside_input_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp)
            resolved = pipeline._resolve_output_path(input_dir, argparse.Namespace(output="result.csv"))

        self.assertEqual(resolved, input_dir / "result.csv")

    def test_cli_scan_maps_directory_and_output_to_run_batch(self) -> None:
        with patch.object(cli, "setup_platform"), \
             patch("src.pipeline.run_batch", return_value=0) as run_batch:
            code = cli.main(["scan", "/tmp/invoices", "--output", "out.csv"])

        self.assertEqual(code, 0)
        args = run_batch.call_args.args[0]
        self.assertEqual(args.command, "scan")
        self.assertEqual(args.input, "/tmp/invoices")
        self.assertEqual(args.output, "out.csv")

    def test_cli_directory_without_subcommand_maps_to_run_batch(self) -> None:
        with patch.object(cli, "setup_platform"), \
             patch("src.pipeline.run_batch", return_value=0) as run_batch:
            code = cli.main(["/tmp/invoices"])

        self.assertEqual(code, 0)
        args = run_batch.call_args.args[0]
        self.assertEqual(args.command, "scan")
        self.assertEqual(args.input, "/tmp/invoices")

    def test_cli_prompts_for_directory_when_no_args(self) -> None:
        with patch.object(cli, "setup_platform"), \
             patch("builtins.input", return_value='"/tmp/invoices folder"'), \
             patch("src.pipeline.run_batch", return_value=0) as run_batch:
            code = cli.main([])

        self.assertEqual(code, 0)
        args = run_batch.call_args.args[0]
        self.assertEqual(args.command, "scan")
        self.assertEqual(args.input, "/tmp/invoices folder")

    def test_parse_common_invoice_qr_format(self) -> None:
        raw = "01,04,044032100111,12345678,99.50,20260417,12345678901234567890,ABC"
        result = pipeline._parse_invoice_qr(raw, "invoice.jpg")

        self.assertEqual(result.status, "ok")
        self.assertEqual(result.file, "invoice.jpg")
        self.assertEqual(result.invoice_type, "04")
        self.assertEqual(result.invoice_code, "044032100111")
        self.assertEqual(result.invoice_number, "12345678")
        self.assertEqual(result.amount, "99.50")
        self.assertEqual(result.invoice_date, "20260417")
        self.assertEqual(result.invoice_date_formatted, "2026-04-17")
        self.assertEqual(result.check_code, "12345678901234567890")
        self.assertEqual(result.qr_extra, "ABC")
        self.assertEqual(result.raw, raw)

    def test_parse_e_invoice_qr_with_empty_code_and_check_code(self) -> None:
        raw = "01,31,,26322000005399718286,38998.00,20260702,,3F32"
        result = pipeline._parse_invoice_qr(raw, "1.jpg")

        self.assertEqual(result.status, "ok")
        self.assertEqual(result.invoice_type, "31")
        self.assertEqual(result.invoice_code, "")
        self.assertEqual(result.invoice_number, "26322000005399718286")
        self.assertEqual(result.amount, "38998.00")
        self.assertEqual(result.invoice_date, "20260702")
        self.assertEqual(result.invoice_date_formatted, "2026-07-02")
        self.assertEqual(result.check_code, "")
        self.assertEqual(result.qr_extra, "3F32")
        self.assertEqual(result.raw, raw)

    def test_parse_unknown_qr_keeps_raw_as_unparsed(self) -> None:
        result = pipeline._parse_invoice_qr("hello", "invoice.jpg")

        self.assertEqual(result.status, "unparsed")
        self.assertEqual(result.raw, "hello")
        self.assertIn("不是已知发票格式", result.error)

    def test_renamed_invoice_name_uses_three_digits_then_four_digits(self) -> None:
        self.assertEqual(pipeline._renamed_invoice_name(1, ".jpg"), "001.jpg")
        self.assertEqual(pipeline._renamed_invoice_name(999, ".jpg"), "999.jpg")
        self.assertEqual(pipeline._renamed_invoice_name(1000, ".jpg"), "0001.jpg")
        self.assertEqual(pipeline._renamed_invoice_name(1001, ".jpg"), "0002.jpg")

    def test_rename_images_in_order_sorts_a_to_z_and_renames_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp)
            Image.new("RGB", (100, 100), "white").save(src_dir / "b.JPG")
            Image.new("RGB", (100, 100), "white").save(src_dir / "A.png")
            Image.new("RGB", (100, 100), "white").save(src_dir / "001.jpg")

            renamed = pipeline._rename_images_in_order(list(src_dir.iterdir()))

            self.assertEqual([path.name for path in renamed], ["001.jpg", "002.png", "003.jpg"])
            self.assertTrue((src_dir / "001.jpg").exists())
            self.assertTrue((src_dir / "002.png").exists())
            self.assertTrue((src_dir / "003.jpg").exists())

    def test_process_one_scans_invoice_qr(self) -> None:
        original_qr = pipeline.scan_qr

        def fake_qr(img, rotation, deep=False):
            if rotation == 0:
                return [DecodeHit("qrcode", "01,04,044032100111,12345678,99.50,20260417,1234567890", rotation, "full", "fake", 100)]
            return []

        pipeline.scan_qr = fake_qr
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "invoice.jpg"
                Image.new("RGB", (100, 100), "white").save(path)
                outcome = pipeline.process_one(path)

                self.assertEqual(outcome.status, "ok")
                self.assertEqual(outcome.result.invoice_number, "12345678")
                self.assertTrue(path.exists())
        finally:
            pipeline.scan_qr = original_qr

    def test_run_batch_writes_csv_for_all_images(self) -> None:
        def fake_process_one_timed(src, progress=None):
            if src.name == "001.jpg":
                result = pipeline.InvoiceQrResult(
                    file=src.name,
                    status="ok",
                    invoice_type="04",
                    invoice_code="044032100111",
                    invoice_number="12345678",
                    amount="99.50",
                    invoice_date="20260417",
                    invoice_date_formatted="2026-04-17",
                    check_code="1234567890",
                    raw="01,04,044032100111,12345678,99.50,20260417,1234567890",
                )
                return src, pipeline.ProcessOutcome(status="ok", result=result), 0.1
            result = pipeline.InvoiceQrResult(file=src.name, status="fail", error="识别失败，无二维码")
            return src, pipeline.ProcessOutcome(status="fail", result=result, error_note=result.error), 0.1

        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp)
            Image.new("RGB", (100, 100), "white").save(src_dir / "a.jpg")
            Image.new("RGB", (100, 100), "white").save(src_dir / "b.jpg")

            with patch.object(pipeline, "_process_one_timed", fake_process_one_timed):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = pipeline.run_batch(argparse.Namespace(input=str(src_dir), output=None))

            csv_path = src_dir / "invoice_results.csv"
            self.assertEqual(code, 0)
            self.assertTrue(csv_path.exists())
            self.assertFalse((src_dir / "a.jpg").exists())
            self.assertFalse((src_dir / "b.jpg").exists())
            self.assertTrue((src_dir / "001.jpg").exists())
            self.assertTrue((src_dir / "002.jpg").exists())

            with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))

            self.assertEqual(len(rows), 2)
            self.assertEqual(list(rows[0].keys()), ["发票名称", "识别结果", "开票日期", "发票号码", "开票金额"])
            self.assertEqual(rows[0]["发票名称"], "001.jpg")
            self.assertEqual(rows[0]["识别结果"], "识别成功")
            self.assertEqual(rows[0]["开票日期"], "2026-04-17")
            self.assertEqual(rows[0]["发票号码"], "12345678")
            self.assertEqual(rows[0]["开票金额"], "99.50")
            self.assertEqual(rows[1]["发票名称"], "002.jpg")
            self.assertEqual(rows[1]["识别结果"], "识别失败，无二维码")
            self.assertEqual(rows[1]["开票日期"], "")
            self.assertEqual(rows[1]["发票号码"], "")
            self.assertEqual(rows[1]["开票金额"], "")

    def test_run_batch_returns_error_for_missing_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing"
            code = pipeline.run_batch(argparse.Namespace(input=str(missing), output=None))
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
