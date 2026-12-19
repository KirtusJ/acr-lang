# Shared PCP-OS and freestanding test executive. Ordinary x64 call interface.
# The assembly is the trusted adapter. Only the decision and jobs run as ACR.
.text
.balign 16
cycle:
    push rbx
    push rdi
    push rsi
    push r12
    push r13
    push r14
    push r15
    sub rsp, 32
    cld
    lea rbx, [rip + mailbox]
    xor r12d, r12d                  # slice
    xor r13d, r13d                  # excluded
    xor r14d, r14d                  # starting cursor
.Lround:
    lea rsi, [rip + schedule]
    lea rdi, [rbx + 1024]
    mov ecx, 248
    rep movsb
    mov dword ptr [rbx + 496], 248
    mov dword ptr [rbx + 500], 3
    mov dword ptr [rbx + 504], 113
    mov [rbx + 512], r14b
    mov byte ptr [rbx + 513], 15
    cmp r12d, 8
    jne .Lready
    mov byte ptr [rbx + 513], 0
.Lready:
    mov [rbx + 514], r13b
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx], 0
    jne .Lbad
    cmp dword ptr [rbx + 12], 2
    jne .Lbad
    cmp dword ptr [rbx + 24], 113
    jne .Lbad
    mov r15, [rbx + 16]
    cmp r15, 8
    ja .Lbad
    # Reference checker in the adapter. It can veto, never select.
    mov eax, r13d
    not eax
    and eax, 15
    cmp r12d, 8
    jne .Lcheck
    xor eax, eax
.Lcheck:
    cmp [rbx + 33], al
    jne .Lbad
    test eax, eax
    jz .Lidle
    mov edx, r14d
    mov ecx, 8
.Lseek:
    bt eax, edx
    jc .Lfound
    inc edx
    and edx, 7
    dec ecx
    jnz .Lseek
    jmp .Lbad
.Lfound:
    cmp edx, r15d
    jne .Lbad
    cmp r15d, 3
    ja .Lbad
    inc edx
    and edx, 7
    movzx r14d, byte ptr [rbx + 32]
    cmp edx, r14d
    jne .Lbad
    mov dword ptr [rbx + 504], 2385
    cmp r15d, 0
    je .Lgcd
    cmp r15d, 2
    je .Lsort
    # Two controlled failures. The same image is used with different budgets.
    lea rsi, [rip + rollback]
    mov ecx, 48
    mov dword ptr [rbx + 500], 0
    cmp r15d, 1
    je .Lrun
    mov dword ptr [rbx + 504], 2
    jmp .Lrun
.Lgcd:
    lea rsi, [rip + gcd]
    mov ecx, 136
    mov dword ptr [rbx + 500], 16
    mov qword ptr [rbx + 512], 84
    mov qword ptr [rbx + 520], 30
    jmp .Lrun
.Lsort:
    lea rsi, [rip + sort]
    mov ecx, 248
    mov dword ptr [rbx + 500], 16
    movabs rax, 0x08090a0b0c0d0e0f
    mov [rbx + 512], rax
    movabs rax, 0x0001020304050607
    mov [rbx + 520], rax
.Lrun:
    mov [rbx + 496], ecx
    lea rdi, [rbx + 1024]
    rep movsb
    mov rcx, rbx
    call engine
    mov eax, [rbx]
    cmp r15d, 0
    je .LgcdResult
    cmp r15d, 2
    je .LsortResult
    mov edx, 37
    mov ecx, 3
    cmp r15d, 1
    je .Ltrap
    mov edx, 32
    mov ecx, 2
.Ltrap:
    cmp eax, edx
    jne .Lbad
    cmp [rbx + 8], ecx
    jne .Lbad
    cmp dword ptr [rbx + 4], 32
    jne .Lbad
    cmp dword ptr [rbx + 12], 0
    jne .Lbad
    cmp qword ptr [rbx + 16], 0
    jne .Lbad
    xor eax, eax
    lea rdi, [rbx + 32]
    mov ecx, 32
    repe scasq
    jne .Lbad
    bts r13d, r15d
    jmp .Lrecord
.LgcdResult:
    test eax, eax
    jnz .Lbad
    cmp qword ptr [rbx + 16], 6
    jne .Lbad
    cmp dword ptr [rbx + 8], 308
    jne .Lbad
    jmp .Lrecord
.LsortResult:
    test eax, eax
    jnz .Lbad
    cmp dword ptr [rbx + 12], 16
    jne .Lbad
    movabs rax, 0x0706050403020100
    cmp [rbx + 32], rax
    jne .Lbad
    movabs rax, 0x0f0e0d0c0b0a0908
    cmp [rbx + 40], rax
    jne .Lbad
    cmp dword ptr [rbx + 8], 1335
    jne .Lbad
.Lrecord:
    lea rdi, [rip + choices]
    lea eax, [r15 + 48]
    mov [rdi + r12], al
    inc r12d
    cmp r12d, 8
    jbe .Lround
    jmp .Lbad
.Lidle:
    cmp r15d, 8
    jne .Lbad
    cmp r12d, 8
    jne .Lbad
    cmp [rbx + 32], r14b
    jne .Lbad
    cmp r13d, 10
    jne .Lbad
    mov byte ptr [rip + choices + 8], 56
    xor eax, eax
    jmp .Lret
.Lbad:
    mov eax, 1
.Lret:
    add rsp, 32
    pop r15
    pop r14
    pop r13
    pop r12
    pop rsi
    pop rdi
    pop rbx
    ret

.balign 16
engine:
.ifdef COMPACT_ENGINE
    .incbin "out/compact.bin"
.else
    .incbin "out/extended.bin"
.endif
schedule:
.ifdef BAD_POLICY
    .incbin "out/ignore.emp"
.else
    .incbin "examples/cursor.emp"
.endif
rollback:
    .incbin "examples/rollback.emp"
gcd:
    .incbin "examples/gcd64.emp"
sort:
    .incbin "examples/sort16.emp"

.data
report:
    .ascii "AL2 "
choices:
    .ascii "_________\n"
.balign 16
mailbox:
    .zero 16384
