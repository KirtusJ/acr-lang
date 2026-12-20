.seh_proc .write
.write:
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
.more:
    mov rcx, r14
    mov rdx, rsi
    mov r8d, edi
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call WriteFile
    test eax, eax
    jz .failed
    mov eax, [rip+transferred]
    test eax, eax
    jz .failed
    cmp eax, edi
    ja .failed
    add rsi, rax
    sub edi, eax
    jnz .more
    mov eax, 1
    add rsp, 40
    ret
.failed:
    xor eax, eax
    add rsp, 40
    ret
.seh_endproc
