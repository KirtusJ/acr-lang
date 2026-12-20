// ACR Lang B0 kernel, compact pass over the exp1 k6 design:
// masked executor, limit-pointer fuel, forbidden-bit validator, no image writes.
// SKIPVAL=1 deletes the validator (fault injection only).
// Size changes against exp1 k6, each instruction-count neutral unless noted:
//   - register file addressed from its own base, no displacement
//   - r[y] loaded once in dispatch (masked index, so always in bounds);
//     costs one instruction on opcodes that do not read r[y] (01, 00, 23)
//   - shared store falls through into dispatch; opcode 02 is the store itself
//   - 32-bit field mask as an immediate; k re-read from the cell where needed
//   - one-byte dispatch entries, handlers aligned to 2
//   - header addressed with 8-bit displacements
// Scratch in result bytes 32..191. Fail-closed result for an impossible state:
// status 9, cell offset, zero steps (not in the spec).

.intel_syntax noprefix
.text
.globl acr_entry

#define R(i)  qword ptr [r10+i*8]
#define P(i)  byte ptr [r10+i+128]
#define LIM1  qword ptr [r10+144]
#define LIM8  qword ptr [r10+152]
#define H(n)  [rbp+n-16]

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
    mov ch, 3                       // ecx = 768
    rep stosq
    lea rbp, [r9+1040]
#if !SKIPVAL
    mov r10d, 1
    xor r11d, r11d
    mov ecx, [r9+496]
    lea esi, [rcx-16]
    cmp esi, 8192
    ja vfail
    inc r10d
    cmp dword ptr H(0), 0x1a5243a7
    jne vfail
    inc r10d
    mov r11b, 4
    cmp byte ptr H(4), 1
    jne vfail
    inc r10d
    inc r11d
    cmp byte ptr H(5), 0
    jne vfail
    inc r10d
    inc r11d
    cmp word ptr H(6), 0
    jne vfail
    mov r11b, 14
    cmp word ptr H(14), 0
    jne vfail
    inc r10d
    mov r11b, 8
    movzx esi, word ptr H(8)
    lea ebx, [rsi-1]
    cmp ebx, 1023
    ja vfail
    lea ebx, [rsi*8+16]
    cmp ebx, ecx
    jne vfail
    inc r10d
    mov r11b, 10
    cmp word ptr H(10), 256
    ja vfail
    inc r10d
    mov r11b, 12
    cmp word ptr H(12), 0
    jne vfail
    lea rsi, [rbp+rsi*8]
    lea rdi, [rip+vtab]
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
    lea rbp, [r9+1040]
    mov r10d, 12
    mov r11d, 10
    movzx ebx, word ptr H(10)
    cmp ebx, [r9+500]
    jne vfail
    inc r10d
    mov r11d, -1
    cmp dword ptr [r9+504], 1048576
    ja vfail
#endif

// ---- executor setup; nothing below relies on the validator for memory safety
    lea r10, [r9+32]
    movzx ebx, word ptr H(10)
    movzx esi, word ptr H(8)
    mov eax, 256
    cmp ebx, eax
    cmova ebx, eax
    mov eax, 1024
    cmp esi, eax
    cmova esi, eax
    mov LIM1, rbx
    xor eax, eax
    sub ebx, 7
    cmovb ebx, eax
    mov LIM8, rbx
    mov r8, rbp
    mov ecx, [r9+504]
    cmp esi, ecx
    cmova esi, ecx
    lea r11, [r8+rsi*8]
    lea rdi, [rip+jtab]
    jmp next

// ---- dispatch table: (handler - jtab) / 2, 64 slots for a 6-bit opcode
// jtab and every handler entry sit on even addresses, or the halved offsets lie
#define J(h) .byte (h - jtab) / 2
    .balign 2
jtab:
    J(h_ret)
    J(h_li)
    J(store)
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
    .rept 28
    J(h_bad)
    .endr
jtab_end:

// ---- rdx = x, rbx = y, rsi = z, rax = r[y] ----
store:
    mov R(rdx), rax
