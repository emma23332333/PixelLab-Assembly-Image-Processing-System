; UTF-8 without BOM. Windows x64, RGBA8, separate source/target.
option casemap:none
.code

; int pl_mosaic(src,dst,width,height,int32 block)
; RCX/RDX=源/目标, R8D/R9D=宽高, 入口 [rsp+40]=block (2..64)。
; 保存 8 个非易失寄存器并分配 88 字节，故参数位于 [rsp+192]。
; RSI/RDI=源/目标, R12/R13=宽高, R14=块边长, R15=块顶, RBX=块左。
; R8/R9=扫描 y/x, R10=字节偏移, RAX/RDX=除法被除数/余数。
; 栈局部：0/8=右/下界，16/24/32=RGB和，40=实际像素数，48=平均RGB。
; 累加使用 64 位；最大合法块每通道和仅 64*64*255=1044480。
pl_mosaic PROC FRAME
    push rbx
    .pushreg rbx
    push rbp
    .pushreg rbp
    push rsi
    .pushreg rsi
    push rdi
    .pushreg rdi
    push r12
    .pushreg r12
    push r13
    .pushreg r13
    push r14
    .pushreg r14
    push r15
    .pushreg r15
    sub rsp, 88
    .allocstack 88
    .endprolog
    test rcx, rcx
    jz mosaic_bad
    test rdx, rdx
    jz mosaic_bad
    test r8d, r8d
    jz mosaic_bad
    test r9d, r9d
    jz mosaic_bad
    mov r14d, DWORD PTR [rsp+192]
    cmp r14d, 2
    jl mosaic_bad
    cmp r14d, 64
    jg mosaic_bad
    mov rsi, rcx
    mov rdi, rdx
    mov r12d, r8d
    mov r13d, r9d
    xor r15d, r15d
mosaic_block_row:
    xor ebx, ebx
mosaic_block:
    lea rax, [rbx+r14]
    cmp rax, r12
    jbe mosaic_right_ok
    mov rax, r12
mosaic_right_ok:
    mov QWORD PTR [rsp], rax
    lea rax, [r15+r14]
    cmp rax, r13
    jbe mosaic_bottom_ok
    mov rax, r13
mosaic_bottom_ok:
    mov QWORD PTR [rsp+8], rax
    sub rax, r15
    mov r10, QWORD PTR [rsp]
    sub r10, rbx
    imul rax, r10           ; 边缘残块使用实际宽*实际高作除数
    mov QWORD PTR [rsp+40], rax
    mov QWORD PTR [rsp+16], 0
    mov QWORD PTR [rsp+24], 0
    mov QWORD PTR [rsp+32], 0
    mov r8, r15
mosaic_sum_row:
    mov r9, rbx
mosaic_sum_pixel:
    mov r10, r8
    imul r10, r12
    add r10, r9
    shl r10, 2
    movzx eax, BYTE PTR [rsi+r10]
    add QWORD PTR [rsp+16], rax
    movzx eax, BYTE PTR [rsi+r10+1]
    add QWORD PTR [rsp+24], rax
    movzx eax, BYTE PTR [rsi+r10+2]
    add QWORD PTR [rsp+32], rax
    inc r9
    cmp r9, QWORD PTR [rsp]
    jb mosaic_sum_pixel
    inc r8
    cmp r8, QWORD PTR [rsp+8]
    jb mosaic_sum_row
    mov DWORD PTR [rsp+48], 0
    mov rax, QWORD PTR [rsp+16]
    xor edx, edx
    div QWORD PTR [rsp+40]
    mov BYTE PTR [rsp+48], al
    mov rax, QWORD PTR [rsp+24]
    xor edx, edx
    div QWORD PTR [rsp+40]
    mov BYTE PTR [rsp+49], al
    mov rax, QWORD PTR [rsp+32]
    xor edx, edx
    div QWORD PTR [rsp+40]
    mov BYTE PTR [rsp+50], al
    mov r8, r15
mosaic_fill_row:
    mov r9, rbx
mosaic_fill_pixel:
    mov r10, r8
    imul r10, r12
    add r10, r9
    shl r10, 2
    movzx eax, BYTE PTR [rsi+r10+3]
    shl eax, 24
    or eax, DWORD PTR [rsp+48] ; 每个像素保留自身 Alpha，不能平均透明度
    mov DWORD PTR [rdi+r10], eax
    inc r9
    cmp r9, QWORD PTR [rsp]
    jb mosaic_fill_pixel
    inc r8
    cmp r8, QWORD PTR [rsp+8]
    jb mosaic_fill_row
    add rbx, r14
    cmp rbx, r12
    jb mosaic_block
    add r15, r14
    cmp r15, r13
    jb mosaic_block_row
    xor eax, eax
    jmp mosaic_done
mosaic_bad:
    mov eax, 1
mosaic_done:
    add rsp, 88
    pop r15
    pop r14
    pop r13
    pop r12
    pop rdi
    pop rsi
    pop rbp
    pop rbx
    ret
