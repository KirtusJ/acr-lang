# Additional tests run by the guest after the imported comparisons.
# Two byte inputs expanded to two words. Compute the GCD independently
# by subtraction, avoiding the ACR program's modulo instruction.
    lea rsi, [rip + gcd64]
    mov ecx, 136
    lea rdi, [rbx + 1024]
    rep movsb
    mov dword ptr [rbx + 496], 136
    mov dword ptr [rbx + 500], 16
    mov dword ptr [rbx + 504], 680
    xor r15d, r15d
.LgcdPair:
    movzx eax, r15b
    mov [rbx + 512], rax
    mov edx, r15d
    shr edx, 8
    mov [rbx + 520], rdx
    test edx, edx
    jz .LgcdAnswer
    test eax, eax
    jnz .LgcdSubtract
    mov eax, edx
    jmp .LgcdAnswer
.LgcdSubtract:
    cmp eax, edx
    je .LgcdAnswer
    ja .LgcdLeft
    sub edx, eax
    jmp .LgcdSubtract
.LgcdLeft:
    sub eax, edx
    jmp .LgcdSubtract
.LgcdAnswer:
    mov r12d, eax
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx], 0
    jne .failure
    cmp dword ptr [rbx + 24], 680
    jne .failure
    cmp [rbx + 16], r12
    jne .failure
    inc r15d
    cmp r15d, 65536
    jb .LgcdPair

# All 16-bit patterns expanded to 16 bytes. Count inversions and ones as
# the data are produced. Check output bytes without a reference sort.
    lea rsi, [rip + sort16]
    mov ecx, 248
    lea rdi, [rbx + 1024]
    rep movsb
    mov dword ptr [rbx + 496], 248
    # The compact and direct validator fixtures have different input lengths.
.ifdef COMPACT
    mov dword ptr [rbx + 500], 16
.endif
    mov dword ptr [rbx + 504], 2385
    xor r15d, r15d
.LsortBits:
    xor ecx, ecx
    xor r12d, r12d
    xor r13d, r13d
.Lunpack:
    bt r15d, ecx
    setc byte ptr [rbx + 512 + rcx]
    jc .Lone
    add r13d, r12d
    jmp .Lnext
.Lone:
    inc r12d
.Lnext:
    inc ecx
    cmp ecx, 16
    jb .Lunpack
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx], 0
    jne .failure
    cmp dword ptr [rbx + 12], 16
    jne .failure
    cmp dword ptr [rbx + 24], 2385
    jne .failure
    lea eax, [r13 + 2*r13 + 975]
    cmp [rbx + 8], eax
    jne .failure
    xor ecx, ecx
.Lsorted:
    lea eax, [r12 + rcx]
    cmp eax, 16
    setae al
    cmp [rbx + 32 + rcx], al
    jne .failure
    inc ecx
    cmp ecx, 16
    jb .Lsorted
    inc r15d
    cmp r15d, 65536
    jb .LsortBits
