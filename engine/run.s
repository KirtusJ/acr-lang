# Emperor 1.0. Entry and write-set in spec/abi.md.
# Assembly is the full executor. No imports, callbacks or embedded addresses.
.intel_syntax noprefix
.ifndef EMP_COFF
.section .note.GNU-stack,"",@progbits
.endif
.text
.globl emp_run
.globl acr_run
.macro preserve reg
    push \reg
    .ifdef EMP_COFF
    .seh_pushreg \reg
    .endif
.endm
.ifdef EMP_COFF
.seh_proc emp_run
.endif
emp_run:
acr_run:
    preserve rbx
    preserve rbp
    preserve rsi
    preserve rdi
    preserve r12
    preserve r13
    preserve r14
    preserve r15
.ifdef EMP_COFF
    .seh_endprologue
.endif
    mov rbx, rcx
    xor r15d, r15d                 # steps
    mov r12d, [rbx + 496]         # image bytes
    mov r13d, [rbx + 500]         # input bytes
    mov r14d, [rbx + 504]         # budget
    lea rbp, [rbx + 1024]         # image start
    xor eax, eax
    mov rdi, rbx
    mov ecx, 36
    rep stosq                      # result
    lea rdi, [rbx + 10240]
    mov ecx, 17
.ifdef PROFILE1
    # Initialize the complete frame, target, scratch and staging area.
    mov ecx, 768
.endif
    rep stosq

    # Before reading any header, reject a length outside the physical field.
    xor edx, edx
    mov eax, 1
    cmp r12d, 16
    jb .finish
    cmp r12d, 8208
    ja .finish
    mov eax, 2
    cmp dword ptr [rbp], 0x1a5243a7
    jne .finish
    mov eax, 3
    mov edx, 4
    cmp byte ptr [rbp + 4], 1
    jne .finish
    mov eax, 4
    mov edx, 5
.ifdef PROFILE1
    cmp byte ptr [rbp + 5], 1
    ja .finish
.else
    cmp byte ptr [rbp + 5], 0
    jne .finish
.endif
    mov eax, 5
    mov edx, 6
    cmp word ptr [rbp + 6], 0
    jne .finish
    mov edx, 14
    cmp word ptr [rbp + 14], 0
    jne .finish
    mov eax, 6
    mov edx, 8
    movzx ecx, word ptr [rbp + 8]
    test ecx, ecx
    jz .finish
    lea ecx, [rcx*8 + 16]         # ≤ 524296, no 32-bit wrap
    cmp ecx, r12d                 # equality implies N ≤ 1024
    jne .finish
    mov eax, 7
    mov edx, 10
    cmp word ptr [rbp + 10], 256
    ja .finish
    mov eax, 8
    mov edx, 12
.ifdef PROFILE1
    movzx ecx, byte ptr [rbp + 5]
    shl ecx, 8
    cmp word ptr [rbp + 12], cx
    ja .finish
.else
    cmp word ptr [rbp + 12], 0
    jne .finish
.endif

    # Preflight. No execution until even the last cell passes.
    mov esi, 16
    lea rdi, [rip + .shape]
.ifdef PREDICATES
    .include "engine/check.inc"
.else
.validate:
    movzx ecx, byte ptr [rbp + rsi]
    mov edx, esi
    mov eax, 9
.ifdef PROFILE1
    cmp byte ptr [rbp + 5], 1
    jne .base_max
    cmp ecx, 0x45
    ja .finish
    jmp .check_op
.base_max:
.endif
    cmp ecx, 0x23
    ja .finish
.ifdef PROFILE1
.check_op:
.endif
    lea r8, [rdi + rcx*4]
    cmp byte ptr [r8], 0
    je .finish
    mov eax, 10
    lea r9d, [rsi + 8]
    cmp r9d, r12d
    sete r10b
    test ecx, ecx
    sete r11b
    cmp r10b, r11b
    jne .finish
    mov eax, 11
    inc edx
    mov cl, [rbp + rsi + 1]
    cmp cl, [r8]
    jae .finish
    inc edx
    mov cl, [rbp + rsi + 2]
    cmp cl, [r8 + 1]
    jae .finish
    inc edx
    mov cl, [rbp + rsi + 3]
    cmp cl, [r8 + 2]
    jae .finish
    cmp byte ptr [r8 + 3], 0
    jne .valid
    inc edx
    cmp dword ptr [rbp + rsi + 4], 0
    jne .finish
.valid:
.ifdef PROFILE1
    cmp byte ptr [rbp + 5], 1
    je .block
.advance:
.endif
    mov esi, r9d
    cmp esi, r12d
    jb .validate
.endif
    mov eax, 12
    mov edx, 10
    movzx ecx, word ptr [rbp + 10]
    cmp r13d, ecx
    jne .finish
    mov eax, 13
    mov edx, -1
    cmp r14d, 1048576
    ja .finish

    # Execution. rdi = register bank. Register operands are snapshotted
    # before a write. Fields are masked again for address formation.
    lea rdi, [rbx + 10240]
.ifdef PROFILE1
    mov eax, [rdi + 160]           # root W, zero for profile 0
    mov [rbx + 24], eax
    movzx eax, word ptr [rbp + 12]
    mov [rdi + 144], eax           # output bound
.endif
    mov esi, 16
.fetch:
    cmp esi, r12d
    jae .inconsistent
    cmp r15d, r14d
    jae .empty
    inc r15d
    movzx r11d, byte ptr [rbp + rsi]
    movzx r8d, byte ptr [rbp + rsi + 1]
    movzx r9d, byte ptr [rbp + rsi + 2]
    movzx r10d, byte ptr [rbp + rsi + 3]
    and r8d, 15
    and r9d, 15
    and r10d, 15
    mov rax, [rdi + r9*8]
    mov rcx, [rdi + r10*8]
