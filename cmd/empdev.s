# Binary development adapter for trusted local paths on Windows x64.
# One process, one tool call. No CRT, dynamic code, or command invocation.
.intel_syntax noprefix
.set ARG_UNIT, 2
.text
.include "cmd/args.inc"
.include "cmd/format.inc"
.global start
start:
    cld
    and rsp, -16
    sub rsp, 64
    call GetCommandLineW
    mov rcx, rax
    lea rdx, [rip+argc]
    call CommandLineToArgvW
    test rax, rax
    jz .usage
    lea r13, [rax+8]
    mov eax, [rip+argc]
    cmp eax, 2
    jne .args
    mov rsi, [r13]
    lea rcx, [rip+.LhelpName]
    call .Lmatch
    test eax, eax
    jz .usage
    xor r15d, r15d
    mov ecx, -11
    jmp .help
.args:
    sub eax, 6
    cmp eax, 1
    ja .usage
    lea rbx, [rip+mailbox]
    mov dword ptr [rbx+504], 1048576
    test eax, eax
    jz .mode
    mov rsi, [r13+40]
    call .LparseBudget
    test eax, eax
    jz .usage
.mode:
    xor r14d, r14d
    mov rsi, [r13]
    lea rcx, [rip+.fileName]
    call .Lmatch
    test eax, eax
    jnz .name
    mov rsi, [r13]
    lea rcx, [rip+.subjectName]
    call .Lmatch
    inc r14d
    test eax, eax
    jnz .name
    mov rsi, [r13]
    lea rcx, [rip+.textName]
    call .Lmatch
    test eax, eax
    jz .usage
    inc r14d
.name:
    xor r15d, r15d
    mov rsi, [r13+32]
    lea rcx, [rip+.dash]
    call .Lmatch
    test eax, eax
    jnz .suffix
    mov r15, [r13+32]
    mov rsi, r15
    call .basename
    test eax, eax
    jz .usage
.suffix:
    lea rbx, [rip+trial]
    mov rsi, [r13+24]
    call .Linput
    test eax, eax
    jz .usage
    lea rbx, [rip+mailbox]
    mov rcx, [r13+8]
    lea rdx, [rbx+1024]
    mov r8d, 8208
    call .read
    mov [rbx+496], eax
    mov rsi, [r13+16]
    lea rcx, [rip+.dash]
    call .Lmatch
    test eax, eax
    jz .data
    test r14d, r14d
    jnz .usage
    xor eax, eax
    jmp .combine
.data:
    mov rcx, [r13+16]
    lea rdx, [rbx+512]
    mov r8d, 256
    call .read
.combine:
    mov edi, eax
    mov ecx, [rip+trial+500]
    add eax, ecx
    cmp eax, 256
    ja .badInput
    test r14d, r14d
    jz .append
    # The subject must pass with its actual size, before padding.
    # The tool declares the padded input length. Never use a short
    # header or let an unchecked field size guide a memory write.
    cmp dword ptr [rbx+496], 16
    jb .badInput
    movzx r12d, word ptr [rbx+1034]
    cmp r12d, 256
    ja .badInput
    cmp r12d, eax
    jb .badInput
    cmp r14d, 2
    jne .subject
    cmp ecx, 4
    jne .badInput
    # Transport bytes verbatim. Empty sources, NUL and non-ASCII
    # are not supported. Only the .emp tool recognizes a grammar.
    test edi, edi
    jz .badInput
    xor eax, eax
.checkASCII:
    movzx edx, byte ptr [rbx+rax+512]
    dec edx
    cmp edx, 126
    ja .badInput
    inc eax
    cmp eax, edi
    jb .checkASCII
    jmp .pad
.subject:
    mov r14d, ecx
    lea rsi, [rbx+512]
    mov ecx, edi
    call .preflight
    test eax, eax
    jz .badSubject
    mov ecx, r14d
.pad:
    mov eax, r12d
    mov edi, eax
    sub edi, ecx
.append:
    mov [rbx+500], eax
    lea rdi, [rbx+512+rdi]
    lea rsi, [rip+trial+512]
    rep movsb
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx+12], 256
    ja .fatal
    cmp dword ptr [rbx], 0
    jne .refused
    test r15, r15
    jz .report
    # Product extent in the scalar, padded to O. No unpublished
    # storage becomes input to the new program or part of the file.
    mov r12, [rbx+16]
    cmp r12, 24
    jb .badProduct
    mov ecx, [rbx+12]
    cmp r12, rcx
    ja .badProduct
    sub ecx, r12d
    lea rdi, [rbx+r12+32]
    xor eax, eax
    repe scasb
    jne .badProduct
    lea rsi, [rbx+32]
    mov ecx, r12d
    call .preflight
    test eax, eax
    jz .badProduct
    jmp .create
.refused:
    mov r15d, 1
.report:
    lea rdi, [rip+record]
    call .Lformat
    lea rsi, [rip+record]
    sub rdi, rsi
    mov ecx, -11
    jmp .stream

