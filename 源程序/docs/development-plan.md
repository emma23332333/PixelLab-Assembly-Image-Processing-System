# 开发计划

1. 检查 Windows x64 / Python / Visual Studio；先反色 DLL + ctypes + 最小 PyInstaller 验证。
2. 顺序开发八种 MASM 算法，每项与 Python 参考实现逐像素比较。
3. 构建单窗口 PySide6 界面：双图、功能分组、动态参数、真实计时、导入恢复导出。
4. 验证边界、源缓冲区不变、目标哨兵、ABI、GUI 和文件往返；记录缺陷与修复。
5. onedir 打包，复制到源码外运行；整理截图、Word、答辩流程、占位符提交压缩包。

验收以实际运行结果为准。缺少独立干净 Windows 机器时，明确标为未验证。
