# 汇编知识与答辩讲解

## 1. 数据布局与接口

每像素 RGBA 四字节，偏移 `(y*width+x)*4`，行优先、无额外行填充。x86 小端下，DWORD 中 R 位于最低字节，A 位于最高字节。用 DWORD 一次搬运可同步移动透明通道。

统一五参数函数：`int32 op(src,dst,uint32 width,uint32 height,int32 param)`。RCX/RDX/R8D/R9D 依次传源、目标、宽、高；返回值 EAX。调用方预留 32 字节 shadow space。入口处返回地址占 8 字节，因此第五参数位于 `[rsp+40]`。

使用 32 位寄存器写入会清零对应 64 位寄存器高半部。宽高先零扩展，再做 64 位乘法/寻址。像素通道用 MOVZX，亮度量为 int32，有符号范围比较。Python 已限制 2500 万像素并校验完整缓冲区长度。

## 2. 色彩调整

反色：`mov eax,[rcx]` / `xor eax,00ffffffh` / `mov [rdx],eax`，只改变低三字节，Alpha 不变。循环 RCX/RDX 每次加 4，R10 减 1。

灰度：先 MOVZX 读取各字节，用 IMUL 乘以 77、150、29，累加后 SHR 8。最大和 65280，不会溢出 EAX。将同一 AL 写入 RGB，再从源拷贝 A。

亮度：先扩展通道再加 R11D 的有符号 delta，中间范围 -255～510。在 32 位中用 CMP/JGE/JLE 将结果饱和到 0～255，避免直接在 AL 上加法造成回绕。

二值化：复用灰度公式，CMP 灰度和阈值，用 JB 区分黑白，等于阈值时为白色。阈值范围检查使用无符号 JA，负数会被当作大无符号数拒绝。

## 3. 几何变换

水平翻转：每行源指针从 `row_start+width*4-4` 开始减 4；目标指针顺序加 4。内循环遍历一行，外循环遍历高度，不交换源图。

顺时针旋转。旧版在 tests/baseline/geometry_ops.asm 内逐点计算 (x*H+H-1-y)*4。中间版 tests/stride_only/geometry_ops.asm 只把乘法替换成地址递增。新版 asm/geometry_ops.asm 将源图分为最多 8 列宽的竖条。对每个条带，RDI 指向对应首个目标行的基址，RCX 是当前源行的条带起点。R10 从 H−1 递减到 0，RDX 从 RDI+R10×4 开始写。R11 固定为目标行距 4H。

    mov eax, DWORD PTR [rcx+r8*4]
    mov DWORD PTR [rdx], eax
    add rdx, r11

R8D 是条内列号，R9D 是本条实际宽度。源图换行时 RCX 加 R12（4W）。条带处理结束后如有剩余，RSI 加 32、RDI 加 8×R11。整条和剩余列使用同一段代码。仅改步长的中间版没有稳定提速，分条后本机五组加速比为 2.50～3.97 倍。

## 4. 邻域与块处理

马赛克：外层按块边长步进，先取 `min(left+block,width)` 和 `min(top+block,height)`。第一遍遍历块内源像素，累加 RGB；除数为实际宽×高。第二遍用平均 RGB 填充，但每个 A 都来自相同坐标的源。64 位累加器即使面对最大合法 64×64 全白块也安全。

均值模糊。先复制整张原图，边界、透明度及宽高小于 3 的图都保留原值。RSI 扫描窗口顶行，RBX 为源行距，RDI 扫描目标中心行。每轮新读同列上、中、下三点 RGB，分通道累计到 R14D、R15D、EBP。前两列只准备数据。此后把左列 (R8D/R9D/R10D)、中列 (R11D/R12D/R13D)、新列分别相加，一次除以 9。扫描到 j 列时，结果中心是 j−1，故写 [rdi-4]、[rdi-3]、[rdi-2]。保留中、右两列和进入下一轮。每行重新建立窗口，不借用上一行的列和。

模糊中 32 位 DIV 用 EDX:EAX，最大九点和 2295。马赛克的 64 位 DIV 用 RDX:RAX。两者都先把目标地址保存至 RDI，并在除法前用 XOR EDX,EDX 清高半部。各列必须先保留完整整数和，不能对每列先除 3。

## 5. 栈和寄存器

色彩操作和水平翻转仅用易失通用寄存器，不调用子程序。最终旋转保存 RSI、RDI、R12、R13、R14，退出逆序恢复。滤镜保存 RBX/RBP/RSI/RDI/R12～R15，退出逆序恢复。所有涉及栈帧的函数用 PROC FRAME、.pushreg、.allocstack、.endprolog 生成 Windows 展开元数据。

马赛克 PUSH 8 个寄存器共 64 字节，再分配 88 字节，所以第五参数位于当前 `[rsp+40+64+88] = [rsp+192]`。入口 RSP 模 16 为 8，调整后为 0。模糊分配 24 字节也满足对齐。没有使用 XMM 寄存器。

原生 ABI 探针在调用前为八个非易失通用寄存器写入 64 位哨兵，调用后比较；测试正常路径和错误返回路径。页保护测试使用只读源页和前后 PAGE_NOACCESS，检查越界读写和源图写入。它们是测试工具，不进入正式计算后端。

## 6. 计时与讲解边界

perf_counter_ns 在 DLL 调用前后采样，界面显示真实毫秒。它包含 ctypes 调用开销，不包含分配、编解码、显示；不能将单次数字解释为严格基准测试。课程目标是正确、易读的基础指令实现，不声称比成熟图像库更快。

原生函数不能得知裸指针的分配长度。调用方负责独立缓冲区、有效尺寸和足够空间；不要在答辩中声称 DLL 可以防御任意无效地址。

参考：[Microsoft x64 ABI](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention)、[PyInstaller runtime](https://pyinstaller.org/en/stable/runtime-information.html)。
