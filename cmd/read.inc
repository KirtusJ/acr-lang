# RCX path, RDX destination, R8D capacity. Trust the operator to give
# stable local input paths. Require disk handles and a consistent size.
.read:
    sub rsp, 72
    mov rdi, rdx
    mov esi, r8d
    mov edx, 0x80000000
    mov r8d, 1
    xor r9d, r9d
    mov qword ptr [rsp+32], 3
    mov qword ptr [rsp+40], 0x80
    mov qword ptr [rsp+48], 0
    call CreateFileW
    cmp rax, -1
    je .readError
    mov r12, rax
    mov rcx, r12
    call GetFileType
    cmp eax, 1
    jne .closeRead
    mov rcx, r12
    lea rdx, [rip+size]
    call GetFileSizeEx
    test eax, eax
    jz .closeRead
    cmp [rip+size], rsi
    ja .closeRead
    mov esi, [rip+size]
.readMore:
    test esi, esi
    jz .checkEnd
    mov rcx, r12
    mov rdx, rdi
    mov r8d, esi
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call ReadFile
    test eax, eax
    jz .closeRead
    mov eax, [rip+transferred]
    test eax, eax
    jz .closeRead
    cmp eax, esi
    ja .closeRead
    add rdi, rax
    sub esi, eax
    jmp .readMore
.checkEnd:
    mov rcx, r12
    lea rdx, [rip+last]
    mov r8d, 1
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call ReadFile
    test eax, eax
    jz .closeRead
    cmp dword ptr [rip+transferred], 0
    jne .closeRead
    mov rcx, r12
    call CloseHandle
    test eax, eax
    jz .readError
    mov eax, [rip+size]
    add rsp, 72
    ret
.closeRead:
    mov rcx, r12
    call CloseHandle
.readError:
    # Drop the local frame and the internal return address. The error
    # reporter reuses start's aligned caller area and never returns.
    add rsp, 80
    jmp .io
