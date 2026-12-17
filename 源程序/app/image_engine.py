"""编解码、缓冲区验证、ctypes 边界；八种核心计算全部交给 MASM。"""
import ctypes
from dataclasses import dataclass
from pathlib import Path
import struct
import sys
from time import perf_counter_ns
import warnings

from PIL import Image, UnidentifiedImageError

MAX_PIXELS = 25_000_000
OPERATIONS = {
    "invert": ("反色", None), "grayscale": ("灰度化", None),
    "brightness": ("亮度调整", (-255, 255, 0)),
    "threshold": ("二值化", (0, 255, 128)),
    "flip_horizontal": ("水平翻转", None), "rotate90": ("顺时针 90°", None),
    "mosaic": ("马赛克", (2, 64, 8)), "blur3x3": ("均值模糊", None),
}


@dataclass(frozen=True)
class ImageData:
    width: int
    height: int
    rgba: bytes

    def __post_init__(self):
        if type(self.width) is not int or type(self.height) is not int or self.width <= 0 or self.height <= 0:
            raise ValueError("图片宽高必须为正整数。")
        if self.width * self.height > MAX_PIXELS:
            raise ValueError("图片超过 2500 万像素，请先缩小图片。")
        if not isinstance(self.rgba, bytes) or len(self.rgba) != self.width * self.height * 4:
            raise ValueError("RGBA 缓冲区长度与图片尺寸不一致。")


@dataclass(frozen=True)
class ProcessResult:
    image: ImageData
    elapsed_ms: float
    operation: str
    parameter: int


def load_image(path):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise ValueError("图片超过 2500 万像素，请先缩小图片。")
                # 格式转换仅完成解码后的 RGBA 规范化，不实施核心处理。
                rgba = image.convert("RGBA")
                return ImageData(rgba.width, rgba.height, rgba.tobytes())
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError) as exc:
        raise ValueError("无法读取图片，请选择有效的 PNG、JPEG 或 BMP 文件。") from exc


def save_image(image, path):
    path = Path(path)
    extension = path.suffix.lower()
    formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".bmp": "BMP"}
    if extension not in formats:
        raise ValueError("导出扩展名必须为 .png、.jpg、.jpeg 或 .bmp。")
    pil = Image.frombytes("RGBA", (image.width, image.height), image.rgba)
    if extension in (".jpg", ".jpeg", ".bmp"):
        # JPEG/BMP 使用 RGB；透明像素的 RGB 值保留，Alpha 被去除。
        pil = pil.convert("RGB")
    pil.save(path, format=formats[extension], **({"quality": 95} if extension in (".jpg", ".jpeg") else {}))


class ImageEngine:
    def __init__(self, dll_path=None):
        if sys.platform != "win32" or struct.calcsize("P") != 8:
            raise RuntimeError("PixelLab 需要 Windows 和 64 位 Python。")
        if dll_path is None:
            dll_path = (Path(sys._MEIPASS) / "pixellab.dll" if getattr(sys, "frozen", False)
                        else Path(__file__).resolve().parents[1] / "build/pixellab.dll")
        self.dll_path = Path(dll_path).resolve()
        try:
            self.dll = ctypes.CDLL(str(self.dll_path))
            self.functions = {}
            for name in OPERATIONS:
                fn = getattr(self.dll, "pl_" + name)
                fn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32]
                fn.restype = ctypes.c_int32
                self.functions[name] = fn
        except (OSError, AttributeError) as exc:
            raise RuntimeError("无法加载 x64 MASM 核心，请先运行 scripts\\build_dll.bat，或重新解压完整程序目录。") from exc

    def process(self, original, operation, parameter=None):
        if not isinstance(original, ImageData):
            raise ValueError("请先导入有效图片。")
        if operation not in OPERATIONS:
            raise ValueError("未知图像处理算法。")
        limits = OPERATIONS[operation][1]
        if parameter is None:
            parameter = limits[2] if limits else 0
        if type(parameter) is not int or (limits and not limits[0] <= parameter <= limits[1]):
            raise ValueError("算法参数超出允许范围。")
        if not limits:
            parameter = 0
        n = len(original.rgba)
        source = (ctypes.c_ubyte * n).from_buffer_copy(original.rgba)
        target = (ctypes.c_ubyte * n)()
        # 仅计 DLL 调用，不把分配、编解码、缩略图绘制计入算法耗时。
        start = perf_counter_ns()
        status = self.functions[operation](source, target, original.width, original.height, parameter)
        elapsed = (perf_counter_ns() - start) / 1_000_000
        if status != 0:
            raise RuntimeError("汇编算法拒绝了输入参数。")
        width, height = ((original.height, original.width) if operation == "rotate90"
                         else (original.width, original.height))
        return ProcessResult(ImageData(width, height, bytes(target)), elapsed, operation, parameter)
