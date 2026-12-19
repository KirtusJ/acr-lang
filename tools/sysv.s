.intel_syntax noprefix
.text
.globl emp_sysv
.globl acr_sysv
emp_sysv:
acr_sysv:
    mov rcx, rdi
    sub rsp, 40
    call emp_run
    add rsp, 40
    ret
.section .note.GNU-stack,"",@progbits
