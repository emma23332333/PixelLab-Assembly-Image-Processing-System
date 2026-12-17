# Python / MASM 接口约定

统一签名：`int32 op(const uint8* src, uint8* dst, uint32 width, uint32 height, int32 param)`。
八个导出函数为 `pl_invert`、`pl_grayscale`、`pl_brightness`、`pl_threshold`、`pl_flip_horizontal`、`pl_rotate90`、`pl_mosaic`、`pl_blur3x3`。

- 返回 0 表示成功，1 表示空指针、零尺寸或算法参数无效。无参数算法忽略 param。
- RCX=src，RDX=dst，R8D=width，R9D=height；函数入口 `[rsp+40]` 是第五参数。函数保存寄存器或分配局部空间后，必须加上相应栈偏移。
- 调用方必须保证真实缓冲区大小至少为 width×height×4，两个缓冲区不重叠，尺寸在分配和寻址范围内。原生指针接口不能检查分配长度；正式应用由 Python 校验和分配，不接受任意外部地址。
- 正式应用限制为 2500 万像素，避免大图耗尽内存并控制同步计算等待；超过时提示用户先缩小图片，不隐式缩放。
- 旋转前后像素总数相同；目标宽=height，高=width，其余操作尺寸不变。
- 参数：brightness ∈ [-255,255]；threshold ∈ [0,255]；mosaic ∈ [2,64]。
- 灰度向下取整；均值使用无符号整数除法向下取整。马赛克各像素保留各自 Alpha，不对 Alpha 求平均。
- 3×3 模糊先复制边界，仅计算内部；宽或高小于 3 时整图不变。
- 源文件为 UTF-8 无 BOM，中文只在分号注释后；使用本机 ml64 实际验证兼容性。

官方依据：[Microsoft x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention)。
