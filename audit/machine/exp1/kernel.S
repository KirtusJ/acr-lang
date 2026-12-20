// ACR Lang B0 kernel experiments. x86-64, position independent, no relocations.
// One source, several configurations (see build.py):
//   MASK    0  executor trusts the validator for opcode and index ranges
//           1  executor masks opcode (6 bits) and indices (4 bits); every
//              dispatch slot is populated; N and L are clamped at setup
//   FUEL    0  per-cell countdown
//           1  per-cell compare of the cell pointer against a limit pointer
//           2  sentinel opcode byte written at the limit cell, restored on exit
//   FASTV   0  validator compares each field with a per-opcode limit
//           1  validator tests each cell against a per-opcode forbidden-bit mask
//   SKIPVAL 1  FAULT INJECTION ONLY: the whole validator is bypassed
// Scratch state lives in result bytes 32..191, which must be zero on return
// anyway. Non-normative fail-closed result for an executor-detected impossible
// state: status 9, cell offset, zero steps.

.intel_syntax noprefix
.text
.globl acr_entry

#define R(i)  qword ptr [r9+i*8+32]
#define P(i)  byte ptr [r9+i+160]
#define LIM1  qword ptr [r9+176]
#define LIM8  qword ptr [r9+184]

#if MASK
#define SENT 0x3f
#else
#define SENT 0x24
#endif

#if FUEL == 2
#define RESTORE mov byte ptr [r11], bpl
#else
#define RESTORE
#endif

acr_entry:
    mov [rsp+8], rbx
    mov [rsp+16], rsi
    mov [rsp+24], rdi
    mov [rsp+32], rbp
    mov r9, rcx
    xor eax, eax
    mov rdi, r9
    mov ecx, 36
    rep stosq
    lea rdi, [r9+10240]
    mov ecx, 768
    rep stosq
#if !SKIPVAL
    mov r10d, 1
    xor r11d, r11d
    mov ecx, [r9+496]
    lea esi, [rcx-16]
    cmp esi, 8192
    ja vfail
    inc r10d
    cmp dword ptr [r9+1024], 0x1a5243a7
    jne vfail
    inc r10d
    mov r11b, 4
    cmp byte ptr [r9+1028], 1
    jne vfail
    inc r10d
    inc r11d
    cmp byte ptr [r9+1029], 0
    jne vfail
    inc r10d
    inc r11d
    cmp word ptr [r9+1030], 0
    jne vfail
    mov r11b, 14
    cmp word ptr [r9+1038], 0
    jne vfail
    inc r10d
    mov r11b, 8
    movzx esi, word ptr [r9+1032]
    lea ebx, [rsi-1]
    cmp ebx, 1023
    ja vfail
    lea ebx, [rsi*8+16]
    cmp ebx, ecx
    jne vfail
    inc r10d
    mov r11b, 10
    cmp word ptr [r9+1034], 256
    ja vfail
    inc r10d
    mov r11b, 12
    cmp word ptr [r9+1036], 0
    jne vfail
    lea rbp, [r9+1040]
    lea rsi, [rbp+rsi*8]
    lea rdi, [rip+vtab]
#if FASTV
    lea r8, [rsi-8]
    cmp rbp, r8
    jae vdiag
vfast:
    mov rax, [rbp]
    movzx ecx, al
    lea edx, [rcx-1]
    cmp edx, 0x22
    ja vdiag
    test rax, [rdi+rcx*8]
    jnz vdiag
    add rbp, 8
    cmp rbp, r8
    jb vfast
vdiag:
    mov r11d, ebp
    sub r11d, r9d
    sub r11d, 1024
    mov rax, [rbp]
    movzx ecx, al
    mov r10d, 9
    cmp ecx, 0x23
    ja vfail
    mov rbx, [rdi+rcx*8]
    cmp rbx, -1
    je vfail
    inc r10d
    lea rdx, [rbp+8]
    cmp rdx, rsi
    sete dl
    test ecx, ecx
    setz cl
    cmp cl, dl
    jne vfail
    inc r10d
    and rax, rbx
    jz 1f
    bsf rax, rax
    shr eax, 3
    cmp eax, 4
    jbe 2f
    mov eax, 4
2:  add r11d, eax
    jmp vfail
1:  add rbp, 8
    cmp rbp, rsi
    jb vdiag
#else
vloop:
    mov r11d, ebp
    sub r11d, r9d
    sub r11d, 1024
    mov rax, [rbp]
    movzx ecx, al
    mov r10d, 9
    cmp ecx, 0x23
    ja vfail
    mov ebx, [rdi+rcx*4]
    test ebx, ebx
    jz vfail
    inc r10d
    lea rdx, [rbp+8]
    cmp rdx, rsi
    sete dl
    test ecx, ecx
    setz cl
    cmp cl, dl
    jne vfail
    inc r10d
    shr rax, 8
    inc r11d
    cmp al, bl
    jae vfail
    inc r11d
    cmp ah, bh
    jae vfail
    shr rax, 16
    shr ebx, 16
    inc r11d
    cmp al, bl
    jae vfail
    inc r11d
    test bh, bh
    jnz 1f
    shr rax, 8
    jnz vfail
