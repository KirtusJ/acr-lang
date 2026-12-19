# Fixed-width record fold. Width holds one record size. The validated output
# length of the update program determines state size and remaining space.
# Context, offsets and charge/probe helpers are shared with the stream driver.
.set Width,72
.set StateSize,76
.set Seen,80
.set Offered,88

.flow_init:
    sub rsp, 40
    mov ecx, [r12+Chunk]
    cmp ecx, 244
    ja .fold_format
    test ecx, ecx
    jz .fold_format
    mov [r12+Width], ecx
    mov rax, [r12+Bytes]
    mov edx, [r12+Bytes+4]
    test edx, edx
    jnz .fold_format
    div rcx
    test rdx, rdx
    jnz .fold_format
    # Start with a ceiling for the two interface calls. No update can
    # execute until both profiles and the allocation have been checked.
    mov qword ptr [r12+Attempts], 2
    lea rbx, [r12+First]
    mov dword ptr [rbx+500], 256
    mov dword ptr [r12+Phase], 1
    call .probe
    jne .flow_reject
    movzx ecx, word ptr [rbx+1036]
    cmp ecx, 4
    jb .flow_reject
    cmp ecx, 247
    ja .flow_reject
    mov [r12+StateSize], ecx
    # The record count occupies eight bytes between state and payload.
    mov eax, 248
    sub eax, ecx
    xor edx, edx
    div dword ptr [r12+Width]
    test eax, eax
    jz .flow_reject
    imul eax, [r12+Width]
    mov [r12+Chunk], rax
    lea rbx, [r12+Second]
    mov [rbx+500], ecx
    mov dword ptr [r12+Phase], 2
    call .probe
    jne .flow_reject
    cmp word ptr [rbx+1036], 0
    jne .flow_reject
    mov rax, [r12+Bytes]
    xor edx, edx
    div qword ptr [r12+Chunk]
    test rdx, rdx
    setnz dl
    movzx edx, dl
    # Two probes, the updates, one finish. Even 2^32-1 records fit.
    lea rax, [rax+rdx+3]
    mov [r12+Attempts], rax
    jmp .flow_ready
.fold_format:
    mov eax, 7
    jmp .flow_exit

# EAX = exact number of bytes supplied at offset 8 + StateSize of A input.
# At EOF, the second program receives the entire state, even at length zero.
.flow_push:
    sub rsp, 40
    cmp dword ptr [r12+Phase], 0
    jne .flow_broken
    mov ecx, [r12+Chunk]
    cmp [r12+Bytes], rcx
    cmovb ecx, [r12+Bytes]
    cmp eax, ecx
    jne .flow_broken
    test eax, eax
    jz .fold_end
    mov [r12+Pending], eax
    lea rbx, [r12+First]
    mov ecx, [r12+StateSize]
    xor edx, edx
    div dword ptr [r12+Width]
    test edx, edx
    jnz .flow_broken
    mov [rbx+rcx+512], rax
    add rax, [r12+Seen]
    mov [r12+Offered], rax
    add ecx, [r12+Pending]
    lea rdi, [rbx+rcx+520]
    mov eax, 248
    sub eax, ecx
    mov ecx, eax
    xor eax, eax
    rep stosb
    mov dword ptr [r12+Phase], 3
    call .charge
    jc .flow_broken
    cmp dword ptr [rbx], 0
    jne .flow_reject
    mov ecx, [r12+StateSize]
    cmp [rbx+12], ecx
    jne .flow_reject
    mov rax, [r12+Offered]
    cmp [rbx+16], rax
    jne .flow_reject
    mov edx, [rbx+rcx+28]
    cmp rdx, rax
    jne .flow_reject
    mov [r12+Seen], rax
    lea rsi, [rbx+32]
    lea rdi, [rbx+512]
    rep movsb
    mov eax, [r12+Pending]
    add [r12+Committed], rax
    sub [r12+Bytes], rax
    jmp .flow_ready

.fold_end:
    lea rbx, [r12+Second]
    mov ecx, [r12+StateSize]
    lea rsi, [r12+First+512]
    lea rdi, [rbx+512]
    rep movsb
    mov dword ptr [r12+Phase], 4
    call .charge
    jc .flow_broken
    cmp dword ptr [rbx], 0
    jne .flow_reject
    cmp dword ptr [rbx+12], 0
    jne .flow_reject
    jmp .flow_done