pl_mosaic ENDP

; int pl_blur3x3(src,dst,width,height,unused)
; RCX/RDX=源/目标，R8D/R9D=宽高。调用者提供等长且不重叠的 RGBA8 缓冲区。
; 成功返回 0，空指针或零尺寸返回 1。复制后只改内部 RGB，边界和 Alpha 不变。
; RSI=顶行当前列，RDI=输出中心行当前列，RBX=行字节数，ECX=当前列号。
; 三列的 RGB 纵向和依次存在 (R8D,R9D,R10D)、(R11D,R12D,R13D)、
; (R14D,R15D,EBP)。每列至多 765，三列至多 2295，整窗求和后只除一次。
; 栈局部 DWORD：+0 剩余内部行数，+4 原宽，+8 除数 9。保存 8 个寄存器，
; 再分配 24 字节使 RSP 对齐到 16。无子调用，第五参数未使用。
pl_blur3x3 PROC FRAME
    push rbx
    .pushreg rbx
    push rbp
    .pushreg rbp
    push rsi
    .pushreg rsi
    push rdi
    .pushreg rdi
    push r12
    .pushreg r12
    push r13
    .pushreg r13
    push r14
    .pushreg r14
    push r15
    .pushreg r15
    sub rsp, 24
    .allocstack 24
    .endprolog
    test rcx, rcx
    jz blur_bad
    test rdx, rdx
    jz blur_bad
    test r8d, r8d
    jz blur_bad
    test r9d, r9d
    jz blur_bad
    mov rsi, rcx
    mov rdi, rdx
    mov ebx, r8d
    mov r10d, r9d
    imul r10, rbx
    xor eax, eax
blur_copy:
    mov ecx, DWORD PTR [rsi+rax*4]
    mov DWORD PTR [rdi+rax*4], ecx
    inc rax
    cmp rax, r10
    jb blur_copy
    cmp r8d, 3
    jb blur_success
    cmp r9d, 3
    jb blur_success
    sub r9d, 2
    mov DWORD PTR [rsp], r9d
    mov DWORD PTR [rsp+4], r8d
    mov DWORD PTR [rsp+8], 9
    shl rbx, 2
    add rdi, rbx             ; 第一组源行为 0、1、2，目标中心行是 1
blur_row:
    xor ecx, ecx
    xor r11d, r11d
    xor r12d, r12d
    xor r13d, r13d
blur_column:
    ; 每前进一步，只统计新进来的一列，读上、中、下三点的 RGB。
    movzx r14d, BYTE PTR [rsi]
    movzx r15d, BYTE PTR [rsi+1]
    movzx ebp,  BYTE PTR [rsi+2]
    movzx eax, BYTE PTR [rsi+rbx]
    add r14d, eax
    movzx eax, BYTE PTR [rsi+rbx+1]
    add r15d, eax
    movzx eax, BYTE PTR [rsi+rbx+2]
    add ebp, eax
    movzx eax, BYTE PTR [rsi+rbx*2]
    add r14d, eax
    movzx eax, BYTE PTR [rsi+rbx*2+1]
    add r15d, eax
    movzx eax, BYTE PTR [rsi+rbx*2+2]
    add ebp, eax
    cmp ecx, 2
    jb blur_slide            ; 先积累两列，第三列到齐才写出第一个中心

    ; 当前扫描列为 j，窗口中心为 j-1。32 位 DIV 的商在 EAX，余数在 EDX。
    lea eax, [r8+r11]
    add eax, r14d
    xor edx, edx
    div DWORD PTR [rsp+8]
    mov BYTE PTR [rdi-4], al
    lea eax, [r9+r12]
    add eax, r15d
    xor edx, edx
    div DWORD PTR [rsp+8]
    mov BYTE PTR [rdi-3], al
    lea eax, [r10+r13]
    add eax, ebp
    xor edx, edx
    div DWORD PTR [rsp+8]
    mov BYTE PTR [rdi-2], al
blur_slide:
    ; 丢掉旧左列。原中列变为左列，新列变为中列，保留未经舍入的和。
    mov r8d, r11d
    mov r9d, r12d
    mov r10d, r13d
    mov r11d, r14d
    mov r12d, r15d
    mov r13d, ebp
    add rsi, 4
    add rdi, 4
    inc ecx
    cmp ecx, DWORD PTR [rsp+4]
    jb blur_column
    ; 一次扫满 width 列，两个指针都已到达下一行的第 0 列。
    dec DWORD PTR [rsp]
    jnz blur_row
blur_success:
    xor eax, eax
    jmp blur_done
blur_bad:
    mov eax, 1
blur_done:
    add rsp, 24
    pop r15
    pop r14
    pop r13
    pop r12
    pop rdi
    pop rsi
    pop rbp
    pop rbx
    ret
pl_blur3x3 ENDP
END
