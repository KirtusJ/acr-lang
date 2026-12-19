# Private object for tests linking a Windows DLL without the CRT.
# Win64 leaf operations over the compiler's disjoint live byte ranges.
.intel_syntax noprefix
.text
.globl memcpy
memcpy:
    mov rax, rcx
    mov r9, rdi
    mov r10, rsi
    mov rdi, rcx
    mov rsi, rdx
    mov rcx, r8
    rep movsb
    mov rsi, r10
    mov rdi, r9
    ret

.globl memset
memset:
    mov r9, rdi
    mov rdi, rcx
    mov r10, rcx
    mov rcx, r8
    mov eax, edx
    rep stosb
    mov rax, r10
    mov rdi, r9
    ret

.globl memcmp
memcmp:
    xor eax, eax
    test r8, r8
    jz .done
.compare:
    movzx eax, byte ptr [rcx]
    movzx r9d, byte ptr [rdx]
    sub eax, r9d
    jne .done
    inc rcx
    inc rdx
    dec r8
    jne .compare
.done:
    ret
