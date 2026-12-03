from __future__ import annotations

import argparse
import csv
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List

from PIL import Image, ImageOps

from .models import IMAGE_EXTS
from .qrcode_scan import scan as scan_qr
from .utils import rotate_pil

_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_INPUT = _ROOT / "01_invoice"
_DEFAULT_OUTPUT_NAME = "invoice_results.csv"
_NO_QR_MESSAGE = "识别失败，无二维码"

ProgressCallback = Callable[[Path, int, int, str], None]


@dataclass
class InvoiceQrResult:
    file: str
    status: str
    invoice_type: str = ""
    invoice_code: str = ""
    invoice_number: str = ""
    amount: str = ""
    invoice_date: str = ""
    invoice_date_formatted: str = ""
    check_code: str = ""
    qr_extra: str = ""
    raw: str = ""
    error: str = ""


@dataclass
class ProcessOutcome:
    status: str
    result: InvoiceQrResult
    error_note: str = ""


class BatchReporter:
    def __init__(self) -> None:
        self._lock = threading.Lock()

    def step(self, src: Path, step: int, total_steps: int, label: str) -> None:
        with self._lock:
            print(f"  🔄 {src.name}  第{step}/{total_steps}步：{label}", flush=True)

    def line(self, text: str = "") -> None:
        with self._lock:
            print(text, flush=True)


def _emit_progress(progress: ProgressCallback | None, src: Path, step: int, total_steps: int, label: str) -> None:
    if progress is not None:
        progress(src, step, total_steps, label)


def _resolve_input_dir(args: argparse.Namespace) -> Path:
    if getattr(args, "input", None):
        return Path(args.input).resolve()
    return _DEFAULT_INPUT


def _resolve_output_path(input_dir: Path, args: argparse.Namespace) -> Path:
    output = getattr(args, "output", None)
    if not output:
        return input_dir / _DEFAULT_OUTPUT_NAME
    path = Path(output)
    if not path.is_absolute():
        path = input_dir / path
    return path


def _image_sort_key(path: Path) -> tuple[str, str]:
    return (path.name.casefold(), path.name)


def _renamed_invoice_name(index: int, suffix: str) -> str:
    if index <= 999:
        return f"{index:03d}{suffix}"
    return f"{index - 999:04d}{suffix}"


def _rename_images_in_order(images: List[Path]) -> List[Path]:
    sorted_images = sorted(images, key=_image_sort_key)
    planned = [
        (src, src.with_name(_renamed_invoice_name(index, src.suffix.lower())))
        for index, src in enumerate(sorted_images, 1)
    ]
    token = f"{int(time.time() * 1000)}"
    staged = []
    for index, (src, target) in enumerate(planned, 1):
        temp = src.with_name(f".invoice_rename_tmp_{token}_{index}{src.suffix.lower()}")
        src.rename(temp)
        staged.append((temp, target))
    renamed = []
    for temp, target in staged:
        temp.rename(target)
        renamed.append(target)
    return renamed


def _result_message(row: InvoiceQrResult) -> str:
    if row.status == "ok":
        return "识别成功"
    if row.status == "fail" and row.error == _NO_QR_MESSAGE:
        return _NO_QR_MESSAGE
    if row.error:
        return f"识别失败，{row.error}"
    if row.status == "unparsed":
        return "识别失败，二维码格式未知"
    return "识别失败"


def _scan_qr_text(img: Image.Image, deep: bool) -> str:
    w, h = img.size
    rotations = (0, 180) if w >= h else (90, 270)
    for rotation in rotations:
        rotated = rotate_pil(img, rotation)
        hits = scan_qr(rotated, rotation, deep=deep)
        if hits:
            return hits[0].value
    return ""


def _format_invoice_date(value: str) -> str:
    if len(value) == 8 and value.isdigit():
        return f"{value[:4]}-{value[4:6]}-{value[6:8]}"
    return value


def _fill_invoice_fields(
    result: InvoiceQrResult,
    invoice_type: str,
    invoice_code: str,
    invoice_number: str,
    amount: str,
    invoice_date: str,
    check_code: str,
    extra_parts: List[str],
) -> InvoiceQrResult:
    result.invoice_type = invoice_type
    result.invoice_code = invoice_code
    result.invoice_number = invoice_number
    result.amount = amount
    result.invoice_date = invoice_date
    result.invoice_date_formatted = _format_invoice_date(invoice_date)
    result.check_code = check_code
    result.qr_extra = ",".join(extra_parts)
    return result


