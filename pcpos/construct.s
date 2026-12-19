# Fixed maker and checker. Generated images remain data.
# Input per row: K, X, three u32 fuel fields, change offset, XOR byte, two zero bytes.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea r14,[rip+digits]
    lea r15,[rip+rows]
    lea r12,[rip+maker]
    lea r13,[rip+checker]
    lea rbp,[rip+product]
.row:
    lea rax,[rip+limit]
    sub rax,r15
    je .done
    cmp rax,32
    jb .error
    cmp byte ptr [r15+28],56
    jae .error
    cmp word ptr [r15+30],0
    jne .error
    mov rax,[r15]
    mov [r12+512],rax
    mov eax,[r15+16]
    mov [r12+504],eax
    mov rbx,r12
    mov byte ptr [rip+stage],77
.invoke:
    mov rcx,rbx
    call engine
    .include "pcpos/frame.inc"
.next:
    cmp dword ptr [rbx],0
    jne .advance
    cmp rbx,r12
    je .made
    cmp rbx,r13
    jne .advance
    cmp qword ptr [rbx+16],1
    jne .advance
    # Reuse the very same snapshot that went into the checker.
    lea rsi,[r13+512]
    lea rdi,[rbp+1024]
    mov ecx,7
    rep movsq
    mov rax,[r15+8]
    mov [rbp+512],rax
    mov eax,[r15+24]
    mov [rbp+504],eax
    mov rbx,rbp
    mov byte ptr [rip+stage],80
    jmp .invoke
.made:
    cmp qword ptr [rbx+16],56
    jne .advance
    cmp dword ptr [rbx+12],56
    jne .advance
    lea rsi,[r12+32]
    lea rdi,[r13+512]
    mov ecx,7
    rep movsq
    # Test control only, applied before the check. K comes from the request.
    movzx ecx,byte ptr [r15+28]
    mov al,[r15+29]
    xor [r13+rcx+512],al
    mov rax,[r15]
    mov [r13+568],rax
    mov eax,[r15+20]
    mov [r13+504],eax
    mov rbx,r13
    mov byte ptr [rip+stage],67
    jmp .invoke
.advance:
    add r15,32
    jmp .row

.balign 16
engine:
    .incbin "out/compact.bin"
digits:
    .ascii "0123456789abcdef"
rows:
    .incbin "out/construct.rows"
limit:
.data
line:
    .ascii "EMP6 "
stage:
    .byte 0,32
payload:
    .zero 576
    .byte 10
endline:
.balign 16
maker:
    .zero 496
    .long mend-mimage,8,0,0
    .zero 512
mimage:
    .incbin "examples/construct/adder.emp"
mend:
    .zero 16384-(.-maker)
checker:
    .zero 496
    .long cend-cimage,64,0,0
    .zero 512
cimage:
    .incbin "examples/construct/accept.emp"
cend:
    .zero 16384-(.-checker)
product:
    .zero 496
    .long 56,8,0,0
    .zero 15360