.ifdef EMP_TREE
    .include "engine/tree.inc"
.else
    test r11d, r11d
    jz .return
    cmp r11d, 1
    je .const
    cmp r11d, 2
    je .put
    cmp r11d, 3
    je .high
    cmp r11d, 4
    je .get8
    cmp r11d, 5
    je .get64
    cmp r11d, 0x10
    je .plus
    cmp r11d, 0x11
    je .minus
    cmp r11d, 0x12
    je .product
    cmp r11d, 0x13
    je .divide
    cmp r11d, 0x14
    je .remainder
    cmp r11d, 0x15
    je .and
    cmp r11d, 0x16
    je .or
    cmp r11d, 0x17
    je .xor
    cmp r11d, 0x18
    je .left
    cmp r11d, 0x19
    je .right
    cmp r11d, 0x20
    je .eq
    cmp r11d, 0x21
    je .lt
    cmp r11d, 0x22
    je .select
    cmp r11d, 0x23
    je .require
.ifdef PROFILE1
    jmp .extended
.else
    jmp .inconsistent
.endif
.endif
.const:
    mov eax, [rbp + rsi + 4]
    jmp .put
.high:
    mov edx, [rbp + rsi + 4]
    shl rdx, 32
    mov eax, eax
    or rax, rdx
    jmp .put
.get8:
    cmp rax, r13
    jae .bounds
    movzx eax, byte ptr [rbx + rax + 512]
    jmp .put
.get64:
    cmp r13d, 8
    jb .bounds
    lea edx, [r13 - 8]
    cmp rax, rdx
    ja .bounds
    mov rax, [rbx + rax + 512]
    jmp .put
.plus:
    add rax, rcx
    jc .overflow
    jmp .put
.minus:
    sub rax, rcx
    jc .overflow
    jmp .put
.product:
    mul rcx
    jc .overflow
    jmp .put
.divide:
    test rcx, rcx
    jz .zero
    xor edx, edx
    div rcx
    jmp .put
.remainder:
    test rcx, rcx
    jz .zero
    xor edx, edx
    div rcx
    mov rax, rdx
    jmp .put
.and:
    and rax, rcx
    jmp .put
.or:
    or rax, rcx
    jmp .put
.xor:
    xor rax, rcx
    jmp .put
.left:
    cmp rcx, 64
    jae .shift
    mov rdx, rax
    shl rax, cl
    mov r9, rax
    shr r9, cl
    cmp r9, rdx
    jne .overflow
    jmp .put
.right:
    cmp rcx, 64
    jae .shift
    shr rax, cl
    jmp .put
.eq:
    and r8d, 7
    cmp rax, rcx
    sete byte ptr [rdi + r8 + 128]
    jmp .next
.lt:
    and r8d, 7
    cmp rax, rcx
    setb byte ptr [rdi + r8 + 128]
    jmp .next
.select:
    and r10d, 7
    cmp byte ptr [rdi + r10 + 128], 0
    je .next
    jmp .put
.require:
    and r8d, 7
    cmp byte ptr [rdi + r8 + 128], 0
    je .failed
    jmp .next
.put:
    mov [rdi + r8*8], rax
.next:
    add esi, 8
    jmp .fetch
.return:
    mov rax, [rdi + r8*8]
    mov [rbx + 16], rax
.ifdef PROFILE1
    mov eax, [rdi + 144]
    mov [rbx + 12], eax
    lea rsi, [rdi + 5120]
    lea rdi, [rbx + 32]
    mov ecx, 32
    rep movsq
.endif
    xor eax, eax
    mov edx, -1
    jmp .finish
.inconsistent:
    # Unreachable under the ABI. Do not silently return success.
    mov eax, 255
    jmp .trap
.empty:
    mov eax, 32
    jmp .trap
.overflow:
    mov eax, 33
    jmp .trap
.zero:
    mov eax, 34
    jmp .trap
.shift:
    mov eax, 35
    jmp .trap
.bounds:
    mov eax, 36
    jmp .trap
.failed:
    mov eax, 37
.trap:
    mov edx, esi
.finish:
    mov [rbx], eax
    mov [rbx + 4], edx
    mov [rbx + 8], r15d
    lea rdi, [rbx + 10240]
    xor eax, eax
    mov ecx, 768
    rep stosq
    pop r15
    pop r14
    pop r13
    pop r12
    pop rdi
    pop rsi
    pop rbp
    pop rbx
    ret
.ifdef EMP_COFF
    .seh_endproc
.endif

# For each op, exclusive x, y, z limits and whether k may be nonzero.
.shape:
.ifdef PREDICATES
    .include "engine/predicates.inc"
    .include "engine/blocks.inc"
.else
    .byte 16,1,1,0, 16,1,1,1, 16,16,1,0, 16,16,1,1
    .byte 16,16,1,0, 16,16,1,0
    .zero 40
    .rept 10
    .byte 16,16,16,0
    .endr
    .zero 24
    .byte 8,16,16,0, 8,16,16,0, 16,16,8,0, 8,1,1,0
.ifdef PROFILE1
    .zero 48
    .byte 8,1,1,0, 1,1,1,0, 2,1,1,0, 1,16,1,1
    .zero 48
    .rept 6
    .byte 16,16,1,0
    .endr
    .include "engine/blocks.inc"
.endif
.endif
