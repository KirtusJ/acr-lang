.intel_syntax noprefix
.code16
.global _start
_start:
    cli
    xor ax,ax
    mov ds,ax
    mov es,ax
    mov ss,ax
    mov sp,0x7c00
    cld
    sti
    mov byte ptr [drive],dl
    mov si,offset dap
    mov ah,0x42
    int 0x13
    jc fail
    xor ax,ax
    mov ds,ax
    mov dl,byte ptr [drive]
    mov si,offset second
    mov ah,0x42
    int 0x13
    jc fail
    mov ax,3
    int 0x10
    cli
    xor ax,ax
    mov ds,ax
    mov es,ax
    cld
    # Identity map low 2 MiB, all live addresses below 1 MiB.
    xor eax,eax
    mov di,0x1000
    mov cx,0x2000
    rep stosw
    mov dword ptr [0x1000],0x2003
    mov dword ptr [0x2000],0x3003
    mov dword ptr [0x3000],0x4003
    lgdt [gdtr]
    # Activate a flat 32-bit code segment before enabling long mode.
    mov eax,cr0
    or eax,1
    mov cr0,eax
    .byte 0xea                     # far jump ptr16:16
    .word pm32,24
fail:
    xor bx,bx
    mov ax,0xe45
    int 0x10
    cli
1:  hlt
    jmp 1b
.code32
pm32:
    mov ax,16
    mov ds,ax
    mov es,ax
    mov ss,ax
    mov esp,0x7c00
    # The linked payload at 0x8000..0x17dff has no writable data.
    # Keep the kernel, both Emperor leaves and the Core images read-only.
    mov edi,0x4000
    mov eax,3
    mov ecx,512
2:  cmp eax,0x8003
    jne 3f
    and eax,-3
3:  cmp eax,0x18001
    jne 4f
    or eax,2
4:  mov [edi],eax
    add edi,8
    add eax,0x1000
    loop 2b
    mov eax,0x20
    mov cr4,eax
    mov eax,0x1000
    mov cr3,eax
    mov ecx,0xc0000080
    rdmsr
    or eax,0x100
    wrmsr
    mov eax,cr0
    or eax,0x80010000              # PG and WP, including supervisor writes
    mov cr0,eax
    .byte 0xea                     # far jump ptr16:32
    .long 0x8000
    .word 8
.balign 8
gdt: .quad 0,0x00af9a000000ffff,0x00cf92000000ffff
    .quad 0x00cf9a000000ffff
gdtr: .word gdtr-gdt-1
    .long gdt
.balign 4
dap: .byte 16,0
    .word 64,0x8000,0
    .quad 1
second: .byte 16,0
    .word 63,0,0x1000
    .quad 65
drive: .byte 0
.org 510
.word 0xaa55
