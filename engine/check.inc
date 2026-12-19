# Shape predicate for a single cell. Byte 0 in the table has a flag
# in bit 7. It cannot intersect any supported opcode (< 0x80).
# Bytes 1..3 mark forbidden bits of x, y and z.
.validate:
    movzx ecx, byte ptr [rbp + rsi]
    mov edx, esi
    cmp ecx, 0x23
    jbe .Llookup
    cmp ecx, 0x45
    ja .Lunknown
    cmp byte ptr [rbp + 5], 0
    je .Lunknown
.Llookup:
    mov r8d, [rdi + rcx*4]
    cmp r8d, -1
    je .Lunknown
    lea r9d, [rsi + 8]
    test ecx, ecx
    jz .Lfinal
    cmp r9d, r12d
    je .Lplacement
.Lfields:
    test [rbp + rsi], r8d
    jnz .LfieldFault
    test r8b, 0x80
    jnz .Lchecked
    cmp dword ptr [rbp + rsi + 4], 0
    jne .LimmediateFault
.Lchecked:
    cmp byte ptr [rbp + 5], 0
    je .advance
    # RETURN and delimiters need the full structural check, including
    # the nonzero repeat cap. Ordinary cells add one to this frame.
    test ecx, ecx
    jz .block
    cmp ecx, 0x30
    jae .block
    mov eax, [rbx + 10392]
    shl eax, 5
    inc dword ptr [rbx + rax + 10400]
    cmp dword ptr [rbx + rax + 10400], 1048576
    ja .Lexpensive
.advance:
    mov esi, r9d
    cmp esi, r12d
    jb .validate
    jmp .LcheckedAll
.Lfinal:
    cmp r9d, r12d
    je .Lfields
.Lplacement:
    mov eax, 10
    jmp .finish
.Lunknown:
    mov eax, 9
    jmp .finish
.LfieldFault:
    and r8d, [rbp + rsi]
    bsf eax, r8d               # nonzero by the preceding test and stable image
    shr eax, 3
    add edx, eax
    mov eax, 11
    jmp .finish
.LimmediateFault:
    add edx, 4
    mov eax, 11
    jmp .finish
.LcheckedAll:
