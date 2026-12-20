.intel_syntax noprefix
.section .entry,"ax"
.global start,irq0
start:
    mov ax,16
    mov ds,ax
    mov es,ax
    mov ss,ax
    mov rsp,0x70000
    cld
    xor eax,eax
    mov edi,0x20000
    mov ecx,8192
    rep stosq
    mov rax,cr0
    and rax,-13
    mov cr0,rax
    fninit
    call kernel
1:  cli
    hlt
    jmp 1b
irq0:
    push rax
    inc dword ptr [rip+ticks]
    mov al,0x20
    out 0x20,al
    pop rax
    iretq
.section .text
# Freestanding SysV primitive used by Clang for zeroed calculator arrays.
.global memset
memset:
    mov r8,rdi
    mov eax,esi
    mov rcx,rdx
    rep stosb
    mov rax,r8
    ret
.global native_claim,native_sum
native_claim:
    .incbin "claim.bin"
native_sum:
    .incbin "sum.bin"
.section .rodata
.macro image name
.global \name
\name:
    .incbin "\name\().emp"
.endm
image policy
image source
image sink
image beacon
.ifdef SCIENTIFIC
image number
image exact
image guide
image sequence
.endif
