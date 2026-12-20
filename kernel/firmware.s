# Virtual PC fixture only. No OS loaders, imports or calls after firmware exit.
.intel_syntax noprefix
.text
.global efi_entry
efi_entry:
    # Received EFI_HANDLE in RCX and EFI_SYSTEM_TABLE in RDX.
    # Never return to firmware in this dedicated test machine.
    cld
    and rsp, -16
    sub rsp, 64
    mov r12, rcx
    mov r13, [rdx + 96]
    mov r14d, 3
.Lmap:
    mov qword ptr [rip + map_size], 262144
    lea rcx, [rip + map_size]
    lea rdx, [rip + map_data]
    lea r8, [rip + map_key]
    lea r9, [rip + stride]
    lea rax, [rip + descriptor_version]
    mov [rsp + 32], rax
    call qword ptr [r13 + 56]         # GetMemoryMap
    test rax, rax
    jnz .LfwError
    mov rcx, r12
    mov rdx, [rip + map_key]
    call qword ptr [r13 + 232]        # ExitBootServices
    test rax, rax
    jz .Lstandalone
    movabs rdx, 0x8000000000000002    # EFI_INVALID_PARAMETER (stale key)
    cmp rax, rdx
    jne .LfwError
    dec r14d
    jnz .Lmap
.LfwError:
    mov al, 70
    out 0xe9, al
    mov eax, 31
    jmp .Lhalt
.Lstandalone:
    cli
    cld
    lea rsp, [rip + stack_top]
    sub rsp, 32
    mov al, 88                       # handoff marker 'X'
    out 0xe9, al
    call cycle
    mov ebx, eax
    lea rsi, [rip + report]
    mov ecx, 14
.Lprint:
    lodsb
    out 0xe9, al
    dec ecx
    jnz .Lprint
    lea eax, [rbx + 16]
.Lhalt:
    mov edx, 0xf4
    out dx, eax                       # QEMU isa-debug-exit
    cli
.Lstopped:
    hlt
    jmp .Lstopped

.ifndef EXTERNAL_CYCLE
.include "kernel/cycle.inc"
.endif
.data
.balign 8
map_size: .quad 0
map_key: .quad 0
stride: .quad 0
descriptor_version: .long 0
# Retain one relocation so the image can be rebased at load time.
.balign 8
image_start_ref: .quad efi_entry
.bss
.balign 16
map_data: .zero 262144
.balign 16
    .zero 16384
stack_top:
