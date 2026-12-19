# Standalone test application for the PCP-OS Research ABI.
# The host supplies reviewed immutable fixtures. Only the .emp and input bytes
# and their request lengths are treated as untrusted by the language.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea rbx, [rip + box]
    lea r12, [rip + suite]
    lea r13, [r12 + 4]
    xor r14d, r14d
.fixture:
    cmp r14d, [r12]
    jae .sweep
    mov rdi, rbx
    mov eax, 0xa5a5a5a5
    mov ecx, 4096
    rep stosd
    mov esi, [r13]
    add rsi, r12
    lea rdi, [rbx + 1024]
    mov ecx, [r13 + 4]
    mov [rbx + 496], ecx
    mov edx, 8208
    cmp ecx, edx
    cmova ecx, edx
    rep movsb
    mov esi, [r13 + 8]
    add rsi, r12
    lea rdi, [rbx + 512]
    mov ecx, [r13 + 12]
    mov [rbx + 500], ecx
    mov edx, 256
    cmp ecx, edx
    cmova ecx, edx
    rep movsb
    mov eax, [r13 + 16]
    mov [rbx + 504], eax
    mov rcx, rbx
    call engine
    mov esi, [r13 + 20]
    add rsi, r12
    mov rdi, rbx
.ifdef EXTENDED
    mov ecx, 288
.else
    mov ecx, 24
.endif
    repe cmpsb
    jne .failure
    xor eax, eax
.ifndef EXTENDED
    mov ecx, 264
    repe scasb
    jne .failure
.endif
    lea rdi, [rbx + 10240]
    mov ecx, 768
    repe scasq
    jne .failure
    add r13, 24
    inc r14d
    jmp .fixture

.sweep:
.ifdef EXTENDED
    .include "pcpos/sweeps.inc"
.endif
    # Sweep all successor inputs. Count zeroes and require the sole one at 255.
    lea rsi, [rip + successor]
    mov ecx, 72
    lea rdi, [rbx + 1024]
    rep movsb
    mov dword ptr [rbx + 496], 72
    mov dword ptr [rbx + 500], 1
    mov dword ptr [rbx + 504], 7
    xor r15d, r15d
.successor:
    mov [rbx + 512], r15b
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx], 0
    jne .failure
    cmp dword ptr [rbx + 8], 7
    jne .failure
    xor eax, eax
    cmp r15d, 255
    setb al
    cmp [rbx + 16], rax
    jne .failure
    inc r15d
    cmp r15d, 256
    jb .successor

    # Emit each accepted pair. No copy of the expected set in the guest.
    lea rsi, [rip + prefix]
    mov ecx, 192
    lea rdi, [rbx + 1024]
    rep movsb
    mov dword ptr [rbx + 496], 192
    mov dword ptr [rbx + 500], 2
    mov dword ptr [rbx + 504], 22
    xor r15d, r15d
    lea r12, [rip + pairs]
    lea r13, [rip + hex]
.pair:
    mov eax, r15d
    xchg al, ah
    mov [rbx + 512], ax
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx], 0
    jne .failure
    cmp dword ptr [rbx + 4], -1
    jne .failure
    cmp dword ptr [rbx + 8], 22
    jne .failure
    cmp qword ptr [rbx + 16], 1
    ja .failure
    jb .skip
    lea rax, [rip + pairs + 512 - 5]
    cmp r12, rax
    ja .failure
    mov byte ptr [r12], 32
    inc r12
    mov ecx, 12
.digit:
    mov eax, r15d
    shr eax, cl
    and eax, 15
    mov al, [r13 + rax]
    mov [r12], al
    inc r12
    sub ecx, 4
    jns .digit
.skip:
    inc r15d
    cmp r15d, 65536
    jb .pair
    mov byte ptr [r12], 10
    inc r12
    lea rsi, [rip + report]
    mov rdx, r12
    sub rdx, rsi
    xor r15d, r15d
    jmp .write
.failure:
    lea rsi, [rip + fail]
    mov edx, 9
    mov r15d, 1
.write:
    mov eax, 1
    mov edi, 1
    syscall
    test rax, rax
    jle .error
    cmp rax, rdx
    ja .error
    add rsi, rax
    sub rdx, rax
    jnz .write
    mov edi, r15d
    jmp .exit
.error:
    mov edi, 2
.exit:
    mov eax, 60
    syscall
    ud2

.balign 16
engine:
.ifdef EXTENDED
.ifdef COMPACT
    .incbin "out/compact.bin"
.else
    .incbin "out/extended.bin"
.endif
.else
    .incbin "out/engine.bin"
.endif
hex:
    .ascii "0123456789abcdef"
fail:
.ifdef EXTENDED
    .ascii "AL1 FAIL\n"
.else
    .ascii "AL0 FAIL\n"
.endif
successor:
    .incbin "examples/successor.emp"
prefix:
    .incbin "examples/prefix.emp"
.ifdef EXTENDED
gcd64:
    .incbin "examples/gcd64.emp"
sort16:
    .incbin "examples/sort16.emp"
.endif
suite:
.ifdef EXTENDED
    .incbin "out/suite1.bin"
.else
    .incbin "out/suite.bin"
.endif
.data
report:
.ifdef EXTENDED
.ifdef COMPACT
    .ascii "AL3 GCD8 SORTBITS PAIRS"
.else
    .ascii "AL1 GCD8 SORTBITS PAIRS"
.endif
.else
    .ascii "AL0 PAIRS"
.endif
pairs:
    .zero 512
.balign 16
box:
    .zero 16384