1:  add rbp, 8
    cmp rbp, rsi
    jb vloop
#endif
    mov r10d, 12
    mov r11d, 10
    movzx ebx, word ptr [r9+1034]
    cmp ebx, [r9+500]
    jne vfail
    inc r10d
    mov r11d, -1
    cmp dword ptr [r9+504], 1048576
    ja vfail
#endif

// ---- executor setup ----
    movzx ebx, word ptr [r9+1034]
    movzx esi, word ptr [r9+1032]
    mov ecx, [r9+504]
#if MASK
    mov eax, 256
    cmp ebx, eax
    cmova ebx, eax
    mov eax, 1024
    cmp esi, eax
    cmova esi, eax
#endif
    mov LIM1, rbx
    xor eax, eax
    sub ebx, 7
    cmovb ebx, eax
    mov LIM8, rbx
    lea r8, [r9+1040]
    lea rdi, [rip+jtab]
#if MASK
    movabs r10, 0xffffffff0f0f0f3f
#endif
#if FUEL == 0
    mov r11d, ecx
#else
    cmp esi, ecx
    cmova esi, ecx
    lea r11, [r8+rsi*8]
#endif
#if FUEL == 2
    movzx ebp, byte ptr [r11]
    mov byte ptr [r11], SENT
#endif

// ---- dispatch: rdx = x, rbx = y, rsi = z, rax = cell >> 16 ----
next:
#if FUEL == 0
    sub r11d, 1
    jb tfuel
#elif FUEL == 1
    cmp r8, r11
    jae tlimit
#endif
    mov rax, [r8]
    add r8, 8
#if MASK
    and rax, r10
#endif
    movzx ecx, al
    movzx edx, ah
    shr rax, 16
    movzx ebx, al
    movzx esi, ah
    movsx rcx, word ptr [rdi+rcx*2]
    add rcx, rdi
    jmp rcx

h_li:
    shr rax, 16
    mov R(rdx), rax
    jmp next
h_hi:
    shr rax, 16
    shl rax, 32
    mov ecx, dword ptr [r9+rbx*8+32]
    or rax, rcx
    mov R(rdx), rax
    jmp next
h_sel:
    cmp P(rsi), 0
    je next
h_mov:
    mov rax, R(rbx)
    mov R(rdx), rax
    jmp next
h_get8:
    mov rax, R(rbx)
    cmp rax, LIM1
    jae t36
    movzx eax, byte ptr [r9+rax+512]
    mov R(rdx), rax
    jmp next
h_get64:
    mov rax, R(rbx)
    cmp rax, LIM8
    jae t36
    mov rax, [r9+rax+512]
    mov R(rdx), rax
    jmp next
h_add:
    mov rax, R(rbx)
    add rax, R(rsi)
    jc t33
    mov R(rdx), rax
    jmp next
h_sub:
    mov rax, R(rbx)
    sub rax, R(rsi)
    jc t33
    mov R(rdx), rax
    jmp next
h_mul:
    mov ecx, edx
    mov rax, R(rbx)
    mul R(rsi)
    jc t33
    mov R(rcx), rax
    jmp next
h_div:
    mov rcx, R(rsi)
    test rcx, rcx
    jz t34
    mov esi, edx
    mov rax, R(rbx)
    xor edx, edx
    div rcx
    mov R(rsi), rax
    jmp next
h_mod:
    mov rcx, R(rsi)
    test rcx, rcx
    jz t34
    mov esi, edx
    mov rax, R(rbx)
    xor edx, edx
    div rcx
    mov R(rsi), rdx
    jmp next
h_and:
    mov rax, R(rbx)
    and rax, R(rsi)
    mov R(rdx), rax
    jmp next
h_or:
    mov rax, R(rbx)
    or rax, R(rsi)
    mov R(rdx), rax
    jmp next
h_xor:
    mov rax, R(rbx)
    xor rax, R(rsi)
    mov R(rdx), rax
    jmp next
h_shl:
    mov rcx, R(rsi)
    cmp rcx, 64
    jae t35
    mov rax, R(rbx)
    mov rbx, rax
    shl rax, cl
    mov rsi, rax
    shr rsi, cl
    cmp rsi, rbx
    jne t33
    mov R(rdx), rax
    jmp next
h_shr:
    mov rcx, R(rsi)
    cmp rcx, 64
    jae t35
    mov rax, R(rbx)
    shr rax, cl
    mov R(rdx), rax
    jmp next
