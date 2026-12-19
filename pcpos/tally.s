# Test-only stream consumer. The image is fixed and the next state comes
# from the previous reply. Each fixture holds reset, n, final, data[160].
.intel_syntax noprefix
.text
.globl _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea r14, [rip+digits]
    lea r15, [rip+rows]
    lea rbx, [rip+box]
    lea rax, [rip+limit]
    lea rcx, [rip+image]
    sub rax, rcx
    cmp rax, 8208
    ja .error
    mov [rbx+496], eax
.row:
    lea rax, [rip+endrows]
    sub rax, r15
    jz .done
    cmp rax, 184
    jb .error
    lea rdi, [rbx+512]
    mov ecx, 10
    cmp qword ptr [r15], 0
    je .carry
    cmp qword ptr [r15], 1
    jne .error
    xor eax, eax
    rep stosq
    jmp .supply
.carry:
    lea rsi, [rbx+32]
    rep movsq
.supply:
    lea rsi, [r15+8]
    mov ecx, 22
    rep movsq
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx], 0
    jne .error
    cmp dword ptr [rbx+12], 80
    jne .error
    .include "pcpos/frame.inc"
.next:
    add r15, 184
    jmp .row
.balign 16
engine:
    .incbin "out/compact.bin"
digits:
    .ascii "0123456789abcdef"
rows:
    .incbin "out/tally.rows"
endrows:
.data
line:
    .ascii "EMP6 T "
payload:
    .zero 576
    .byte 10
endline:
.balign 16
box:
    .zero 496
    .long 0,256,1048576,0
    .zero 512
image:
    .incbin "out/tally.emp"
limit:
    .zero 16384-(.-box)
