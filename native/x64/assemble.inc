# Private assembler for the Windows CLI. Never jumps to input.
# RSI scans source. RDI writes at most 128 bytes including prefix and exits.
# R14 indexes pending forward branches. R15 marks the final directive.
# Input has a trailing zero in allocated storage. Interior NULs are invalid.
.section .rdata,"dr"
.macro keyword name, value
    .ascii "\name"
    .zero 8 - (. - 1b)
    .byte \value
    .balign 16
1:
.endm
.balign 16
.Lmnemonics:
1:
    keyword mov,    0x89
    keyword movabs, 0xb8
    keyword and,    0x21
    keyword or,     0x09
    keyword xor,    0x31
    keyword add,    0x01
    keyword sub,    0x29
    keyword cmp,    0x39
    keyword cmovb,  0x42
    keyword cmovae, 0x43
    keyword cmove,  0x44
    keyword cmovne, 0x45
    keyword cmovbe, 0x46
    keyword cmova,  0x47
    keyword jb,     0x72
    keyword jae,    0x73
    keyword je,     0x74
    keyword jne,    0x75
    keyword jbe,    0x76
    keyword ja,     0x77
    keyword jc,     0xfe
    keyword publish,0xfd
    keyword commit, 0xff
    .quad 0,0
.Lregs:
1:
    keyword rax, 0
    keyword rcx, 1
    keyword rdx, 2
    keyword r8,  8
    keyword r10, 10
    keyword r11, 11
    .quad 0,0
.LrejectWord: .ascii "reject\0\0"
.LcarryWord:  .ascii "overflow"
.text

.seh_proc .Lassemble
.Lassemble:
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
    lea rsi, [rip+input]
    mov ecx, [rip+size]
    mov dword ptr [rip+line], 1
    xor r14d, r14d
    xor r15d, r15d
    lea rbx, [rip+body]
    mov rdi, rbx
    cmp byte ptr [rip+sharedMode], 0
    je .Lscan
    mov word ptr [rdi], 0x8b4d       # mov r11,[r9]
    mov byte ptr [rdi+2], 0x19
    add rdi, 3
.Lscan:
    # Only printable ASCII, tabs, LF and CRLF, even in comments.
    xor edx, edx
.Lascii:
    cmp edx, ecx
    jae .Lline
    movzx eax, byte ptr [rsi+rdx]
    inc edx
    cmp eax, 10
    je .LseenLF
    cmp eax, 9
    je .Lascii
    cmp eax, 13
    jne .Lprintable
    cmp byte ptr [rsi+rdx], 10
    jne .LbadSource
    jmp .Lascii
.LseenLF:
    inc dword ptr [rip+line]
    jmp .Lascii
.Lprintable:
    sub eax, 32
    cmp eax, 94
    ja .LbadSource
    jmp .Lascii
.Lline:
    mov dword ptr [rip+line], 1
.LnextLine:
    call .Lskip
    test al, al
    jz .LdoneSource
    cmp al, '#'
    je .Lcomment
    cmp al, 13
    je .LendLine
    cmp al, 10
    je .LendLine
    test r15d, r15d
    jnz .LbadSource
    lea r8, [rip+.Lmnemonics]
    call .Llookup
    cmp eax, -1
    je .LbadSource
    mov ebp, eax
    cmp eax, 0xff
    je .Lcommit
    cmp eax, 0xfd
    je .Lpublish
    cmp eax, 0xfe
    je .LcarryBranch
    cmp eax, 0x72
    jb .Loperands
    cmp eax, 0x77
    ja .Loperands
    call .Lword
    cmp rax, [rip+.LrejectWord]
    jne .LbadSource
    mov edx, 12
    jmp .Lbranch
.LcarryBranch:
    call .Lword
    cmp rax, [rip+.LcarryWord]
    jne .LbadSource
    mov ebp, 0x72
    mov edx, 6
.Lbranch:
    # Every branch occupies two bytes, even before the grammar check.
    # At most 56 sites fit through the length guard, including a failing one.
    mov eax, ebp
    stosb
    mov rax, rdi
    sub rax, rbx
    lea rcx, [rip+fixups]
    mov [rcx+r14], al
    inc r14d
    mov eax, edx
    stosb
    jmp .Lafter
.Lcommit:
    cmp byte ptr [rip+sharedMode], 0
    jne .LbadSource
    jmp .Lmark
.Lpublish:
    cmp byte ptr [rip+sharedMode], 0
    je .LbadSource
.Lmark:
    inc r15d
    jmp .Lafter

.Loperands:
    lea r8, [rip+.Lregs]
    call .Llookup
    cmp eax, -1
    je .LbadSource
    mov r12d, eax
    call .Lskip
    cmp al, ','
    jne .LbadSource
    inc rsi
    cmp ebp, 0xb8
    je .Limmediate
    lea r8, [rip+.Lregs]
    call .Llookup
    cmp eax, -1
    je .LbadSource
    # Most operations use r/m as destination. CMOV uses reg.
    mov edx, eax
    cmp ebp, 0x42
    jb .Lordinary
    cmp ebp, 0x47
    ja .Lordinary
    xchg edx, r12d
