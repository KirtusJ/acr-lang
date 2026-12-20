# No CRT. Use the OS for argv, read-only file I/O, output and exit.
.intel_syntax noprefix
.set ARG_UNIT, 2
.text
.include "cmd/args.inc"
.include "cmd/format.inc"
.global start
.seh_proc start
start:
    .irp saved, rbx, rbp, rsi, rdi, r12, r13, r14, r15
    push \saved
    .seh_pushreg \saved
    .endr
    sub rsp, 72
    .seh_stackalloc 72
    .seh_endprologue
    cld
    lea rbx, [rip + mailbox]
    call GetCommandLineW
    mov rcx, rax
    lea rdx, [rip + argc]
    call CommandLineToArgvW
    test rax, rax
    jz .usage
    mov r12d, [rip + argc]
    lea r13, [rax+8]
    dec r12d
    jle .usage
    xor r14d, r14d
    mov rsi, [r13]
    lea rcx, [rip + .LhelpName]
    call .Lmatch
    test eax, eax
    jz .raw
    cmp r12d, 1
    jne .usage
    xor r15d, r15d
    mov ecx, -11
    jmp .help
.raw:
    mov rsi, [r13]
    lea rcx, [rip + .LrawName]
    call .Lmatch
    test eax, eax
    jz .file
    inc r14d
    add r13, 8
    dec r12d
    jz .usage
.file:
    cmp r12d, 3
    ja .usage
    mov dword ptr [rbx+504], 1048576
    cmp r12d, 2
    jb .open
    mov rsi, [r13+8]
    call .Linput
    test eax, eax
    jz .usage
    cmp r12d, 3
    jb .open
    mov rsi, [r13+16]
    call .LparseBudget
    test eax, eax
    jz .usage
.open:
    mov rcx, [r13]
    mov edx, 0x80000000
    mov r8d, 1
    xor r9d, r9d
    mov qword ptr [rsp+32], 3
    mov qword ptr [rsp+40], 0x80
    mov qword ptr [rsp+48], 0
    call CreateFileW
    cmp rax, -1
    je .badfile
    mov r12, rax
    mov rcx, r12
    call GetFileType
    cmp eax, 1
    jne .closeError
    mov rcx, r12
    lea rdx, [rip+size]
    call GetFileSizeEx
    test eax, eax
    jz .closeError
    mov rax, [rip+size]
    mov edx, 0xffffffff
    cmp rax, rdx
    ja .closeError
    mov [rbx+496], eax
    cmp eax, 8208
    ja .ready
    mov rcx, r12
    lea rdx, [rbx+1024]
    mov r8d, eax
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call ReadFile
    test eax, eax
    jz .closeError
    mov eax, [rip+transferred]
    cmp eax, [rbx+496]
    jne .closeError
.ready:
    mov rcx, r12
    call CloseHandle
    test eax, eax
    jz .badfile
    mov rcx, rbx
    call emp_run
    cmp dword ptr [rbx+12], 256
    ja .fatal
    xor r15d, r15d
    cmp dword ptr [rbx], 0
    setne r15b
    mov ecx, -11
    call GetStdHandle
    mov r12, rax
    test r14d, r14d
    jz .json
    mov rcx, r12
    lea rdx, [rip+mode]
    call GetConsoleMode
    test eax, eax
    jnz .rawConsole
    mov rsi, rbx
    mov edi, 288
    jmp .write
.json:
    lea rdi, [rip+record]
    call .Lformat
    lea rsi, [rip+record]
    sub rdi, rsi
    jmp .write
.closeError:
    mov rcx, r12
    call CloseHandle
.badfile:
    lea rsi, [rip+.Lio]
    mov edi, OFFSET .LioSize
    jmp .diagnose
.rawConsole:
    lea rsi, [rip+.Lconsole]
    mov edi, OFFSET .LconsoleSize
.diagnose:
    mov r15d, 2
    mov ecx, -12
    jmp .stream
.usage:
    mov r15d, 2
    mov ecx, -12
.help:
    lea rsi, [rip+.Lusage]
    mov edi, OFFSET .LusageSize
.stream:
    call GetStdHandle
    mov r12, rax
.write:
    mov rcx, r12
    mov rdx, rsi
    mov r8d, edi
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call WriteFile
    test eax, eax
    jz .fatal
    mov eax, [rip+transferred]
    test eax, eax
    jz .fatal
    cmp eax, edi
    ja .fatal
    add rsi, rax
    sub edi, eax
    jnz .write
    mov ecx, r15d
    call ExitProcess
.fatal:
    mov ecx, 2
    call ExitProcess
    ud2
.seh_endproc

.bss
.balign 16
mailbox: .zero 16384
record: .zero 768
size: .zero 8
argc: .zero 4
transferred: .zero 4
mode: .zero 4