next:
    cmp r8, r11
    jae tlimit
    mov eax, [r8]
    add r8, 8
    and eax, 0x0f0f0f3f
    movzx ecx, al
    movzx edx, ah
    shr eax, 16
    movzx ebx, al
    movzx esi, ah
    mov rax, R(rbx)
    movzx ecx, byte ptr [rdi+rcx]
    lea rcx, [rdi+rcx*2]
    jmp rcx

    .balign 2
h_li:
    mov eax, [r8-4]
    jmp store
    .balign 2
h_hi:
    mov eax, eax
    mov ecx, [r8-4]
    shl rcx, 32
    or rax, rcx
    jmp store
    .balign 2
h_sel:
    cmp P(rsi), 0
    je next
    jmp store
    .balign 2
h_get8:
    cmp rax, LIM1
    jae t36
    movzx eax, byte ptr [r9+rax+512]
    jmp store
    .balign 2
h_get64:
    cmp rax, LIM8
    jae t36
    mov rax, [r9+rax+512]
    jmp store
    .balign 2
h_add:
    add rax, R(rsi)
    jnc store
t33:
    mov cl, 33
    jmp trapc
    .balign 2
h_sub:
    sub rax, R(rsi)
    jnc store
    jmp t33
    .balign 2
h_mul:
    mov ecx, edx
    mul R(rsi)
    jc t33
    mov R(rcx), rax
    jmp next
    .balign 2
h_div:
    mov rcx, R(rsi)
    test rcx, rcx
    jz t34
    mov esi, edx
    xor edx, edx
    div rcx
    mov R(rsi), rax
    jmp next
    .balign 2
h_mod:
    mov rcx, R(rsi)
    test rcx, rcx
    jz t34
    mov esi, edx
    xor edx, edx
    div rcx
    mov R(rsi), rdx
    jmp next
    .balign 2
h_and:
    and rax, R(rsi)
    jmp store
    .balign 2
h_or:
    or rax, R(rsi)
    jmp store
    .balign 2
h_xor:
    xor rax, R(rsi)
    jmp store
    .balign 2
h_shl:
    mov rcx, R(rsi)
    cmp rcx, 64
    jae t35
    mov rbx, rax
    shl rax, cl
    mov rsi, rax
    shr rsi, cl
    cmp rsi, rbx
    je store
    jmp t33
    .balign 2
h_shr:
    mov rcx, R(rsi)
    cmp rcx, 64
    jae t35
    shr rax, cl
    jmp store
    .balign 2
h_eq:
    cmp rax, R(rsi)
    sete P(rdx)
    jmp next
    .balign 2
h_lt:
    cmp rax, R(rsi)
    setb P(rdx)
    jmp next
    .balign 2
h_req:
    cmp P(rdx), 0
    jne next
    mov cl, 37
    jmp trapc
    .balign 2
h_ret:
    mov rdx, R(rdx)
    xor ecx, ecx
    mov r11d, -1
    jmp xspent
    .balign 2
h_bad:
    sub r8, 8
fault0:
    mov r11d, r8d
    sub r11d, r9d
    sub r11d, 1024
    mov r10d, 9
    jmp vfail
t34:
    mov cl, 34
    jmp trapc
t35:
    mov cl, 35
    jmp trapc
t36:
    mov cl, 36
trapc:
    movzx ecx, cl
    sub r8, 8
    jmp 1f
tlimit:
    mov rax, r8
    sub rax, rbp
    shr rax, 3
    cmp eax, [r9+504]
    jne fault0
    mov ecx, 32
1:  mov r11d, r8d
    sub r11d, r9d
    sub r11d, 1024
    xor edx, edx
    cmp ecx, 32
    je xspent
    add r8, 8
xspent:
    sub r8, rbp
    shr r8, 3
    jmp finish
vfail:
    mov ecx, r10d
    xor r8d, r8d
    xor edx, edx
finish:
    mov [r9], ecx
    mov [r9+4], r11d
    mov [r9+8], r8d
    mov [r9+16], rdx
    lea rdi, [r9+32]
    mov ecx, 20
    xor eax, eax
    rep stosq
    mov rbx, [rsp+8]
    mov rsi, [rsp+16]
    mov rdi, [rsp+24]
    mov rbp, [rsp+32]
    ret
code_end:

#if !SKIPVAL
    .balign 8
vtab:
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
vtab_end:
#endif