.Lordinary:
    mov eax, edx
    and eax, 8
    shr eax, 1
    mov ecx, r12d
    shr ecx, 3
    or eax, ecx
    or eax, 0x48
    stosb
    cmp ebp, 0x42
    jb .Lop
    cmp ebp, 0x47
    ja .Lop
    mov al, 0x0f
    stosb
.Lop:
    mov eax, ebp
    stosb
    and r12d, 7
    and edx, 7
    lea eax, [r12+rdx*8+0xc0]
    stosb
    jmp .Lafter

.Limmediate:
    call .Lskip
    cmp word ptr [rsi], 0x7830
    jne .LbadSource
    add rsi, 2
    xor r8d, r8d
    xor ecx, ecx
.LhexLoop:
    movzx eax, byte ptr [rsi]
    sub eax, '0'
    cmp eax, 9
    jbe .LdigitOK
    sub eax, 'a'-'0'
    cmp eax, 5
    ja .LhexEnd
    add eax, 10
.LdigitOK:
    inc ecx
    cmp ecx, 16
    ja .LbadSource
    shl r8, 4
    or r8, rax
    inc rsi
    jmp .LhexLoop
.LhexEnd:
    test ecx, ecx
    jz .LbadSource
    mov eax, r12d
    shr eax, 3
    or al, 0x48
    stosb
    mov eax, r12d
    and eax, 7
    or al, 0xb8
    stosb
    mov rax, r8
    stosq
.Lafter:
    mov rax, rdi
    sub rax, rbx
    cmp rax, 110
    ja .LbadSource
    call .Lskip
    cmp al, '#'
    jne .LendLine
.Lcomment:
    mov al, [rsi]
    test al, al
    jz .LdoneSource
    cmp al, 10
    je .LendLine
    inc rsi
    jmp .Lcomment
.LendLine:
    test al, al
    jz .LdoneSource
    cmp al, 13
    jne .Llf
    inc rsi
.Llf:
    cmp byte ptr [rsi], 10
    jne .LbadSource
    inc dword ptr [rip+line]
    inc rsi
    jmp .LnextLine
.LbadSource:
    xor eax, eax
    add rsp, 40
    ret

.LdoneSource:
    test r15d, r15d
    jz .LbadSource
    lea rsi, [rip+fixups]
    mov rdx, rdi
    sub rdx, rbx
    cmp byte ptr [rip+sharedMode], 0
    je .Lfix
    cmp edx, 98                      # snapshot prefix + 95 body bytes
    ja .LbadSource
    add edx, 12                      # shared exits are 12 bytes farther
.Lfix:
    test r14d, r14d
    jz .Lfinish
    dec r14d
    movzx eax, byte ptr [rsi+r14]
    mov ecx, edx
    sub ecx, eax
    dec ecx
    add [rbx+rax], cl
    jmp .Lfix
.Lfinish:
    lea rsi, [rip+.Lterminal]
    mov ecx, 18
    cmp byte ptr [rip+sharedMode], 0
    je .LcopyTail
    lea rsi, [rip+.LsharedTail]
    mov ecx, 30
.LcopyTail:
    rep movsb
    sub rdi, rbx
    mov eax, edi
    add rsp, 40
    ret
.seh_endproc

# Skip horizontal space, return first unconsumed byte in AL.
.Lskip:
    mov al, [rsi]
    cmp al, 32
    je .LskipOne
    cmp al, 9
    jne .Lskipped
.LskipOne:
    inc rsi
    jmp .Lskip
.Lskipped:
    ret
.seh_proc .Llookup
.Llookup:
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
    call .Lword
    test rax, rax
    jz .Lunknown
.Lentry:
    cmp qword ptr [r8], 0
    je .Lunknown
    cmp rax, [r8]
    je .Lfound
    add r8, 16
    jmp .Lentry
.Lunknown:
    mov eax, -1
    add rsp, 40
    ret
.Lfound:
    movzx eax, byte ptr [r8+8]
    add rsp, 40
    ret
.seh_endproc

.seh_proc .Lword
.Lword:
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
    call .Lskip
    lea rdx, [rip+token]
    mov qword ptr [rdx], 0
    xor ecx, ecx
.Lletter:
    movzx eax, byte ptr [rsi]
    lea r9d, [rax-'a']
    cmp r9d, 25
    jbe .LappendChar
    lea r9d, [rax-'0']
    cmp r9d, 9
    ja .LwordEnd
.LappendChar:
    cmp ecx, 8
    je .LnoWord
    mov [rdx+rcx], al
    inc ecx
    inc rsi
    jmp .Lletter
.LwordEnd:
    mov rax, [rdx]
    add rsp, 40
    ret
.LnoWord:
    xor eax, eax
    add rsp, 40
    ret
.seh_endproc

.Lterminal:
    mov [r9], rax
    xor eax, eax
    ret
    mov eax, 33
    ret
    mov eax, 37
    ret

.LsharedTail:
    xchg rax, r11
    lock cmpxchg qword ptr [r9], r11
    jne .Lconflict
    xor eax, eax
    ret
.Lconflict:
    mov eax, 39
    ret
    mov eax, 33
    ret
    mov eax, 37
    ret

.bss
token: .zero 8
line: .zero 4
fixups: .zero 56
body: .zero 128
.text
