# Test-only caller. The declared size is one greater than the ABI slot.
# The fixture still occupies exactly 256 bytes of input, followed by a canary.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea rbx, [rip+box]
    lea r14, [rip+digits]
    lea r15, [rip+limit]
    lea rcx, [rip+image]
    sub r15, rcx
    cmp r15, 8208
    ja .error
    mov [rbx+496], r15d
    mov rcx, rbx
    call engine
    cmp byte ptr [rbx+768], 0xa5
    jne .error
    .include "pcpos/frame.inc"
.next:
    jmp .done
.balign 16
engine:
    .incbin "out/compact.bin"
digits:
    .ascii "0123456789abcdef"
.data
line:
    .ascii "EMP1 "
payload:
    .zero 576
    .byte 10
endline:
.balign 16
box:
    .zero 496
    .long 0, 257
    .incbin "out/length257.data"
    .zero 256,0xa5
image:
    .incbin "out/length257.emp"
limit:
    .zero 16384-(.-box)