# RSI bytes and ECX length (<=256). Use a second isolated mailbox and
# budget zero. No instruction may execute. Leave the tail argument intact.
.preflight:
    sub rsp, 40
    lea rdx, [rip+trial]
    mov [rdx+496], ecx
    cmp ecx, 24
    jb .preFail
    movzx eax, word ptr [rsi+10]
    mov [rdx+500], eax
    lea rdi, [rdx+1024]
    rep movsb
    mov rcx, rdx
    call engine
    cmp dword ptr [rip+trial], 32
    jne .preFail
    cmp dword ptr [rip+trial+4], 16
    jne .preFail
    cmp dword ptr [rip+trial+8], 0
    jne .preFail
    mov eax, 1
    jmp .preDone
.preFail:
    xor eax, eax
.preDone:
    add rsp, 40
    ret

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

# Output is restricted to one new basename in the caller's trusted
# working directory. Lowercase ASCII, 1..64 stem characters, ".emp".
.basename:
    xor ecx, ecx
    xor r8d, r8d
.stem:
    movzx eax, word ptr [rsi+rcx*2]
    cmp eax, '.'
    je .extension
    cmp ecx, 64
    jae .Linvalid
    cmp eax, '-'
    je .valid
    cmp eax, '_'
    je .valid
    lea edx, [rax-'0']
    cmp edx, 9
    jbe .valid
    lea edx, [rax-'a']
    cmp edx, 25
    ja .Linvalid
.valid:
    shl r8d, 8
    or r8d, eax
    inc ecx
    jmp .stem
.extension:
    test ecx, ecx
    jz .Linvalid
    cmp ecx, 3
    jne .ports
    cmp r8d, 0x617578   # aux
    je .Linvalid
    cmp r8d, 0x70726e   # prn
    je .Linvalid
    cmp r8d, 0x6e756c   # nul
    je .Linvalid
    cmp r8d, 0x636f6e   # con
    je .Linvalid
.ports:
    cmp ecx, 4
    jne .ext
    movzx edx, r8b
    sub edx, '0'
    cmp edx, 9
    ja .ext
    shr r8d, 8
    cmp r8d, 0x636f6d   # com
    je .Linvalid
    cmp r8d, 0x6c7074   # lpt
    je .Linvalid
.ext:
    lea rsi, [rsi+rcx*2]
    lea rcx, [rip+.emp]
    jmp .Lmatch

# Never test existence before creation. Never remove a name on error.
.create:
    mov rcx, r15
    mov edx, 0x40000000
    xor r8d, r8d
    xor r9d, r9d
    mov qword ptr [rsp+32], 1       # CREATE_NEW
    mov qword ptr [rsp+40], 0x200080
    mov qword ptr [rsp+48], 0
    call CreateFileW
    cmp rax, -1
    je .createError
    mov r14, rax
    mov rcx, rax
    call GetFileType
    cmp eax, 1
    jne .closeWrite
    lea rsi, [rbx+32]
    mov edi, r12d
    call .write
    test eax, eax
    jz .closeWrite
    mov rcx, r14
    call FlushFileBuffers
    test eax, eax
    jz .closeWrite
    mov rcx, r14
    call CloseHandle
    test eax, eax
    jz .partial
    xor r15d, r15d
    jmp .report
.closeWrite:
    mov rcx, r14
    call CloseHandle
    jmp .partial
.write:
    sub rsp, 40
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

.macro error_at label, message
\label:
    lea rsi, [rip+1f]
    mov edi, OFFSET .len\@
    mov ecx, -12
    mov r15d, 2
    jmp .stream
1:  .ascii "empdev: \message\n"
    .set .len\@, .-1b
.endm
error_at .badInput, "input does not fit the selected envelope"
error_at .badSubject, "invalid subject image"
error_at .badProduct, "refused product length, padding or structure"
error_at .io, "cannot read a complete file within bounds"
error_at .createError, "cannot create a new output file"
error_at .partial, "output I/O failed, treat any new file as incomplete"
.usage:
    mov ecx, -12
    mov r15d, 2
.help:
    lea rsi, [rip+.guide]
    mov edi, OFFSET .guideSize
.stream:
    call GetStdHandle
    mov r14, rax
    call .write
    test eax, eax
    jz .fatal
    mov ecx, r15d
    call ExitProcess
.fatal:
    mov ecx, 2
    call ExitProcess
    ud2
.fileName: .asciz "file"
.subjectName: .asciz "subject"
.textName: .asciz "text"
.emp: .asciz ".emp"
.dash: .asciz "-"
.guide:
    .ascii "Emperor development adapter   Windows x64\n"
    .ascii "empdev file    TOOL.emp FILE|-        HEX|- NEW.emp|- [BUDGET]\n"
    .ascii "empdev subject TOOL.emp SUBJECT.emp   HEX|- NEW.emp|- [BUDGET]\n"
    .ascii "empdev text    TOOL.emp SOURCE        HEX32 NEW.emp|- [BUDGET]\n"
    .ascii "text pads nonempty ASCII files without NUL. Supply four suffix bytes. No newline conversion.\n"
    .ascii "file joins the bytes and suffix. subject checks the image and inserts zero padding before the suffix.\n"
    .ascii "Use - for no suffix or no export. Export requires a new lowercase basename in the current directory.\n"
.set .guideSize, .-.guide
.balign 16
engine:
    .incbin "out/compact.bin"
.bss
.balign 16
mailbox: .zero 16384
trial: .zero 16384
record: .zero 768
size: .zero 8
argc: .zero 4
transferred: .zero 4
last: .zero 1
