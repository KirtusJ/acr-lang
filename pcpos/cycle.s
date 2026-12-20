# Same test under PCP-OS. Inspect both trace and application exit.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    call cycle
    mov r15d, eax
    lea rsi, [rip + report]
    mov edx, 14
.Lwrite:
    mov edi, 1
    mov eax, 1
    syscall
    test rax, rax
    jle .Lerr
    cmp rax, rdx
    ja .Lerr
    add rsi, rax
    sub rdx, rax
    jnz .Lwrite
    mov edi, r15d
    jmp .Lexit
.Lerr:
    mov edi, 2
.Lexit:
    mov eax, 60
    syscall
    ud2
.ifndef EXTERNAL_CYCLE
.include "kernel/cycle.inc"
.endif
