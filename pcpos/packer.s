# Two executions per successful row. The second image comes entirely from
# the first reply. No generated target file is linked into this fixture.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea r14, [rip+digits]
    lea r15, [rip+rows]
    lea r12, [rip+maker]
    lea r13, [rip+product]
.row:
    lea rax, [rip+limit]
    sub rax, r15
    je .done
    cmp rax, 288
    jb .error
    cmp dword ptr [r15+264], 16
    ja .error
    mov rsi, r15
    lea rdi, [r12+512]
    mov ecx, 32
    rep movsq
    mov eax, [r15+256]
    mov [r12+504], eax
    mov rbx, r12
    mov byte ptr [rip+stage], 77
.invoke:
    mov rcx, rbx
    call engine
    .include "pcpos/frame.inc"
.next:
    cmp rbx, r12
    jne .advance
    cmp dword ptr [r12], 0
    jne .advance
    cmp dword ptr [r12+12], 256
    jne .error
    mov rax, [r12+16]
    cmp rax, 256
    ja .advance
    cmp rax, 24
    jb .error
    test al, 7
    jnz .error
    mov [r13+496], eax
    mov rsi, r12
    add rsi, 32
    lea rdi, [r13+1024]
    mov ecx, eax
    rep movsb
    # Check the unused part of the producer's output.
    mov ecx, 256
    sub ecx, eax
    mov rdi, rsi
    xor eax, eax
    repe scasb
    jne .error
    # Supply the actual input length. The engine validates the entire
    # product before the first step, even when its budget is zero.
    mov eax, [r15+264]
    mov [r13+500], eax
    mov eax, [r15+260]
    mov [r13+504], eax
    lea rsi, [r15+272]
    lea rdi, [r13+512]
    mov ecx, 2
    rep movsq
    mov rbx, r13
    mov byte ptr [rip+stage], 80
    jmp .invoke
.advance:
    add r15, 288
    jmp .row

.balign 16
engine:
    .incbin "out/compact.bin"
digits:
    .ascii "0123456789abcdef"
rows:
    .incbin "out/packer.rows"
limit:
.data
line:
    .ascii "EMP PACK "
stage:
    .byte 0,32
payload:
    .zero 576
    .byte 10
endline:
.balign 16
maker:
    .zero 496
    .long mend-mimage,256,0,0
    .zero 512
mimage:
    .incbin "library/packer/pack.emp"
mend:
    .zero 16384-(.-maker)
product:
    .zero 16384
