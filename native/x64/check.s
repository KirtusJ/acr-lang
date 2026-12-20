.intel_syntax noprefix
.text

# RCX points at the next unit. EDX counts remaining body bytes.
# R8D tracks initialized registers by their architectural numbers.
.equ INPUTS,  (1 << 1) | (1 << 2) | (1 << 8)
.equ ALLOWED, INPUTS | (1 << 0) | (1 << 10) | (1 << 11)

# Accept REX.W with only R and B variable. Keep the prefix in EAX.
.macro check_rex
    movzx eax, byte ptr [rcx]
    mov r10d, eax
    and r10d, 0xfa
    cmp r10d, 0x48
    jne .Lbad
.endm

# The reg field is read by every supported form, including CMOV's old
# destination. Return the r/m register number in R10D for the caller.
.macro check_modrm offset
    movzx r10d, byte ptr [rcx + \offset]
    cmp r10d, 0xc0
    jb .Lbad
    mov r11d, r10d
    shr r11d, 3
    and r11d, 7
    test al, 4
    jz 1f
    or r11d, 8
1:
    bt r8d, r11d
    jnc .Lbad
    and r10d, 7
    and eax, 1
    lea r10d, [r10 + rax*8]
.endm

# Windows x64 leaf, emx_check(const unsigned char *bytes, unsigned length).
# Return 0 on acceptance, 1 on rejection. Input is read only as data.
.globl emx_check
emx_check:
    test rcx, rcx
    jz .Lbad
    sub edx, 18
    cmp edx, 110                     # unsigned, also catches length < 18
    ja .Lbad

    # Each of the three exits occupies exactly six bytes.
    cmp dword ptr [rcx + rdx], 0x31018949   # store RAX, return 0
    jne .Lbad
    cmp word ptr [rcx + rdx + 4], 0xc3c0
    jne .Lbad
    cmp dword ptr [rcx + rdx + 6], 0x21b8   # return 33
    jne .Lbad
    cmp word ptr [rcx + rdx + 10], 0xc300
    jne .Lbad
    cmp dword ptr [rcx + rdx + 12], 0x25b8  # return 37
    jne .Lbad
    cmp word ptr [rcx + rdx + 16], 0xc300
    jne .Lbad

    mov r8d, INPUTS
.Lunit:
    test edx, edx
    jz .Ldone
    sub edx, 3
    jb .Lbad
    check_rex
    movzx r9d, byte ptr [rcx + 1]
    cmp r9d, 0xb8
    jae .Lmovabs
    check_modrm 2
    add rcx, 3
    cmp r9d, 0x89                    # MOV can initialize a destination
    je .Lwrite
    bt r8d, r10d                     # all other forms read both operands
    jnc .Lbad
    cmp r9d, 0x21                    # AND
    je .Lunit
    cmp r9d, 0x09                    # OR
    je .Lunit
    cmp r9d, 0x31                    # XOR
    je .Lunit
    cmp r9d, 0x39                    # CMP
    je .Lcompare
    cmp r9d, 0x01                    # ADD
    je .Lcarry
    cmp r9d, 0x29                    # SUB
    jne .Lbad

.Lcarry:
    sub edx, 2
    jb .Lbad
    cmp byte ptr [rcx], 0x72
    jne .Lbad
    lea eax, [rdx + 6]              # next IP to return 33
    jmp .Ltarget

.Lcompare:
    sub edx, 2
    jb .Lbad
    movzx eax, byte ptr [rcx]
    cmp eax, 0x72
    jb .Lcmov
    cmp eax, 0x77
    ja .Lbad
    lea eax, [rdx + 12]             # next IP to return 37
.Ltarget:
    # With at most 110 body bytes both displacements are positive rel8.
    cmp byte ptr [rcx + 1], al
    jne .Lbad
    add rcx, 2
    jmp .Lunit

.Lcmov:
    sub edx, 2                      # four bytes total after CMP
    jb .Lbad
    check_rex
    cmp byte ptr [rcx + 1], 0x0f
    jne .Lbad
    movzx r9d, byte ptr [rcx + 2]
    sub r9d, 0x42
    cmp r9d, 5
    ja .Lbad
    check_modrm 3
    bt r8d, r10d
    jnc .Lbad
    add rcx, 4
    jmp .Lunit

.Lmovabs:
    cmp r9d, 0xbf
    ja .Lbad
    cmp eax, 0x49                   # REX.R must be clear
    ja .Lbad
    sub edx, 7                      # ten bytes total, skip the immediate
    jb .Lbad
    sub r9d, 0xb8
    and eax, 1
    lea r10d, [r9 + rax*8]
    add rcx, 10
.Lwrite:
    mov eax, ALLOWED
    bt eax, r10d
    jnc .Lbad
    bts r8d, r10d
    jmp .Lunit

.Ldone:
    test r8d, 1                     # the successful exit reads RAX
    jz .Lbad
    xor eax, eax
    ret
.Lbad:
    mov eax, 1
    ret
