# RSI path, RDX optional filter spec. Require fully qualified UTF-16
# paths on a local fixed drive. Check each component for reparse points.
# The operator still owns directory permissions and stability during use.
.checkPath:
    sub rsp, 56
    mov r12, rdx
    test rsi, rsi
    jz .bad
    movzx eax, word ptr [rsi]
    or eax, 32
    sub eax, 'a'
    cmp eax, 25
    ja .bad
    cmp word ptr [rsi+2], ':'
    jne .bad
    cmp word ptr [rsi+4], 92
    jne .bad
    mov eax, [rsi]
    mov [rip+drive], eax
    mov word ptr [rip+drive+4], 92
    lea rcx, [rip+drive]
    call GetDriveTypeW
    cmp eax, 3
    jne .bad
    mov ecx, 3
    xor r13d, r13d
.scan:
    cmp ecx, MaxPath
    ja .bad
    movzx eax, word ptr [rsi+rcx*2]
    test eax, eax
    jz .endPath
    cmp eax, 32
    jb .bad
    cmp eax, 34
    je .bad
    cmp eax, ':'
    je .bad
    cmp eax, '/'
    je .bad
    cmp eax, '?'
    je .bad
    cmp eax, '*'
    je .bad
    cmp eax, 92
    jne .dot
    xor r13d, r13d
.dot:
    cmp eax, '.'
    jne .advance
    lea r13, [rsi+rcx*2]
.advance:
    inc ecx
    jmp .scan
.endPath:
    test r13, r13
    jz .bad
    test r12, r12
    jz .absolute
    mov rcx, r13
    mov edx, -1
    mov r8, [r12+8]
    add r8, 2                    # skip '*' in the filter
    mov r9d, -1
    mov dword ptr [rsp+32], 1
    call CompareStringOrdinal
    cmp eax, 2
    jne .bad
.absolute:
    mov rcx, rsi
    mov edx, MaxPath+1
    lea r8, [rip+normalized]
    xor r9d, r9d
    call GetFullPathNameW
    test eax, eax
    jz .bad
    cmp eax, MaxPath
    ja .bad
    mov rcx, rsi
    mov edx, -1
    lea r8, [rip+normalized]
    mov r9d, -1
    mov dword ptr [rsp+32], 1
    call CompareStringOrdinal
    cmp eax, 2
    jne .bad
    lea rdi, [rip+normalized+6]
.component:
    mov ax, [rdi]
    test ax, ax
    jz .leaf
    cmp ax, 92
    jne .more
    mov word ptr [rdi], 0
    lea rcx, [rip+normalized]
    call GetFileAttributesW
    and eax, 0x410
    cmp eax, 0x10
    jne .bad
    mov word ptr [rdi], 92
.more:
    add rdi, 2
    jmp .component
.leaf:
    mov rcx, rsi
    call GetFileAttributesW
    cmp rsi, [rip+target]
    je .fresh
    test eax, 0x410             # directory, reparse point, or INVALID
    jnz .bad
    jmp .ok
.fresh:
    cmp eax, -1
    jne .bad
    call GetLastError
    cmp eax, 2                  # ERROR_FILE_NOT_FOUND, existing directory
    jne .bad
.ok:
    add rsp, 56
    clc
    ret
.bad:
    add rsp, 56
    stc
    ret

# The trusted runner writes one bounded receipt (<256 bytes) to one
# standard stream, with no stdin reads. Give it a private pipe when
# launched from Explorer. No shell, executable search or file association.
.launch:
    lea rcx, [rip+readEnd]
    lea rdx, [rip+writeEnd]
    lea r8, [rip+inherit]
    mov r9d, 4096
    call CreatePipe
    test eax, eax
    jz .missing
    lea rax, [rip+startup]
    mov dword ptr [rax], 104
    mov dword ptr [rax+60], 0x100
    mov rcx, [rip+readEnd]
    mov [rax+80], rcx
    mov rcx, [rip+writeEnd]
    mov [rax+88], rcx
    mov [rax+96], rcx
    mov [rsp+64], rax
    lea rax, [rip+process]
    mov [rsp+72], rax
    lea rax, [rip+folder]
    mov [rsp+56], rax
    mov qword ptr [rsp+48], 0
    mov qword ptr [rsp+40], 0x08000000     # CREATE_NO_WINDOW
    mov qword ptr [rsp+32], 1
    lea rcx, [rip+runner]
    lea rdx, [rip+command]
    xor r8d, r8d
    xor r9d, r9d
    call CreateProcessW
    test eax, eax
    jz .missing
    mov rcx, [rip+writeEnd]
    call CloseHandle
    mov rcx, [rip+process+8]
    call CloseHandle
    mov rcx, [rip+process]
    mov edx, -1
    call WaitForSingleObject
    test eax, eax
    jnz .ioError
    mov rcx, [rip+process]
    lea rdx, [rip+result]
    call GetExitCodeProcess
    test eax, eax
    jz .ioError
    mov rcx, [rip+process]
    call CloseHandle
    mov rcx, [rip+readEnd]
    lea rdx, [rip+reply]
    mov r8d, 256
    lea r9, [rip+length]
    mov qword ptr [rsp+32], 0
    call ReadFile
    test eax, eax
    jz .ioError
    mov rcx, [rip+readEnd]
    call CloseHandle
    mov eax, [rip+length]
    test eax, eax
    jz .ioError
    lea rcx, [rip+reply]
    cmp byte ptr [rcx+rax-1], 10
    jne .ioError
    mov ebp, [rip+result]
    cmp ebp, 2
    ja .ioError
    cmp dword ptr [rip+interactive], 0
    jne .notice
    mov ecx, -11
    test ebp, ebp
    jz .forward
    dec ecx
.forward:
    call GetStdHandle
    mov rcx, rax
    lea rdx, [rip+reply]
    mov r8d, [rip+length]
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call WriteFile
    jmp .done
.notice:
    test ebp, ebp
    jz .saved
    cmp ebp, 1
    jne .ioError
    lea r8, [rip+rejected]
    jmp .error
.ioError:
    mov ebp, 2
    lea r8, [rip+writeError]
    jmp .error
.missing:
    mov ebp, 3
    lea r8, [rip+unavailable]
    jmp .error
.invalid:
    mov ebp, 2
    lea r8, [rip+invalid]
.error:
    cmp dword ptr [rip+interactive], 0
    je .done
    mov r9d, 0xfffe
    lea rdx, [rip+failure]
    jmp .message
.saved:
    mov r9d, 0xfffd
    lea rdx, [rip+success]
    mov r8, [rip+target]
.message:
    mov [rsp+48], r9
    mov qword ptr [rsp+56], 0
    mov qword ptr [rsp+40], 1
    mov [rsp+32], r8
    mov r9, rdx
    lea r8, [rip+title]
    xor edx, edx
    xor ecx, ecx
    call TaskDialog
.done:
    mov ecx, ebp
    jmp .exit
.usage:
    mov ecx, 2
.exit:
    call ExitProcess
    ud2