h_eq:
    mov rax, R(rbx)
    cmp rax, R(rsi)
    sete P(rdx)
    jmp next
h_lt:
    mov rax, R(rbx)
    cmp rax, R(rsi)
    setb P(rdx)
    jmp next
h_req:
    cmp P(rdx), 0
    jne next
    mov r10b, 37
    jmp trapc
t33:
    mov r10b, 33
    jmp trapc
t34:
    mov r10b, 34
    jmp trapc
t35:
    mov r10b, 35
    jmp trapc
t36:
    mov r10b, 36
trapc:
    RESTORE
    movzx r10d, r10b
    mov r11d, r8d
    sub r11d, r9d
    sub r11d, 1032
    xor edx, edx
    jmp xspent
h_ret:
    RESTORE
    mov rdx, R(rdx)
    xor r10d, r10d
    mov r11d, -1
xspent:
    sub r8, r9
    sub r8, 1040
    shr r8, 3
    jmp finish

#if FUEL == 2
h_sent:
    sub r8, 8
    cmp r8, r11
    jne fault0
#endif
#if FUEL != 0
tlimit:
    mov rax, r8
    sub rax, r9
    sub rax, 1040
    shr rax, 3
    cmp eax, [r9+504]
    jne fault0
#endif
tfuel:
    RESTORE
    mov r10d, 32
    mov r11d, r8d
    sub r11d, r9d
    sub r11d, 1024
    xor edx, edx
    jmp xspent

h_bad:
    sub r8, 8
fault0:
    RESTORE
    mov r10d, 9
    mov r11d, r8d
    sub r11d, r9d
    sub r11d, 1024
vfail:
    xor r8d, r8d
    xor edx, edx
finish:
    lea rdi, [r9+32]
    mov ecx, 20
    xor eax, eax
    rep stosq
    mov [r9], r10d
    mov [r9+4], r11d
    mov [r9+8], r8d
    mov [r9+16], rdx
    mov rbx, [rsp+8]
    mov rsi, [rsp+16]
    mov rdi, [rsp+24]
    mov rbp, [rsp+32]
    ret
code_end:

// ---- tables (hand-written from spec/0.md, checked against the oracle) ----
#define J(h) .word h - jtab
    .balign 8
jtab:
    J(h_ret)
    J(h_li)
    J(h_mov)
    J(h_hi)
    J(h_get8)
    J(h_get64)
    .rept 10
    J(h_bad)
    .endr
    J(h_add)
    J(h_sub)
    J(h_mul)
    J(h_div)
    J(h_mod)
    J(h_and)
    J(h_or)
    J(h_xor)
    J(h_shl)
    J(h_shr)
    .rept 6
    J(h_bad)
    .endr
    J(h_eq)
    J(h_lt)
    J(h_sel)
    J(h_req)
#if MASK
    .rept 27
    J(h_bad)
    .endr
#if FUEL == 2
    J(h_sent)
#else
    J(h_bad)
#endif
#else
#if FUEL == 2
    J(h_sent)
#endif
#endif
jtab_end:

#if !SKIPVAL
    .balign 8
vtab:
#if FASTV
// forbidden bits per opcode over the 64-bit little-endian cell
#define KZ 0xffffffff00000000
#define X16 0x000000000000f000
#define X8  0x000000000000f800
#define Y16 0x0000000000f00000
#define Y0  0x0000000000ff0000
#define Z16 0x00000000f0000000
#define Z8  0x00000000f8000000
#define Z0  0x00000000ff000000
    .quad X16|Y0|Z0|KZ
    .quad X16|Y0|Z0
    .quad X16|Y16|Z0|KZ
    .quad X16|Y16|Z0
    .quad X16|Y16|Z0|KZ
    .quad X16|Y16|Z0|KZ
    .rept 10
    .quad -1
    .endr
    .rept 10
    .quad X16|Y16|Z16|KZ
    .endr
    .rept 6
    .quad -1
    .endr
    .quad X8|Y16|Z16|KZ
    .quad X8|Y16|Z16|KZ
    .quad X16|Y16|Z8|KZ
    .quad X8|Y0|Z0|KZ
#else
// exclusive limits x, y, z and a k-unrestricted flag; all zero = unknown
#define V(x,y,z,k) .byte x, y, z, k
    V(16,1,1,0)
    V(16,1,1,1)
    V(16,16,1,0)
    V(16,16,1,1)
    V(16,16,1,0)
    V(16,16,1,0)
    .rept 10
    V(0,0,0,0)
    .endr
    .rept 10
    V(16,16,16,0)
    .endr
    .rept 6
    V(0,0,0,0)
    .endr
    V(8,16,16,0)
    V(8,16,16,0)
    V(16,16,8,0)
    V(8,1,1,0)
#endif
vtab_end:
#endif
