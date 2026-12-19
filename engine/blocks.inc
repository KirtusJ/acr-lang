# Private area relative to mailbox+10240
# 0..135 registers, 144 output size, 152 depth
# 160..703 root and 16 frames of 32 bytes each
# 768..2815 target u16s indexed by (image byte offset - 16) / 8
# 3072..5119 scratch, 5120..5375 staged output
# r9d holds the next cell offset during validation.
.equ DEPTH, 10240+152
.equ FRAMES, 10240+160
.equ TARGET, 10240+768-4
.block:
    movzx r11d, byte ptr [rbp + rsi]
    mov eax, [rbx + DEPTH]
    shl eax, 5
    lea r8, [rbx + rax + FRAMES]
    mov edx, esi
    cmp r11d, 0x30
    je .Lopen
    cmp r11d, 0x31
    je .Lalternative
    cmp r11d, 0x32
    je .Lclose
    cmp r11d, 0x33
    je .Lloop
    test r11d, r11d
    jnz .Lordinary
    cmp dword ptr [rbx + DEPTH], 0
    jne .Lstructure
.Lordinary:
    mov eax, 1
    jmp .Lcost
.Lloop:
    mov ecx, [rbp + rsi + 4]
    dec ecx
    cmp ecx, 1048575
    jbe .Lopen
    add edx, 4
    mov eax, 11
    jmp .finish
.Lopen:
    cmp dword ptr [rbx + DEPTH], 16
    jae .Lstructure
    inc dword ptr [rbx + DEPTH]
    add r8, 32
    mov dword ptr [r8], 0          # active sequence cost
    mov [r8 + 4], esi              # opener
    mov qword ptr [r8 + 8], 0      # ELSE offset and first arm cost
    mov ecx, [rbp + rsi + 4]
    mov [r8 + 16], ecx             # 0 IF, positive REPEAT cap
    jmp .advance
.Lalternative:
    cmp dword ptr [rbx + DEPTH], 0
    je .Lstructure
    cmp dword ptr [r8 + 16], 0
    jne .Lstructure
    cmp dword ptr [r8 + 8], 0
    jne .Lstructure
    mov [r8 + 8], esi
    mov eax, [r8]
    mov [r8 + 12], eax
    mov dword ptr [r8], 0
    mov ecx, [r8 + 4]
    shr ecx, 2
    mov [rbx + rcx + TARGET], si   # IF -> ELSE
    jmp .advance
.Lclose:
    cmp dword ptr [rbx + DEPTH], 0
    je .Lstructure
    mov eax, [r8]
    mov ecx, [r8 + 4]
    mov r10d, [r8 + 16]
    test r10d, r10d
    jnz .Lclose_loop
    cmp byte ptr [rbp + rsi + 1], 0
    jne .Lstructure
    cmp dword ptr [r8 + 8], 0
    cmovne ecx, [r8 + 8]          # ELSE replaces opener as end partner
    cmp eax, [r8 + 12]
    cmovb eax, [r8 + 12]
    add eax, 2
    jmp .Llink
.Lclose_loop:
    cmp byte ptr [rbp + rsi + 1], 1
    jne .Lstructure
    mov r11d, esi
    shr r11d, 2
    mov [rbx + r11 + TARGET], cx   # END -> REPEAT
    inc eax
    imul rax, r10                  # both inputs at most 2^20 + 1
    inc rax
.Llink:
    shr ecx, 2
    mov [rbx + rcx + TARGET], si   # REPEAT/IF/ELSE -> END
    dec dword ptr [rbx + DEPTH]
    sub r8, 32
.Lcost:
    mov ecx, [r8]
    add rax, rcx
    cmp rax, 1048576
    ja .Lexpensive
    mov [r8], eax
    jmp .advance
.Lstructure:
    mov eax, 14
    jmp .finish
.Lexpensive:
    mov eax, 15
    jmp .finish

# Execution reuses the validation frames as counters for live loops only.
.extended:
    cmp r11d, 0x30
    je .Lif
    cmp r11d, 0x31
    je .Ljump
    cmp r11d, 0x32
    je .Lend
    cmp r11d, 0x33
    je .Lrepeat
    cmp r11d, 0x40
    jb .inconsistent
    cmp r11d, 0x45
    ja .inconsistent
    jmp .Lmemory
.Lif:
    and r8d, 7
    cmp byte ptr [rdi + r8 + 128], 0
    jne .next
.Ljump:
    mov ecx, esi
    shr ecx, 2
    movzx esi, word ptr [rbx + rcx + TARGET]
    cmp esi, 16
    jb .inconsistent
    test esi, 7
    jnz .inconsistent
    jmp .next
.Lrepeat:
    mov edx, [rbp + rsi + 4]
    cmp rax, rdx
    ja .Lovercap
    test rax, rax
    jz .Ljump
    mov ecx, [rdi + 152]
    cmp ecx, 16
    jae .inconsistent
    inc dword ptr [rdi + 152]
    shl ecx, 5
    mov [rdi + rcx + 192], eax
    jmp .next
.Lend:
    test r8d, r8d
    jz .next
    mov ecx, [rdi + 152]
    dec ecx
    cmp ecx, 16
    jae .inconsistent
    shl ecx, 5
    dec dword ptr [rdi + rcx + 192]
    jnz .Ljump
    dec dword ptr [rdi + 152]
    jmp .next
.Lovercap:
    mov eax, 38
    jmp .trap

# Compute the last legal starting position before using a byte index.
.Lmemory:
    mov edx, 2048
    lea r9, [rdi + 3072]
    cmp r11d, 0x44
    jb .Lwidth
    mov edx, [rdi + 144]
    lea r9, [rdi + 5120]
.Lwidth:
    test r11b, 1
    jnz .Lword
    cmp rax, rdx
    jae .bounds
    cmp r11d, 0x40
    jne .Lbyte_store
    movzx eax, byte ptr [r9 + rax]
    jmp .put
.Lbyte_store:
    mov rcx, [rdi + r8*8]
    cmp rcx, 255
    ja .overflow
    mov [r9 + rax], cl
    jmp .next
.Lword:
    sub edx, 8
    jb .bounds
    cmp rax, rdx
    ja .bounds
    cmp r11d, 0x41
    jne .Lword_store
    mov rax, [r9 + rax]
    jmp .put
.Lword_store:
    mov rcx, [rdi + r8*8]
    mov [r9 + rax], rcx
    jmp .next
