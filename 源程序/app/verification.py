"""发布包内置自检：固定已知像素验证 DLL 和真实窗口控件，不替代核心算法。"""
from pathlib import Path
import tempfile

from PIL import Image
from PySide6.QtWidgets import QApplication

from app.image_engine import ImageData, load_image


def verify_application(window):
    checks = []
    pixels = [(255, 0, 0, 0), (0, 255, 0, 51), (0, 0, 255, 102),
              (255, 255, 0, 153), (0, 255, 255, 204), (255, 0, 255, 255)]
    source = bytes(c for p in pixels for c in p)
    # 3×2 测试图的期望值预先手工列出；不调用任何库的图像处理算法。
    expected = {
        "invert": [(0, 255, 255), (255, 0, 255), (255, 255, 0), (0, 0, 255), (255, 0, 0), (0, 255, 0)],
        "grayscale": [(76,) * 3, (149,) * 3, (28,) * 3, (226,) * 3, (178,) * 3, (105,) * 3],
        "brightness": [p[:3] for p in pixels],
        "threshold": [(0,) * 3, (255,) * 3, (0,) * 3, (255,) * 3, (255,) * 3, (0,) * 3],
        "mosaic": [(127,) * 3] * 6,
    }
    timings = {}
    with tempfile.TemporaryDirectory(prefix="PixelLab-selftest-") as directory:
        folder = Path(directory)
        original_path = folder / "透明测试.png"
        Image.frombytes("RGBA", (3, 2), source).save(original_path)
        window.load_path(original_path)
        assert window.original.rgba == source
        checks.append("PNG 导入与原图显示")
        for operation, button in window.operation_buttons.items():
            button.click()
            assert window.current_operation == operation
            if operation in expected:
                wanted = bytes(c for i, rgb in enumerate(expected[operation]) for c in (*rgb, pixels[i][3]))
            elif operation == "flip_horizontal":
                wanted = bytes(c for i in (2, 1, 0, 5, 4, 3) for c in pixels[i])
            elif operation == "rotate90":
                wanted = bytes(c for i in (3, 0, 4, 1, 5, 2) for c in pixels[i])
            else:
                wanted = source  # 高为2，无内部像素，均值模糊保持原图
            assert window.result.rgba == wanted, operation
            assert (window.result.width, window.result.height) == ((2, 3) if operation == "rotate90" else (3, 2))
            assert window.original.rgba == source
            assert window.parameter_widget.isHidden() == (operation not in ("brightness", "threshold", "mosaic"))
            timings[operation] = window.time_status.text()
            checks.append(operation + " 按钮及像素")
        window.operation_buttons["brightness"].click()
        for value, rgb in ((-255, (0, 0, 0)), (255, (255, 255, 255)), (0, None)):
            window.slider.setValue(value)
            window.parameter_released()
            wanted = source if rgb is None else bytes(c for p in pixels for c in (*rgb, p[3]))
            assert window.result.rgba == wanted
        checks.append("重复亮度参数从原图计算")
        window.operation_buttons["threshold"].click()
        for value, expected_rgb in ((0, 255), (255, 0)):
            window.slider.setValue(value)
            window.parameter_released()
            assert window.result.rgba == bytes(c for p in pixels for c in (expected_rgb, expected_rgb, expected_rgb, p[3]))
        checks.append("阈值端点正确传入 DLL")
        window.operation_buttons["mosaic"].click()
        window.slider.setValue(64)
        window.parameter_released()
        assert window.result.rgba == bytes(c for p in pixels for c in (127, 127, 127, p[3]))
        checks.append("马赛克超图像块大小")
        window.operation_buttons["rotate90"].click()
        for suffix in ("png", "jpg", "jpeg", "bmp"):
            path = folder / ("导出." + suffix)
            window.export_to(path)
            with Image.open(path) as exported:
                assert exported.size == (2, 3)
                if suffix == "png":
                    assert exported.convert("RGBA").tobytes() == window.result.rgba
                else:
                    assert exported.mode == "RGB"
            window.load_path(path)
            assert (window.original.width, window.original.height) == (2, 3)
            window.load_path(original_path)
            window.operation_buttons["rotate90"].click()
        checks.append("PNG/JPG/JPEG/BMP 全尺寸导出并重新导入，PNG 像素相等")
        bad_path = folder / "损坏.png"
        bad_path.write_bytes(b"not an image")
        old_original, old_result = window.original, window.result
        try:
            window.load_path(bad_path)
        except ValueError:
            pass
        else:
            raise AssertionError("损坏图片未被拒绝")
        assert window.original is old_original and window.result is old_result
        checks.append("解码失败保持当前状态")
        window.restore_button.click()
        assert window.result is window.original
        assert window.current_operation is None
        assert not any(button.isChecked() for button in window.operation_buttons.values())
        assert window.parameters == {"brightness": 0, "threshold": 128, "mosaic": 8}
        checks.append("恢复原图并重置交互")
        center = bytes([0, 0, 0, 10] * 4 + [255, 255, 255, 128] + [0, 0, 0, 10] * 4)
        blurred = window.engine.process(ImageData(3, 3, center), "blur3x3").image.rgba
        assert blurred == center[:16] + bytes([28, 28, 28, 128]) + center[20:]
        checks.append("3×3 模糊内部均值与边界")
        QApplication.processEvents()
    return {"checks": checks, "timings": timings}
