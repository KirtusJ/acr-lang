# Shared tail. RBX points at a result, R14 at lowercase hex digits.
# The caller supplies .next, line, payload and endline.
    lea rdi, [rip+payload]
    mov rsi, rbx
    .ifdef EMP_FOLD
    mov ecx, .Lreport_bytes
    .else
    mov ecx, 288
    .endif
.format:
    movzx eax, byte ptr [rsi]
    mov edx, eax
    shr eax, 4
    and edx, 15
    mov al, [r14+rax]
    mov dl, [r14+rdx]
    mov [rdi], al
    mov [rdi+1], dl
    inc rsi
    add rdi, 2
    dec ecx
    jnz .format
    lea rsi, [rip+line]
    lea rdx, [rip+endline]
    sub rdx, rsi
.write:
    mov eax, 1
    mov edi, 1
    syscall
    test rax, rax
    jle .error
    cmp rax, rdx
    ja .error
    add rsi, rax
    sub rdx, rax
    jnz .write
    jmp .next
.done:
    xor edi, edi
    jmp .exit
.error:
    mov edi, 2
.exit:
    mov eax, 60
    syscall
    ud2