def _parse_invoice_qr(raw: str, file_name: str) -> InvoiceQrResult:
    parts = [part.strip() for part in raw.split(",")]
    result = InvoiceQrResult(file=file_name, status="ok", raw=raw)

    # 常见增值税发票二维码格式：
    # 01,发票类型,发票代码,发票号码,金额,开票日期,校验码,...
    # 数电/电子发票可能没有发票代码和校验码，例如：
    # 01,31,,26322000005399718286,38998.00,20260702,,3F32
    if len(parts) >= 7 and parts[0] == "01":
        return _fill_invoice_fields(
            result=result,
            invoice_type=parts[1],
            invoice_code=parts[2],
            invoice_number=parts[3],
            amount=parts[4],
            invoice_date=parts[5],
            check_code=parts[6],
            extra_parts=parts[7:],
        )

    # 部分票据或平台导出的二维码不带 01 头；保留原始内容，并尽量按相邻字段拆出前几列。
    if len(parts) >= 5:
        return _fill_invoice_fields(
            result=result,
            invoice_type=parts[0],
            invoice_code=parts[1],
            invoice_number=parts[2],
            amount=parts[3],
            invoice_date=parts[4],
            check_code=parts[5] if len(parts) >= 6 else "",
            extra_parts=parts[6:],
        )

    result.status = "unparsed"
    result.error = "二维码内容不是已知发票格式"
    return result


def process_one(src: Path, progress: ProgressCallback | None = None) -> ProcessOutcome:
    total_steps = 3
    _emit_progress(progress, src, 1, total_steps, "读取图片")
    try:
        with Image.open(src) as raw_img:
            base = ImageOps.exif_transpose(raw_img)
    except Exception:
        result = InvoiceQrResult(file=src.name, status="error", error="图片无法读取")
        return ProcessOutcome(status="error", result=result, error_note=result.error)

    _emit_progress(progress, src, 2, total_steps, "二维码快扫")
    qr_text = _scan_qr_text(base, deep=False)

    if not qr_text:
        _emit_progress(progress, src, 3, total_steps, "二维码深扫")
        qr_text = _scan_qr_text(base, deep=True)

    if not qr_text:
        result = InvoiceQrResult(file=src.name, status="fail", error=_NO_QR_MESSAGE)
        return ProcessOutcome(status="fail", result=result, error_note=result.error)

    result = _parse_invoice_qr(qr_text, src.name)
    return ProcessOutcome(status=result.status, result=result, error_note=result.error)


def _process_one_timed(
    src: Path,
    progress: ProgressCallback | None = None,
) -> tuple[Path, ProcessOutcome, float]:
    started = time.time()
    try:
        outcome = process_one(src, progress=progress)
    except Exception as exc:
        result = InvoiceQrResult(
            file=src.name,
            status="error",
            error=f"处理异常: {type(exc).__name__}: {exc}",
        )
        outcome = ProcessOutcome(status="error", result=result, error_note=result.error)
    return src, outcome, time.time() - started


def _write_csv(path: Path, rows: List[InvoiceQrResult]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["发票名称", "识别结果", "开票日期", "发票号码", "开票金额"])
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "发票名称": row.file,
                "识别结果": _result_message(row),
                "开票日期": row.invoice_date_formatted or row.invoice_date,
                "发票号码": row.invoice_number,
                "开票金额": row.amount,
            })


def _run_batch_export(images: List[Path], output_path: Path) -> dict[str, int]:
    total = len(images)
    ok = fail = error = unparsed = 0
    rows: List[InvoiceQrResult] = []
    workers = max(1, min(4, os.cpu_count() or 1, total))
    started = time.time()

    print(f"📄 发票二维码批量识别  共 {total} 张")
    print(f"📌 输出 CSV: {output_path}\n")

    reporter = BatchReporter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(_process_one_timed, src, reporter.step) for src in images]
        for index, future in enumerate(as_completed(futures), 1):
            src, outcome, elapsed = future.result()
            rows.append(outcome.result)
            tag = f"[{index}/{total}]"

            if outcome.status == "ok":
                ok += 1
                reporter.line(f"  ✅ {tag} {src.name}  {outcome.result.invoice_number or outcome.result.raw}  {elapsed:.1f}s")
            elif outcome.status == "unparsed":
                unparsed += 1
                reporter.line(f"  ⚠️ {tag} {src.name}  已识别但未解析为已知发票格式  {elapsed:.1f}s")
            elif outcome.status == "error":
                error += 1
                reporter.line(f"  ❌ {tag} {src.name}  {outcome.error_note}  {elapsed:.1f}s")
            else:
                fail += 1
                reporter.line(f"  ❌ {tag} {src.name}  {outcome.error_note}  {elapsed:.1f}s")

    rows.sort(key=lambda row: row.file)
    _write_csv(output_path, rows)

    total_time = time.time() - started
    print(f"\n{'━' * 44}")
    print(f"📊 全部完成  共 {total} 张  ✅ {ok}  ⚠️ {unparsed}  ❌ {fail}  错误 {error}  ⏱ {total_time:.1f}s")
    print(f"📄 已生成: {output_path}")
    return {"ok": ok, "unparsed": unparsed, "fail": fail, "error": error, "total": total}


def run_batch(args: argparse.Namespace) -> int:
    input_dir = _resolve_input_dir(args)

    if not input_dir.is_dir():
        print(f"❌ 发票图片目录不存在: {input_dir}")
        return 1

    images = sorted(
        path for path in input_dir.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTS
    )
    if not images:
        print(f"📂 {input_dir.name}/ 中没有待识别发票图片")
        return 0

    images = _rename_images_in_order(images)
    output_path = _resolve_output_path(input_dir, args)
    _run_batch_export(images, output_path)
    return 0
