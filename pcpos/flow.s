# PCP-OS test driver shared by the streaming and fixed-record adapters.
# Trusted fixtures encode a byte string and repeat count, plus two images.
.intel_syntax noprefix
.ifdef EMP_FOLD
.set .Lreport_bytes, 328
.else
.set .Lreport_bytes, 288
.endif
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
    mov ecx, (32768+.Lreport_bytes)/8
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
    .ifdef EMP_FOLD
    cmp eax, 243
    .else
    cmp eax, 109
    .endif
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
    .ifdef EMP_FOLD
    mov edi, [r12+StateSize]
    lea rdi, [r12+rdi+First+520]
    .else
    lea rdi, [r12+First+546]
    .endif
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
    .ifdef EMP_FOLD
    mov ecx, [r12+StateSize]
    # Exclude adapter scratch before publishing diagnostic fields.
    lea rdi, [r12+Pending]
    mov edx, eax
    xor eax, eax
    mov [rdi], rax
    mov [rdi+8], rax
    mov [rdi+16], rax
    mov [rdi+24], rax
    cmp edx, 6
    jne .print
    mov rax, [r12+Second+16]
    mov [r12+72], rax
    lea rdi, [r12+80]
    lea rsi, [r12+Second+512]
    rep movsb
    .else
    mov dword ptr [r12+Pending], 0
    cmp eax, 6
    jne .print
    lea rdi, [r12+72]
    lea rsi, [r12+Second+512]
    mov ecx, 4
    rep movsq
    .endif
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
    .ifdef EMP_FOLD
    .incbin "out/fold.rows"
    .else
    .incbin "out/flow.rows"
    .endif
endrows:
.data
    .ifdef EMP_FOLD
line: .ascii "EMP FOLD "
    .else
line: .ascii "EMP FLOW "
    .endif
payload: .zero 2*.Lreport_bytes
.byte 10
endline:
.balign 16
boxes: .zero 32768
context: .zero .Lreport_bytes
