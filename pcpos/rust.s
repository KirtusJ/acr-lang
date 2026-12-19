# Link with the no_std test bridge. Input is a list of length-prefixed
# requests. The Rust code builds and reads each mailbox, then returns.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea rbx, [rip+answer]
    lea r12, [rip+inputs]
    lea r13, [rip+limit]
    lea r14, [rip+digits]
    lea r15, [rip+workspace]
.next:
    cmp r12, r13
    je .done
    mov rax, r13
    sub rax, r12
    cmp rax, 4
    jb .error
    sub rax, 4
    mov r8d, [r12]
    cmp r8, rax
    ja .error
    mov rcx, r15
    lea rdx, [r12+4]
    lea r12, [rdx+r8]
    mov r9, rbx
    call test_invoke
    test eax, eax
    jnz .error
    .include "pcpos/frame.inc"
digits:
    .ascii "0123456789abcdef"
inputs:
    .incbin "out/rust.stream"
limit:
.data
line:
    .ascii "EMP1 "
payload:
    .zero 576
    .byte 10
endline:
.balign 64
workspace:
    .zero 16384
answer:
    .zero 288
