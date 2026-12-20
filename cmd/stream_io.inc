# Caller supplies trusted, stable local disk paths, including their parent
# directories. This is a disk-file port, not a filesystem sandbox.
# Resolve RCX into pathName. Require a drive-letter path. Exclude explicit
# device namespaces, UNC paths, alternate streams and DOS device aliases.
# Both path resolution and publication return zero in EDX on success.
.seh_proc .path
.path:
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
    mov edx, 32768
    lea r8, [rip+pathName]
    xor r9d, r9d
    call GetFullPathNameW
    cmp eax, 4
    jb .badPath
    cmp eax, 32768
    jae .badPath
    add eax, eax
    mov [rip+pathBytes], eax
    lea rcx, [rip+pathName]
    movzx eax, word ptr [rcx]
    or eax, 32
    sub eax, 'a'
    cmp eax, 25
    ja .badPath
    cmp dword ptr [rcx+2], 0x005c003a
    jne .badPath
    lea r8, [rcx+6]
.component:
    xor r9d, r9d
    xor r10d, r10d
    xor r11d, r11d
.scan:
    movzx eax, word ptr [r8]
    add r8, 2
    cmp eax, ':'
    je .badPath
    cmp eax, 92
    je .component
    test eax, eax
    jz .device
    # Test the stem before an extension, ignoring its trailing spaces.
    # An internal space makes it an ordinary name, e.g. "aux data".
    cmp r10d, 8
    jae .scan
    cmp eax, '.'
    je .extension
    cmp eax, ' '
    je .space
    test r11d, r11d
    jnz .ordinary
    inc r10d
    # Windows also recognizes superscript 1, 2 and 3 in port names.
    cmp eax, 0xb9
    je .superscript
    cmp eax, 0xb2
    jb .normal
    cmp eax, 0xb3
    je .superscript
.normal:
    cmp eax, 127
    jbe .lower
    mov eax, 127
    jmp .lower
.superscript:
    mov eax, '1'
.lower:
    or eax, 32
    shl r9, 8
    or r9, rax
    jmp .scan
.space:
    mov r11d, 1
    jmp .scan
.ordinary:
    xor r9d, r9d
.extension:
    mov r10d, 8
    jmp .scan
.device:
    cmp r9, 0x636f6e             # con
    je .badPath
    cmp r9, 0x6e756c             # nul
    je .badPath
    cmp r9, 0x617578             # aux
    je .badPath
    cmp r9, 0x70726e             # prn
    je .badPath
    mov rax, 0x636f6e696e24      # conin$
    cmp r9, rax
    je .badPath
    mov rax, 0x636f6e6f757424    # conout$
    cmp r9, rax
    je .badPath
    movzx eax, r9b
    sub eax, '0'
    cmp eax, 9
    ja .pathOK
    shr r9, 8
    cmp r9, 0x636f6d             # com0..9
    je .badPath
    cmp r9, 0x6c7074             # lpt0..9
    je .badPath
.pathOK:
    xor edx, edx
    add rsp, 40
    ret
.badPath:
    mov edx, 1
    add rsp, 40
    ret
.seh_endproc

# Only a complete, nonempty result reaches here. Write a CREATE_NEW sibling
# with no sharing. Rename the open file after flush with ReplaceIfExists=0.
# A failed write or rename requests deletion by handle. If close or stdout
# fails after the rename, the complete file may already be visible.
.seh_proc .publish
.publish:
    sub rsp, 72
    .seh_stackalloc 72
    .seh_endprologue
    lea rsi, [rip+pathName]
    lea rdi, [rip+temporary]
    mov ecx, [rip+pathBytes]
    rep movsb
    mov ax, '.'
    stosw
    call GetCurrentProcessId
    mov edx, eax
    lea r8, [rip+.Lhex]
    mov ecx, 8
.suffix:
    rol edx, 4
    mov eax, edx
    and eax, 15
    movzx eax, byte ptr [r8+rax]
    stosw
    dec ecx
    jnz .suffix
    mov dword ptr [rdi], 0x0074002e
    mov dword ptr [rdi+4], 0x0070006d
    mov word ptr [rdi+8], 0
    lea rcx, [rip+temporary]
    mov edx, 0x40010000           # GENERIC_WRITE | DELETE
    xor r8d, r8d
    xor r9d, r9d
    mov qword ptr [rsp+32], 1
    mov qword ptr [rsp+40], 0x200080
    mov qword ptr [rsp+48], 0
    call CreateFileW
    cmp rax, -1
    je .cannotPublish
    mov r14, rax
    mov rcx, r14
    call GetFileType
    cmp eax, 1
    jne .discard
    lea rsi, [rip+output]
    mov edi, [rip+outputSize]
    call .write
    test eax, eax
    jz .discard
    mov rcx, r14
    call FlushFileBuffers
    test eax, eax
    jz .discard
    mov rcx, r14
    mov edx, 3                    # FileRenameInfo
    lea r8, [rip+renameInfo]
    mov r9d, [rip+pathBytes]
    add r9d, 24
    call SetFileInformationByHandle
    test eax, eax
    jz .discard
    mov rcx, r14
    call CloseHandle
    test eax, eax
    jz .cannotPublish
    xor edx, edx
    add rsp, 72
    ret
.discard:
    mov rcx, r14
    mov edx, 4                    # FileDispositionInfo
    lea r8, [rip+.remove]
    mov r9d, 1
    call SetFileInformationByHandle
    mov rcx, r14
    call CloseHandle
.cannotPublish:
    mov edx, 1
    add rsp, 72
    ret
.seh_endproc
.remove: .byte 1
.bss
.balign 8
renameInfo: .zero 16              # no replacement, null root directory
pathBytes: .zero 4
pathName: .zero 65540
temporary: .zero 65568
.text
