# Timing fixture, Windows x64. The trusted caller provides 16 mailboxes
# 16448 bytes apart (16384 data and a 64-byte guard), a validated code
# pointer in RDX and a pass count in R8D. Return the aggregate step debit.
.intel_syntax noprefix
.text
.globl sequence
sequence:
    mov rax, -1
    lea r9d, [r8-1]
    cmp r9d, 4095
    ja .bad
    push rbx
    push rbp
    push rsi
    push rdi
    push r12
    push r13
    sub rsp, 40
    mov rbp, rcx
    mov rsi, rdx
    mov edi, r8d
    xor r12d, r12d
.again:
    mov rbx, rbp
    mov r13d, 16
.row:
    mov rcx, rbx
    call rsi
    mov eax, [rbx+8]
    add r12, rax
    add rbx, 16448
    dec r13d
    jnz .row
    dec edi
    jnz .again
    mov rax, r12
    add rsp, 40
    pop r13
    pop r12
    pop rdi
    pop rsi
    pop rbp
    pop rbx
.bad:
    ret
