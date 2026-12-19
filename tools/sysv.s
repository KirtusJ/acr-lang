.intel_syntax noprefix
.text
.globl acr_sysv
acr_sysv:
    mov rcx, rdi
    sub rsp, 40
    call acr_run
    add rsp, 40
    ret
.section .note.GNU-stack,"",@progbits
