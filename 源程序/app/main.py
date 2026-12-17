import argparse
import json
from pathlib import Path
import sys
import traceback

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from app.image_engine import ImageEngine
from app.ui import MainWindow


def main():
    parser = argparse.ArgumentParser(description="PixelLab — x86-64 MASM 图像实验室")
    parser.add_argument("image", nargs="?", help="可选：启动时打开的图片")
    parser.add_argument("--self-test", metavar="JSON", help="实际运行内置集成验证并写入结果后退出")
    parser.add_argument("--screenshot", metavar="PNG", help="自检结束时保存真实界面截图")
    args = parser.parse_args()
    application = QApplication(sys.argv[:1])
    application.setApplicationName("PixelLab")
    application.setOrganizationName("PixelLab Course Project")
    try:
        window = MainWindow(ImageEngine())
        if args.image:
            window.load_path(args.image)
    except (RuntimeError, ValueError, OSError) as exc:
        if args.self_test:
            Path(args.self_test).write_text(json.dumps({"passed": False, "error": str(exc)}, ensure_ascii=False), encoding="utf-8")
        else:
            QMessageBox.critical(None, "PixelLab 启动失败", str(exc))
        return 1
    window.show()
    if args.self_test:
        def verify():
            try:
                from app.verification import verify_application
                result = verify_application(window)
                if args.image:
                    window.load_path(args.image)
                    window.operation_buttons["mosaic"].click()
                application.processEvents()
                if args.screenshot:
                    if not window.grab().save(args.screenshot):
                        raise RuntimeError("截图写入失败")
                result.update(passed=True, frozen=bool(getattr(sys, "frozen", False)), dll=str(window.engine.dll_path))
                code = 0
            except Exception:
                result = {"passed": False, "traceback": traceback.format_exc()}
                code = 1
            Path(args.self_test).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            application.exit(code)
        QTimer.singleShot(200, verify)
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
