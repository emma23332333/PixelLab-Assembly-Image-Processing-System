"""单窗口图像工作台；本模块不实现任何核心像素算法。"""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QRectF, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QImage, QPainter, QFont, QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSlider, QSplitter,
    QStatusBar, QVBoxLayout, QWidget,
)

from app.image_engine import OPERATIONS, load_image, save_image

STYLE = """
QMainWindow, QWidget#root { background: #10151d; color: #edf2f7; }
QWidget { font-family: 'Microsoft YaHei UI'; font-size: 12px; color: #dce4ee; }
QFrame#toolbar { border-bottom: 1px solid #293241; }
QLabel#brand { font-size: 23px; font-weight: 700; letter-spacing: 1px; color: #f5f8fc; }
QLabel#mark { color: #71dcc6; font-size: 27px; font-weight: 700; }
QLabel#muted { color: #8f9eaf; font-size: 11px; }
QLabel#panelTitle { font-weight: 600; font-size: 13px; }
QPushButton { background: #202936; border: 1px solid #354154; border-radius: 5px;
              padding: 8px 15px; color: #dce4ee; }
QPushButton:hover { background: #2a3748; border-color: #5c718b; }
QPushButton:pressed { background: #152e30; }
QPushButton:checked { background: #143d39; border-color: #6dd9c1; color: #a1efdd; }
QPushButton:disabled { background: #19212c; color: #596675; border-color: #273140; }
QPushButton#primary { background: #79dfc6; color: #112b29; border: 1px solid #79dfc6; font-weight: 600; }
QPushButton#primary:hover { background: #9cebd9; }
QFrame#controls { background: #161d27; border-top: 1px solid #293241; }
QFrame#divider { background: #303b4b; max-width: 1px; }
QSlider::groove:horizontal { background: #344152; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #79dfc6; border-radius: 2px; }
QSlider::handle:horizontal { background: #b1f4e1; width: 14px; margin: -5px 0; border-radius: 7px; }
QStatusBar { background: #10151d; border-top: 1px solid #293241; color: #92a1b2; }
QStatusBar::item { border: none; }
QSplitter::handle { background: #10151d; width: 12px; }
QToolTip { background: #273444; color: #edf2f7; border: 1px solid #4e637d; padding: 5px; }
"""


