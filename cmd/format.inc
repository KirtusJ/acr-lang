# Private helpers. RBX is the result mailbox, RDI the output cursor.
# No foreign calls. At most 5*10+20 decimal digits, 512 hex digits and
# 96 literal bytes in a 768-byte buffer. Caller checks the output size.
.macro literal text
    lea rsi, [rip + \text]
    mov ecx, OFFSET .Llen_\text
    rep movsb
.endm
.macro num32 off
    mov eax, [rbx + \off]
    call .Ldecimal
.endm
.seh_proc .Lformat
.Lformat:
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
    literal .Lstatus
    num32 0
    literal .Loffset
    num32 4
    literal .Lspent
    num32 8
    literal .Lsize
    num32 12
    literal .Lvalue
    mov rax, [rbx + 16]
    call .Ldecimal
    literal .Lbound
    num32 24
    literal .Loutput
    mov ecx, [rbx + 12]
    lea rsi, [rbx + 32]
    lea r8, [rip + .Lhex]
    test ecx, ecx
    jz .Lend
.LhexByte:
    movzx edx, byte ptr [rsi]
    mov eax, edx
    shr eax, 4
    and edx, 15
    mov al, [r8+rax]
    mov dl, [r8+rdx]
    mov [rdi], al
    mov [rdi+1], dl
    inc rsi
    add rdi, 2
    dec ecx
    jnz .LhexByte
.Lend:
    literal .Ltail
    add rsp, 40
    ret
.seh_endproc
.seh_proc .Ldecimal
.Ldecimal:
    sub rsp, 24
    .seh_stackalloc 24
    .seh_endprologue
    mov r8d, 10
    xor ecx, ecx
.Ltake:
    xor edx, edx
    div r8
    add dl, '0'
    mov [rsp+rcx], dl
    inc ecx
    test rax, rax
    jnz .Ltake
.Ldigit:
    dec ecx
    mov al, [rsp+rcx]
    mov [rdi], al
    inc rdi
    test ecx, ecx
    jnz .Ldigit
    add rsp, 24
    ret
.seh_endproc

.Lstatus: .ascii "{\"status\":"
.set .Llen_.Lstatus, . - .Lstatus
.Loffset: .ascii ",\"offset\":"
.set .Llen_.Loffset, . - .Loffset
.Lspent: .ascii ",\"steps\":"
.set .Llen_.Lspent, . - .Lspent
.Lsize: .ascii ",\"size\":"
.set .Llen_.Lsize, . - .Lsize
.Lvalue: .ascii ",\"value\":\""
.set .Llen_.Lvalue, . - .Lvalue
.Lbound: .ascii "\",\"bound\":"
.set .Llen_.Lbound, . - .Lbound
.Loutput: .ascii ",\"output\":\""
.set .Llen_.Loutput, . - .Loutput
.Ltail: .ascii "\"}\n"
.set .Llen_.Ltail, . - .Ltail
.Lhex: .ascii "0123456789abcdef"
