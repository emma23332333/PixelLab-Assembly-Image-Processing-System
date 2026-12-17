; UTF-8 without BOM. Chinese text occurs only after ';' (MASM comments).
option casemap:none
.code

; int pl_invert(src, dst, uint32 width, uint32 height, int32 unused)
; RCX=源 RGBA, RDX=目标 RGBA, R8D=宽, R9D=高。
; 返回 EAX=0 成功，1 参数无效；调用方保证缓冲区大小和不重叠。
; R10=剩余像素数, EAX=当前完整像素；仅使用易失寄存器。
pl_invert PROC
    test rcx, rcx
    jz inv_bad
    test rdx, rdx
    jz inv_bad
    test r8d, r8d
    jz inv_bad
    test r9d, r9d
    jz inv_bad
    mov r8d, r8d
    mov r9d, r9d
    mov r10, r8
    imul r10, r9
inv_loop:
    mov eax, DWORD PTR [rcx]
    xor eax, 00ffffffh       ; 只反转 RGB，最高字节 Alpha 保持不变
    mov DWORD PTR [rdx], eax
    add rcx, 4
    add rdx, 4
    dec r10
    jnz inv_loop
    xor eax, eax
    ret
inv_bad:
    mov eax, 1
    ret
pl_invert ENDP

; int pl_grayscale(src, dst, width, height, unused)
; 参数/返回同 pl_invert；R10=计数，EAX=加权和，R8D/R9D=乘积。
; 最大加权和 255*256=65280，32 位足够；无非易失寄存器。
pl_grayscale PROC
    test rcx, rcx
    jz gray_bad
    test rdx, rdx
    jz gray_bad
    test r8d, r8d
    jz gray_bad
    test r9d, r9d
    jz gray_bad
    mov r8d, r8d
    mov r9d, r9d
    mov r10, r8
    imul r10, r9
gray_loop:
    movzx eax, BYTE PTR [rcx]
    imul eax, eax, 77
    movzx r8d, BYTE PTR [rcx+1]
    imul r8d, r8d, 150
    add eax, r8d
    movzx r9d, BYTE PTR [rcx+2]
    imul r9d, r9d, 29
    add eax, r9d
    shr eax, 8               ; Gray=(77R+150G+29B)>>8，向下取整
    mov BYTE PTR [rdx], al
    mov BYTE PTR [rdx+1], al
    mov BYTE PTR [rdx+2], al
    mov al, BYTE PTR [rcx+3]
    mov BYTE PTR [rdx+3], al
    add rcx, 4
    add rdx, 4
    dec r10
    jnz gray_loop
    xor eax, eax
    ret
gray_bad:
    mov eax, 1
    ret
pl_grayscale ENDP

; int pl_brightness(src,dst,width,height,int32 delta)
; RCX/RDX=源/目标，R8D/R9D=宽高，第五参数 [rsp+40]。
; R10=像素计数，R11D=有符号 delta，R8=通道索引，EAX=运算值。
; 先零扩展再有符号加法，范围 [-255,510]，不在 8 位内溢出。
pl_brightness PROC
    test rcx, rcx
    jz bright_bad
    test rdx, rdx
    jz bright_bad
    test r8d, r8d
    jz bright_bad
    test r9d, r9d
    jz bright_bad
    mov r11d, DWORD PTR [rsp+40]
    cmp r11d, -255
    jl bright_bad
    cmp r11d, 255
    jg bright_bad
    mov r8d, r8d
    mov r9d, r9d
    mov r10, r8
    imul r10, r9
bright_pixel:
    xor r8d, r8d
bright_channel:
    movzx eax, BYTE PTR [rcx+r8]
    add eax, r11d
    cmp eax, 0
    jge bright_upper
    xor eax, eax
bright_upper:
    cmp eax, 255
    jle bright_store
    mov eax, 255
bright_store:
    mov BYTE PTR [rdx+r8], al
    inc r8d
    cmp r8d, 3
    jb bright_channel
    mov al, BYTE PTR [rcx+3]
    mov BYTE PTR [rdx+3], al
    add rcx, 4
    add rdx, 4
    dec r10
    jnz bright_pixel
    xor eax, eax
    ret
bright_bad:
    mov eax, 1
    ret
pl_brightness ENDP

; int pl_threshold(src,dst,width,height,int32 threshold)
; 寄存器同灰度函数，R11D=阈值；无非易失寄存器，无栈修改。
; 灰度 >= threshold 输出白色，否则黑色；Alpha 原样复制。
pl_threshold PROC
    test rcx, rcx
    jz threshold_bad
    test rdx, rdx
    jz threshold_bad
    test r8d, r8d
    jz threshold_bad
    test r9d, r9d
    jz threshold_bad
    mov r11d, DWORD PTR [rsp+40]
    cmp r11d, 255           ; 无符号比较同时排除负数
    ja threshold_bad
    mov r8d, r8d
    mov r9d, r9d
    mov r10, r8
    imul r10, r9
threshold_loop:
    movzx eax, BYTE PTR [rcx]
    imul eax, eax, 77
    movzx r8d, BYTE PTR [rcx+1]
    imul r8d, r8d, 150
    add eax, r8d
    movzx r9d, BYTE PTR [rcx+2]
    imul r9d, r9d, 29
    add eax, r9d
    shr eax, 8
    cmp eax, r11d
    jb threshold_black
    mov eax, 255
    jmp threshold_store
threshold_black:
    xor eax, eax
threshold_store:
    mov BYTE PTR [rdx], al
    mov BYTE PTR [rdx+1], al
    mov BYTE PTR [rdx+2], al
    mov al, BYTE PTR [rcx+3]
    mov BYTE PTR [rdx+3], al
    add rcx, 4
    add rdx, 4
    dec r10
    jnz threshold_loop
    xor eax, eax
    ret
threshold_bad:
    mov eax, 1
    ret
pl_threshold ENDP
END
