# PCP-OS test driver. The same adapter runs in empflow.exe.
# Trusted fixtures encode a byte string and repeat count, plus two images.
.intel_syntax noprefix
.text
.globl _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea r15, [rip+rows]
    lea r12, [rip+context]
.next:
    lea rax, [rip+endrows]
    sub rax, r15
    jz .done
    cmp rax, 32
    jb .error
    lea rdi, [rip+boxes]
    mov ecx, (32768+288)/8
    xor eax, eax
    rep stosq
    mov eax, [r15]
    mov edx, [r15+4]
    imul rax, rdx
    mov [r12+Bytes], rax
    shr rax, 32
    jnz .error
    mov rax, [r15+8]
    mov [r12+Left], rax
    mov eax, [r15+16]
    dec eax
    cmp eax, 109
    ja .error
    inc eax
    mov [r12+Chunk], eax
    mov ecx, [r15+20]
    mov edx, [r15+24]
    cmp ecx, 8208
    ja .error
    cmp edx, 8208
    ja .error
    mov [r12+First+496], ecx
    mov [r12+Second+496], edx
    lea rsi, [r15+32]
    lea r13, [rsi+rcx]
    add r13, rdx
    mov eax, [r15]
    lea r15, [r13+rax]
    lea rax, [rip+endrows]
    cmp r15, rax
    ja .error
    lea rdi, [r12+First+1024]
    rep movsb
    lea rdi, [r12+Second+1024]
    mov ecx, edx
    rep movsb
    mov rbp, r13
    call .flow_init
    test eax, eax
    jnz .report
.chunk:
    mov eax, [r12+Chunk]
    cmp [r12+Bytes], rax
    cmovb eax, [r12+Bytes]
    mov ecx, eax
    lea rdi, [r12+First+546]
    test ecx, ecx
    jz .send
.copy:
    cmp rbp, r15
    cmove rbp, r13
    mov dl, [rbp]
    mov [rdi], dl
    inc rbp
    inc rdi
    dec ecx
    jnz .copy
.send:
    call .flow_push
    test eax, eax
    jz .chunk
.report:
    mov dword ptr [r12+Pending], 0
    cmp eax, 6
    jne .print
    lea rdi, [r12+72]
    lea rsi, [r12+Second+512]
    mov ecx, 4
    rep movsq
.print:
    mov rbx, r12
    lea r14, [rip+digits]
    .include "pcpos/frame.inc"
    .include "cmd/flow.inc"
.balign 16
engine:
    .incbin "out/compact.bin"
digits:
    .ascii "0123456789abcdef"
rows:
    .incbin "out/flow.rows"
endrows:
.data
line: .ascii "EMP FLOW "
payload: .zero 576
.byte 10
endline:
.balign 16
boxes: .zero 32768
context: .zero 288
