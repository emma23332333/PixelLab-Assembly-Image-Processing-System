# PixelLab —— 图像处理系统

## 直接运行

进入 `可执行程序`，双击 **PixelLab.exe**。必须保留旁边完整的 `_internal` 文件夹

1. 点击“打开图片”，支持 PNG、JPG/JPEG、BMP。
2. 下方选择算法；亮度、二值化和马赛克会出现滑块。
3. 拖动后松开更新；键盘调整有 120ms 防抖。状态栏显示实际 DLL 调用耗时。
4. 每次操作都以原图为输入。恢复原图会重置选中项和参数。
5. 导出保存当前结果的完整分辨率，旋转后宽高正确交换。PNG 保留 Alpha；JPEG/BMP 转 RGB、去除透明度，JPEG 有损。

快捷键：Ctrl+O 打开，Ctrl+Shift+S 导出。未导入时禁用处理、恢复和导出；取消选择不改变状态。双击空白预览区也可打开图片。

## 从源码构建

需要 Windows 10/11 x64、64 位 Python 3.9～3.12（本机验证 3.9.13，固定 PySide6 版本要求 Python < 3.13）以及带“使用 C++ 的桌面开发”组件的 Visual Studio 2022 / Build Tools。工具目录由 vswhere 检测，build_dll.bat 自动初始化 vcvars64。

在项目根目录执行：

```bat
scripts\setup.bat
scripts\build_dll.bat
scripts\run.bat
```

`setup.bat` 只向项目 `.venv` 安装依赖。不要使用本机默认的 `py` 启动器（此次环境默认指向 Python 2.7）。其他机器可显式用所装 64 位 Python 的绝对路径创建 `.venv`。主依赖固定在 requirements.txt，完整实际依赖在 requirements-lock.txt；可用 `.venv\Scripts\python.exe -m pip install -r requirements-lock.txt` 精确复现。

## 算法规则

- 反色：RGB 与 00FFFFFFh 异或，保留 A。
- 灰度：`(77R + 150G + 29B) >> 8`。
- 亮度：RGB 加 -255～255 的有符号增量，再限制到 0～255。
- 二值化：灰度 ≥ 阈值输出白，否则黑；阈值 0～255，默认 128。
- 水平翻转：`(x,y) → (width-1-x,y)`。
- 顺时针 90°：`(x,y) → (height-1-y,x)`，输出宽高交换。
- 马赛克：2～64 边长，默认 8，RGB 块内均值向下取整，边缘使用实际块面积，各像素 A 独立保留。
- 均值模糊：固定 3×3，RGB 整数均值，最外层和不足 3×3 的图片保持原值。

统一连续 RGBA8，源图不变、目标独立分配。接口、原生调用者责任与栈约定见 docs/interface.md；代表性代码与知识点见 docs/assembly-notes.md。应用限制 2500 万像素；采用同步计算，避免课程范围之外的并发架构。

