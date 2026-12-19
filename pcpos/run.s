# PCP-OS Research ABI. One arbitrary binary and a sequence of inputs.
# No application branches, fixtures with answers, or inline constants for a job.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea rbx, [rip+box]
    lea r12, [rip+inputs]
    lea r13, [rip+limit]
    lea r14, [rip+digits]
    lea r15, [rip+image]
    lea rax, [rip+inputs]
    sub rax, r15
    cmp rax, 8208
    ja .error
    mov [rbx+496], eax
    mov ecx, eax
    mov rsi, r15
    lea rdi, [rbx+1024]
    rep movsb
.next:
    cmp r12, r13
    je .done
    mov rax, r13
    sub rax, r12
    cmp rax, 8
    jb .error
    mov rdx, [r12]               # low u32 length, high u32 budget
    mov [rbx+500], rdx
    mov ecx, edx
    cmp ecx, 256
    ja .error
    sub rax, 8
    cmp rcx, rax
    ja .error
    lea rsi, [r12+8]
    lea r12, [rsi+rcx]
    lea rdi, [rbx+512]
    rep movsb
    mov rcx, rbx
    call engine
    .include "pcpos/frame.inc"

.balign 16
engine:
    .incbin "out/compact.bin"
digits:
    .ascii "0123456789abcdef"
image:
    .incbin "out/application.emp"
inputs:
    .incbin "out/input.stream"
limit:

.data
line:
    .ascii "EMP1 "
payload:
    .zero 576
    .byte 10
endline:
.balign 16
box:
    .zero 16384