class ImagePreview(QWidget):
    open_requested = Signal()

    def __init__(self, empty_text, parent=None):
        super().__init__(parent)
        self.empty_text = empty_text
        self.image = QImage()
        self.setMinimumSize(160, 200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_image(self, image):
        self.image = (QImage(image.rgba, image.width, image.height, image.width * 4,
                             QImage.Format_RGBA8888).copy() if image else QImage())
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        bounds = self.rect().adjusted(1, 1, -1, -1)
        painter.setPen(QColor("#2b3544"))
        painter.setBrush(QColor("#141b24"))
        painter.drawRoundedRect(bounds, 7, 7)
        if self.image.isNull():
            painter.setPen(QColor("#435467"))
            painter.setFont(QFont("Segoe UI", 38))
            painter.drawText(self.rect().adjusted(0, -30, 0, -30), Qt.AlignCenter, "▧")
            painter.setFont(QFont("Microsoft YaHei UI", 11))
            painter.setPen(QColor("#9ba9ba"))
            painter.drawText(self.rect().adjusted(0, 70, 0, 70), Qt.AlignCenter, self.empty_text)
            return
        area = self.rect().adjusted(18, 18, -18, -18)
        scaled = self.image.size().scaled(area.size(), Qt.KeepAspectRatio)
        target = QRectF(area.center().x() - scaled.width() / 2, area.center().y() - scaled.height() / 2,
                        scaled.width(), scaled.height())
        painter.save()
        painter.setClipRect(target)
        tile = 12
        for y in range(int(target.top()), int(target.bottom()) + tile, tile):
            for x in range(int(target.left()), int(target.right()) + tile, tile):
                shade = "#303b49" if ((x - int(target.left())) // tile + (y - int(target.top())) // tile) % 2 else "#242e3b"
                painter.fillRect(x, y, tile, tile, QColor(shade))
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(target, self.image)
        painter.restore()

    def mouseDoubleClickEvent(self, event):
        if self.image.isNull():
            self.open_requested.emit()


class MainWindow(QMainWindow):
    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.original = None
        self.result = None
        self.current_operation = None
        self.source_path = None
        self.parameters = {name: spec[1][2] for name, spec in OPERATIONS.items() if spec[1]}
        self.setWindowTitle("PixelLab — 汇编图像实验室")
        self.resize(1240, 820)
        self.setMinimumSize(1000, 660)
        self.setStyleSheet(STYLE)
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QFrame(objectName="toolbar")
        top = QHBoxLayout(toolbar)
        top.setContentsMargins(24, 17, 24, 17)
        top.setSpacing(12)
        top.addWidget(QLabel("▦", objectName="mark"))
        top.addWidget(QLabel("PixelLab", objectName="brand"))
        top.addWidget(QLabel("汇编图像实验室", objectName="muted"))
        top.addStretch()
        self.open_button = QPushButton("打开图片", objectName="primary")
        self.restore_button = QPushButton("恢复原图")
        self.export_button = QPushButton("导出图片")
        self.open_button.clicked.connect(self.open_dialog)
        self.restore_button.clicked.connect(self.restore_original)
        self.export_button.clicked.connect(self.export_dialog)
        for button in (self.open_button, self.restore_button, self.export_button):
            top.addWidget(button)
        layout.addWidget(toolbar)

        stage = QWidget()
        stage_layout = QVBoxLayout(stage)
        stage_layout.setContentsMargins(24, 18, 24, 20)
        stage_layout.setSpacing(14)
        self.file_label = QLabel("打开一张图片，开始探索像素与指令", objectName="muted")
        stage_layout.addWidget(self.file_label)
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(16)
        self.original_preview, self.original_size_label = self.make_panel(splitter, "原始图像", "双击此处或点击「打开图片」")
        self.result_preview, self.result_size_label = self.make_panel(splitter, "处理结果", "选择下方算法，查看处理结果")
        self.original_preview.open_requested.connect(self.open_dialog)
        self.result_preview.open_requested.connect(self.open_dialog)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([600, 600])
        stage_layout.addWidget(splitter, 1)
        stage_layout.addWidget(QLabel("每次处理均基于原图  /  导出完整分辨率图像", objectName="muted"))
        layout.addWidget(stage, 1)

        controls = QFrame(objectName="controls")
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(24, 16, 24, 16)
        controls_layout.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(20)
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self.operation_buttons = {}
        groups = [("色彩调整", ("invert", "grayscale", "brightness", "threshold")),
                  ("几何变换", ("flip_horizontal", "rotate90")),
                  ("图像滤镜", ("mosaic", "blur3x3"))]
        for index, (title, names) in enumerate(groups):
            if index:
                row.addWidget(QFrame(objectName="divider"))
            group_layout = QVBoxLayout()
            group_layout.setSpacing(8)
            group_layout.addWidget(QLabel(title, objectName="muted"))
            buttons = QHBoxLayout()
            buttons.setSpacing(6)
            for name in names:
                button = QPushButton(OPERATIONS[name][0])
                button.setCheckable(True)
                button.setToolTip("使用原始图像执行" + OPERATIONS[name][0])
                button.clicked.connect(lambda checked=False, op=name: self.select_operation(op))
                self.button_group.addButton(button)
                self.operation_buttons[name] = button
                buttons.addWidget(button)
            group_layout.addLayout(buttons)
            row.addLayout(group_layout)
        row.addStretch()
        controls_layout.addLayout(row)
        self.parameter_widget = QWidget()
        parameter_row = QHBoxLayout(self.parameter_widget)
        parameter_row.setContentsMargins(0, 6, 0, 0)
        self.parameter_label = QLabel()
        self.parameter_label.setMinimumWidth(80)
        parameter_row.addWidget(self.parameter_label)
        self.parameter_min = QLabel(objectName="muted")
        parameter_row.addWidget(self.parameter_min)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimumWidth(220)
        self.slider.setMaximumWidth(520)
        parameter_row.addWidget(self.slider, 1)
        self.parameter_max = QLabel(objectName="muted")
        parameter_row.addWidget(self.parameter_max)
        self.parameter_value = QLabel()
        self.parameter_value.setMinimumWidth(60)
        parameter_row.addWidget(self.parameter_value)
        parameter_row.addWidget(QLabel("松开滑块更新预览", objectName="muted"))
        parameter_row.addStretch()
        controls_layout.addWidget(self.parameter_widget)
        layout.addWidget(controls)

        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(120)
        self.debounce.timeout.connect(self.apply_operation)
        self.slider.valueChanged.connect(self.parameter_changed)
        self.slider.sliderReleased.connect(self.parameter_released)
        status = QStatusBar()
        status.setSizeGripEnabled(True)
        status.setContentsMargins(16, 3, 16, 3)
        self.setStatusBar(status)
        self.dimensions_status = QLabel("未导入图片")
        self.algorithm_status = QLabel("算法：—")
        self.time_status = QLabel("耗时：—")
        for label in (self.dimensions_status, self.algorithm_status, self.time_status):
            label.setContentsMargins(8, 0, 16, 0)
            status.addWidget(label)
        status.addPermanentWidget(QLabel("●  x86-64 MASM", styleSheet="color: #79dfc6; padding: 6px 10px;"))
        for title, shortcut, callback in (("打开", QKeySequence.Open, self.open_dialog),
                                          ("导出", QKeySequence.SaveAs, self.export_dialog)):
            action = QAction(title, self)
            action.setShortcut(shortcut)
            action.triggered.connect(callback)
            self.addAction(action)
        self.set_loaded(False)
        self.parameter_widget.hide()

    @staticmethod
    def make_panel(splitter, title, empty_text):
        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(QLabel(title, objectName="panelTitle"))
        header.addStretch()
        size_label = QLabel("—", objectName="muted")
        header.addWidget(size_label)
        panel_layout.addLayout(header)
        preview = ImagePreview(empty_text)
        panel_layout.addWidget(preview, 1)
        splitter.addWidget(panel)
        return preview, size_label

    def set_loaded(self, loaded):
        self.restore_button.setEnabled(loaded)
        self.export_button.setEnabled(loaded)
        for button in self.operation_buttons.values():
            button.setEnabled(loaded)

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开图片", "", "图片 (*.png *.jpg *.jpeg *.bmp)")
        if not path:
            return
        try:
            self.load_path(path)
        except (ValueError, OSError, MemoryError) as exc:
            QMessageBox.warning(self, "无法打开图片", str(exc))

    def load_path(self, path):
        image = load_image(path)  # 解码成功后才提交状态，失败/取消保留当前图片
        self.original = image
        self.source_path = Path(path)
        self.file_label.setText(self.source_path.name)
        self.file_label.setToolTip(str(self.source_path))
        self.original_preview.set_image(image)
        self.original_size_label.setText(f"{image.width} × {image.height}  ·  RGBA")
        self.set_loaded(True)
        self.restore_original()

    def restore_original(self):
        if self.original is None:
            return
        self.debounce.stop()
        self.current_operation = None
        self.parameters = {name: spec[1][2] for name, spec in OPERATIONS.items() if spec[1]}
        self.button_group.setExclusive(False)
        for button in self.operation_buttons.values():
            button.setChecked(False)
        self.button_group.setExclusive(True)
        self.parameter_widget.hide()
        self.result = self.original
        self.display_result("原图", None)

    def select_operation(self, operation):
        if self.original is None:
            return
        self.debounce.stop()
        self.current_operation = operation
        self.operation_buttons[operation].setChecked(True)
        limits = OPERATIONS[operation][1]
        self.parameter_widget.setVisible(limits is not None)
        if limits:
            with QSignalBlocker(self.slider):
                self.slider.setRange(limits[0], limits[1])
                self.slider.setValue(self.parameters[operation])
            self.parameter_min.setText(str(limits[0]))
            self.parameter_max.setText(str(limits[1]))
            self.parameter_label.setText({"brightness": "亮度增量", "threshold": "灰度阈值", "mosaic": "像素块边长"}[operation])
            self.parameter_value.setText(str(self.slider.value()) + (" px" if operation == "mosaic" else ""))
        self.apply_operation()

    def parameter_changed(self, value):
        if self.current_operation not in self.parameters:
            return
        self.parameters[self.current_operation] = value
        self.parameter_value.setText(str(value) + (" px" if self.current_operation == "mosaic" else ""))
        if not self.slider.isSliderDown():
            self.debounce.start()

    def parameter_released(self):
        self.debounce.stop()
        self.apply_operation()

    def apply_operation(self):
        if self.original is None or self.current_operation is None:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            operation = self.current_operation
            processed = self.engine.process(self.original, operation, self.parameters.get(operation))
            self.result = processed.image
            self.display_result(OPERATIONS[operation][0], processed.elapsed_ms)
        except (ValueError, RuntimeError, MemoryError) as exc:
            QMessageBox.warning(self, "处理失败", str(exc))
        finally:
            QApplication.restoreOverrideCursor()

    def display_result(self, name, elapsed):
        self.result_preview.set_image(self.result)
        self.result_size_label.setText(f"{self.result.width} × {self.result.height}  ·  RGBA")
        self.dimensions_status.setText(f"{self.original.width} × {self.original.height} → {self.result.width} × {self.result.height}")
        self.algorithm_status.setText("算法：" + name)
        self.time_status.setText("耗时：—" if elapsed is None else f"耗时：{elapsed:.3f} ms")

    def export_dialog(self):
        if self.result is None:
            return
        default_name = self.source_path.stem + "_PixelLab.png"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "导出处理结果", str(self.source_path.with_name(default_name)),
            "PNG (*.png);;JPEG (*.jpg *.jpeg);;BMP (*.bmp)")
        if not path:
            return
        if not Path(path).suffix:
            path += ".jpg" if selected_filter.startswith("JPEG") else ".bmp" if selected_filter.startswith("BMP") else ".png"
        try:
            self.export_to(path)
            self.statusBar().showMessage("已导出：" + str(path), 5000)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "导出失败", str(exc))

    def export_to(self, path):
        if self.result is None:
            raise ValueError("请先导入图片。")
        save_image(self.result, path)
