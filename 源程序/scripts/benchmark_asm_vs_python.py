"""Compare PixelLab MASM kernels with equivalent pure-Python pixel loops."""
import argparse
import csv
import ctypes
import json
import platform
import random
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.image_engine import ImageEngine  # noqa: E402


def python_process(operation, src, dst, width, height, parameter=0):
    pixels = width * height
    if operation == "invert":
        for i in range(0, pixels * 4, 4):
            dst[i] = 255 - src[i]
            dst[i + 1] = 255 - src[i + 1]
            dst[i + 2] = 255 - src[i + 2]
            dst[i + 3] = src[i + 3]
    elif operation == "grayscale":
        for i in range(0, pixels * 4, 4):
            gray = (77 * src[i] + 150 * src[i + 1] + 29 * src[i + 2]) >> 8
            dst[i] = gray
            dst[i + 1] = gray
            dst[i + 2] = gray
            dst[i + 3] = src[i + 3]
    elif operation == "brightness":
        for i in range(0, pixels * 4, 4):
            dst[i] = min(255, max(0, src[i] + parameter))
            dst[i + 1] = min(255, max(0, src[i + 1] + parameter))
            dst[i + 2] = min(255, max(0, src[i + 2] + parameter))
            dst[i + 3] = src[i + 3]
    elif operation == "threshold":
        for i in range(0, pixels * 4, 4):
            gray = (77 * src[i] + 150 * src[i + 1] + 29 * src[i + 2]) >> 8
            value = 255 if gray >= parameter else 0
            dst[i] = value
            dst[i + 1] = value
            dst[i + 2] = value
            dst[i + 3] = src[i + 3]
    elif operation == "flip_horizontal":
        for y in range(height):
            row = y * width * 4
            for x in range(width):
                source = row + x * 4
                target = row + (width - 1 - x) * 4
                dst[target] = src[source]
                dst[target + 1] = src[source + 1]
                dst[target + 2] = src[source + 2]
                dst[target + 3] = src[source + 3]
    elif operation == "rotate90":
        for y in range(height):
            for x in range(width):
                source = (y * width + x) * 4
                target = (x * height + height - 1 - y) * 4
                dst[target] = src[source]
                dst[target + 1] = src[source + 1]
                dst[target + 2] = src[source + 2]
                dst[target + 3] = src[source + 3]
    elif operation == "mosaic":
        block = parameter
        for top in range(0, height, block):
            bottom = min(top + block, height)
            for left in range(0, width, block):
                right = min(left + block, width)
                red = green = blue = count = 0
                for y in range(top, bottom):
                    for x in range(left, right):
                        i = (y * width + x) * 4
                        red += src[i]
                        green += src[i + 1]
                        blue += src[i + 2]
                        count += 1
                red //= count
                green //= count
                blue //= count
                for y in range(top, bottom):
                    for x in range(left, right):
                        i = (y * width + x) * 4
                        dst[i] = red
                        dst[i + 1] = green
                        dst[i + 2] = blue
                        dst[i + 3] = src[i + 3]
    elif operation == "blur3x3":
        dst[:] = src
        for y in range(1, height - 1):
            for x in range(1, width - 1):
                red = green = blue = 0
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        i = ((y + dy) * width + x + dx) * 4
                        red += src[i]
                        green += src[i + 1]
                        blue += src[i + 2]
                i = (y * width + x) * 4
                dst[i] = red // 9
                dst[i + 1] = green // 9
                dst[i + 2] = blue // 9
                dst[i + 3] = src[i + 3]
    else:
        raise ValueError(operation)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/test-results/asm-python-benchmark.json")
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("use at least 3 repeats")

    engine = ImageEngine(ROOT / "build/pixellab.dll")
    sizes = [(640, 480), (1280, 720), (1920, 1080), (3840, 2160)]
    operations = [
        ("invert", 0), ("grayscale", 0), ("brightness", 32),
        ("threshold", 128), ("flip_horizontal", 0), ("rotate90", 0),
        ("mosaic", 8), ("blur3x3", 0),
    ]
    results = []
    for width, height in sizes:
        pixels = width * height
        src_bytes = random.Random(20261225 + pixels).randbytes(pixels * 4)
        src = (ctypes.c_ubyte * len(src_bytes)).from_buffer_copy(src_bytes)
        py_src = memoryview(src_bytes)
        for operation, parameter in operations:
            fn = engine.functions[operation]
            dll_dst = (ctypes.c_ubyte * len(src_bytes))()
            py_dst = bytearray(len(src_bytes))

            # Warm both paths; correctness is checked before measurement.
            fn(src, dll_dst, width, height, parameter)
            python_process(operation, py_src, py_dst, width, height, parameter)
            if bytes(dll_dst) != py_dst:
                raise RuntimeError(f"output mismatch: {operation} {width}x{height}")

            samples = {"dll": [], "python": []}
            for repeat in range(args.repeats):
                order = (("dll", "python") if repeat % 2 == 0 else ("python", "dll"))
                for method in order:
                    start = perf_counter_ns()
                    if method == "dll":
                        status = fn(src, dll_dst, width, height, parameter)
                        if status:
                            raise RuntimeError("DLL rejected benchmark input")
                    else:
                        python_process(operation, py_src, py_dst, width, height, parameter)
                    samples[method].append(perf_counter_ns() - start)

            dll_ms = statistics.median(samples["dll"]) / 1e6
            py_ms = statistics.median(samples["python"]) / 1e6
            results.append({
                "width": width, "height": height, "pixels": pixels,
                "operation": operation, "parameter": parameter,
                "dll_median_ms": round(dll_ms, 4),
                "python_median_ms": round(py_ms, 4),
                "python_over_dll_speedup": round(py_ms / dll_ms, 2),
                "dll_samples_ns": samples["dll"],
                "python_samples_ns": samples["python"],
                "outputs_identical": True,
            })
            print(f"{operation:10s} {width:4d}x{height:<4d} DLL {dll_ms:9.3f} ms | Python {py_ms:9.3f} ms | {py_ms / dll_ms:8.1f}x", flush=True)

    report = {
        "title": "PixelLab MASM vs pure-Python pixel loop benchmark",
        "environment": {
            "os": platform.platform(), "python": platform.python_version(),
            "processor": platform.processor(), "repeats": args.repeats,
            "warmups_per_method": 1,
            "timing_scope": "core processing only; excludes input generation, buffer allocation, decoding, and UI",
            "input": "deterministic synthetic RGBA8 buffer; same bytes for both implementations",
            "python_method": "direct Python byte-index loops; no NumPy/Pillow acceleration",
        },
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    csv_path = args.output.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "width", "height", "pixels", "operation", "parameter",
            "dll_median_ms", "python_median_ms", "python_over_dll_speedup", "outputs_identical",
        ])
        writer.writeheader()
        writer.writerows({key: row[key] for key in writer.fieldnames} for row in results)
    print(f"Saved {args.output}")
    print(f"Saved {csv_path}")


if __name__ == "__main__":
    main()
