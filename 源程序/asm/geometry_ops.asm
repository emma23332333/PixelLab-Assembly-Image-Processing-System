; UTF-8 without BOM; Windows x64, continuous RGBA8.
option casemap:none
.code

; int pl_flip_horizontal(src,dst,uint32 width,uint32 height,unused)
; RCX/RDX=源/目标；R8D/R9D=宽高。EAX=完整 RGBA 像素。
; R10=行字节数，R11=剩余行，R8=源反向指针，R9=行内计数。
; 目标顺序写入，每行源从右向左读取。仅用易失寄存器。
pl_flip_horizontal PROC
    test rcx, rcx
    jz flip_bad
    test rdx, rdx
    jz flip_bad
    test r8d, r8d
    jz flip_bad
    test r9d, r9d
    jz flip_bad
    mov r10d, r8d
    shl r10, 2
    mov r11d, r9d
flip_row:
    lea r8, [rcx+r10-4]
    mov r9, r10
    shr r9, 2
flip_pixel:
    mov eax, DWORD PTR [r8]
    mov DWORD PTR [rdx], eax
    sub r8, 4
    add rdx, 4
    dec r9
    jnz flip_pixel
    add rcx, r10
    dec r11
    jnz flip_row
    xor eax, eax
    ret
flip_bad:
    mov eax, 1
    ret
pl_flip_horizontal ENDP

; int pl_rotate90(src,dst,uint32 width,uint32 height,unused)
; RCX/RDX 为独立的源/目标 RGBA8，R8D/R9D 为原宽高，输出尺寸由调用者交换。
; (x,y) → (height-1-y,x)。源图按最多 8 列分条，对应目标中连续的最多 8 行。
; RSI/RDI = 当前源条带起点及目标首行起点，R12/R11 = 源/目标行距(字节)。
; R13D 剩余列，R14D 原高，R9D 条带宽，R10 为目标列，R8D 为条内列。
; EAX 搬运完整像素，成功返回 0，空指针或零尺寸返回 1。保存 5 个非易失寄存器。
pl_rotate90 PROC FRAME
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
    .endprolog
    test rcx, rcx
    jz rotate_bad
    test rdx, rdx
    jz rotate_bad
    test r8d, r8d
    jz rotate_bad
    test r9d, r9d
    jz rotate_bad
    mov rsi, rcx
    mov rdi, rdx
    mov r13d, r8d
    mov r14d, r9d
    lea r12, [r13*4]
    lea r11, [r14*4]
rotate_strip:
    mov r9d, 8
    cmp r13d, r9d
    jae rotate_full
    mov r9d, r13d           ; 尾条只处理实际剩余列
rotate_full:
    mov rcx, rsi
    mov r10d, r14d
rotate_row:
    dec r10                 ; 第 y 行对应目标列 height-1-y
    lea rdx, [rdi+r10*4]
    xor r8d, r8d
rotate_pixel:
    mov eax, DWORD PTR [rcx+r8*4]
    mov DWORD PTR [rdx], eax
    add rdx, r11            ; 同一源行右移一列，目标向下移动一整行
    inc r8d
    cmp r8d, r9d
    jb rotate_pixel
    add rcx, r12
    test r10, r10
    jnz rotate_row
    sub r13d, r9d
    jz rotate_success
    add rsi, 32             ; 前一条一定满 8 列，源首地址右移 8 个像素
    lea rdi, [rdi+r11*8]    ; 下一条从目标的下 8 行开始
    jmp rotate_strip
rotate_success:
    xor eax, eax
    jmp rotate_done
rotate_bad:
    mov eax, 1
rotate_done:
    pop r14
    pop r13
    pop r12
    pop rdi
    pop rsi
    ret
pl_rotate90 ENDP
END
