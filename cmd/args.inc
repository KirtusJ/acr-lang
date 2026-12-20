# ARG_UNIT = 2 for Windows UTF-16, 1 for ASCII argument bytes.
# RSI points at a zero-terminated argument, RBX at the mailbox.
# EAX reports success (1) or invalid syntax or range (0).
.macro getunit reg, off=0
.if ARG_UNIT == 2
    movzx \reg, word ptr [rsi + \off * 2]
.else
    movzx \reg, byte ptr [rsi + \off]
.endif
.endm
.ifndef MATCH_ONLY
.Linput:
    xor r8d, r8d
    xor ecx, ecx
    getunit edx
    cmp edx, '-'
    jne .Lloop
    getunit edx, 1
    test edx, edx
    jz .Lempty
    jmp .Linvalid
.Lloop:
    getunit edx
    test edx, edx
    jz .Lcomplete
    cmp ecx, 512
    jae .Linvalid
    sub edx, '0'
    cmp edx, 9
    jbe .Lappend
    add edx, '0'
    or edx, 32
    sub edx, 'a'
    cmp edx, 5
    ja .Linvalid
    add edx, 10
.Lappend:
    shl r8d, 4
    or r8d, edx
    add rsi, ARG_UNIT
    inc ecx
    test ecx, 1
    jnz .Lloop
    mov eax, ecx
    shr eax, 1
    mov byte ptr [rbx + rax + 511], r8b
    jmp .Lloop
.Lcomplete:
    test ecx, ecx
    jz .Linvalid
    test ecx, 1
    jnz .Linvalid
    shr ecx, 1
.Lempty:
    mov [rbx + 500], ecx
    mov eax, 1
    ret
.LparseBudget:
    xor ecx, ecx
    xor eax, eax
    mov r9d, 0xffffffff
.LdecimalLoop:
    getunit edx
    test edx, edx
    jz .Lparsed
    sub edx, '0'
    cmp edx, 9
    ja .Linvalid
    inc ecx
    cmp ecx, 10
    ja .Linvalid
    imul rax, rax, 10
    add rax, rdx
    cmp rax, r9
    ja .Linvalid
    add rsi, ARG_UNIT
    jmp .LdecimalLoop
.Lparsed:
    test ecx, ecx
    jz .Linvalid
    mov [rbx + 504], eax
    mov eax, 1
    ret
.endif
.Lmatch:
    # RCX points to an ASCII literal including its zero terminator.
    getunit edx
    movzx eax, byte ptr [rcx]
    cmp edx, eax
    jne .Linvalid
    add rsi, ARG_UNIT
    inc rcx
    test edx, edx
    jnz .Lmatch
    mov eax, 1
    ret
.Linvalid:
    xor eax, eax
    ret
.LrawName: .asciz "--raw"
.LhelpName: .asciz "--help"
.ifndef MATCH_ONLY
.Lusage: .ascii "Emperor   x86-64   profiles 0 and 1\nUsage: emperor [--raw] FILE.emp [HEX|- [BUDGET]]\n"
.set .LusageSize, . - .Lusage
.Lio: .ascii "emperor: cannot read the program file\n"
.set .LioSize, . - .Lio
.Lconsole: .ascii "emperor: redirect binary output to a file or pipe\n"
.set .LconsoleSize, . - .Lconsole
.endif
