# Windows x64 command adapter for Emperor native assembly.
# No supplied text or bytes are ever called. Only fresh outputs are published.
.intel_syntax noprefix
.set ARG_UNIT, 2
.set MATCH_ONLY, 1
.text
.include "cmd/args.inc"
.include "cmd/read.inc"
.include "cmd/write.inc"
.include "cmd/stream_io.inc"
.include "native/x64/assemble.inc"

# A caller explicitly selects the contract before any input bytes are read.
.checkByMode:
    cmp byte ptr [rip+sharedMode], 0
    jne emx_check_shared
    jmp emx_check

.globl start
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
    call GetCommandLineW
    mov rcx, rax
    lea rdx, [rip+argc]
    call CommandLineToArgvW
    test rax, rax
    jz .usage
    lea r13, [rax+8]
    cmp dword ptr [rip+argc], 2
    jb .usage
.macro command name, target
    mov rsi, [r13]
    lea rcx, [rip+\name]
    call .Lmatch
    test eax, eax
    jnz \target
.endm
    mov rsi, [r13]
    lea rcx, [rip+.LsharedName]
    call .Lmatch
    test eax, eax
    jz .dispatch
    dec dword ptr [rip+argc]
    cmp dword ptr [rip+argc], 2
    jb .usage
    add r13, 8
    mov byte ptr [rip+sharedMode], 1
.dispatch:
    command .LhelpName, .help
    command .LcheckName, .checkOnly
    command .LpackName, .pack
    command .LverifyName, .verify
    command .LwrapName, .wrap
    command .LlibraryName, .library
    command .LrawName, .raw
    command .LobjName, .external
    jmp .usage
.wrap:
    mov byte ptr [rip+packed], 1
.external:
    cmp dword ptr [rip+argc], 5
    jne .usage
    mov rsi, [r13+8]
    add r13, 8
.symbolStart:
    # The same external names work in COFF and PE. Clear shorter repeats.
    mov qword ptr [rip+symbol], 0
    lea rdi, [rip+symbol]
    xor ecx, ecx
.symbolLoop:
    lodsw
    test ax, ax
    jz .symbolEnd
    cmp ecx, 8
    jae .badName
    cmp ax, '_'
    je .symbolOK
    movzx edx, ax
    or edx, 32
    sub edx, 'a'
    cmp edx, 25
    jbe .symbolOK
    test ecx, ecx
    jz .badName
    movzx edx, ax
    sub edx, '0'
    cmp edx, 9
    ja .badName
.symbolOK:
    stosb
    inc ecx
    jmp .symbolLoop
.symbolEnd:
    test ecx, ecx
    jz .badName
    cmp dword ptr [rip+functions], 0
    jne .libraryFile
    jmp .source
.raw:
    cmp dword ptr [rip+argc], 4
    jne .usage
.source:
    mov rcx, [r13+8]
.loadFunction:
    call .path
    test edx, edx
    jnz .io
    lea rdx, [rip+input]
    mov r8d, 16384
    call .read
    test edx, edx
    jnz .io
    # A short source can follow a long one. Restore the lookahead sentinel.
    lea rsi, [rip+input]
    mov word ptr [rsi+rax], 0
    cmp byte ptr [rip+packed], 0
    je .textInput
    cmp dword ptr [rip+functions], 0
    jne .append
    cmp eax, 128
    ja .reject
    mov ecx, eax
    lea rdi, [rip+body]
    rep movsb
    jmp .one
.textInput:
    call .Lassemble
    test eax, eax
    jz .syntax
    lea rsi, [rip+body]
    cmp dword ptr [rip+functions], 0
    jne .append
.one:
    mov ebp, eax
    mov rcx, [r13+16]
    call .path
    test edx, edx
    jnz .io
    lea rcx, [rip+body]
    mov edx, ebp
    call .checkByMode
    test eax, eax
    jnz .reject
    lea rdi, [rip+output]
    cmp byte ptr [rip+symbol], 0
    je .copy
    # Deterministic AMD64 COFF. Section header begins at 20, code at 60.
    lea rsi, [rip+.Lheader]
    mov ecx, 60
    rep movsb
    lea eax, [rbp+60]
    mov [rip+output+8], eax
    mov [rip+output+36], ebp
.copy:
    lea rsi, [rip+body]
    mov ecx, ebp
    rep movsb
    cmp byte ptr [rip+symbol], 0
    je .ready
    mov rax, [rip+symbol]
    stosq
    lea rsi, [rip+.LsymTail]
    mov ecx, 14
    rep movsb
.ready:
    lea rax, [rip+output]
    sub rdi, rax
    mov [rip+outputSize], edi
.publishFile:
    call .publish
    test edx, edx
    jnz .io
    jmp .success
.checkOnly:
    cmp dword ptr [rip+argc], 3
    jne .usage
    mov rcx, [r13+8]
    call .path
    test edx, edx
    jnz .io
    lea rdx, [rip+input]
    mov r8d, 16384
    call .read
    test edx, edx
    jnz .io
    mov edx, eax
    lea rcx, [rip+input]
    call .checkByMode
    test eax, eax
    jnz .reject
.success:
    xor r15d, r15d
    lea rsi, [rip+.Lok]
    mov edi, OFFSET .LokLen
    jmp .report
.syntax:
    # Print the one-based line without relying on a C runtime.
    mov eax, [rip+line]
    lea rdi, [rip+.LnumberEnd]
    mov ecx, 10
.digit:
    xor edx, edx
    div ecx
    dec rdi
    add dl, '0'
    mov [rdi], dl
    test eax, eax
    jnz .digit
    lea rsi, [rip+.Lsyntax]
    mov edi, OFFSET .LsyntaxLen
    mov r15d, 1
    jmp .report
.reject:
    lea rsi, [rip+.Lreject]
    mov edi, OFFSET .LrejectLen
    mov r15d, 1
    jmp .report
.io:
    lea rsi, [rip+.Lerror]
    mov edi, OFFSET .LerrorLen
    mov r15d, 2
    jmp .report
.usage:
    mov r15d, 2
    jmp .guide
.help:
    xor r15d, r15d
.guide:
    lea rsi, [rip+.Lguide]
    mov edi, OFFSET .LguideLen
.report:
    mov ecx, -11
    test r15d, r15d
    jz .send
    dec ecx
.send:
    call GetStdHandle
    mov r14, rax
    call .write
    test eax, eax
    jnz .done
    mov r15d, 2
.done:
    mov ecx, r15d
    call ExitProcess
    ud2
.include "native/x64/library.inc"
.seh_endproc

.section .rdata,"dr"
.Lheader:
    .short 0x8664,1
    .long 0,0,1
    .short 0,0
    .ascii ".text\0\0\0"
    .long 0,0,0,60,0,0
    .short 0,0
    .long 0x60500020
.LsymTail:
    .long 0
    .short 1,0x20
    .byte 2,0
    .long 4
.Lhex: .ascii "0123456789abcdef"
.LobjName: .asciz "object"
.LwrapName: .asciz "wrap"
.LcheckName: .asciz "check"
.LlibraryName: .asciz "library"
.LpackName: .asciz "pack"
.LverifyName: .asciz "verify"
.LsharedName: .asciz "--shared"
.Lguide:
    .ascii "Emperor x86-64    Windows x64 leaf functions\n"
    .ascii "Place --shared immediately after emx to select the atomic word contract.\n"
    .ascii "  emx --raw  SOURCE.emx NEW.bin\n"
    .ascii "  emx object SYMBOL SOURCE.emx NEW.obj\n"
    .ascii "  emx wrap   SYMBOL CODE.bin NEW.obj\n"
    .ascii "  emx check  CODE.bin\n"
    .ascii "  emx pack NEW.dll SYMBOL CODE.bin [SYMBOL CODE.bin ...]\n"
    .ascii "  emx library NEW.dll SYMBOL SOURCE.emx [SYMBOL SOURCE.emx ...]\n"
    .ascii "  emx verify LIBRARY.dll\n"
    .ascii "Use local paths and 1..16 unique symbols in ascending ASCII order.\n"
.set .LguideLen, .-.Lguide
.Lok: .ascii "OK\n"
.set .LokLen, .-.Lok
.Lreject: .ascii "emx: code violates the register, branch or exit contract\n"
.set .LrejectLen, .-.Lreject
.Lerror: .ascii "emx: file error (check paths, input limit and fresh output name)\n"
.set .LerrorLen, .-.Lerror
.data
.Lsyntax: .ascii "emx: invalid source or body too large at line "
    .ascii "     "
.LnumberEnd: .ascii "\n"
.set .LsyntaxLen, .-.Lsyntax
.bss
.balign 8
size: .zero 8
argc: .zero 4
transferred: .zero 4
last: .zero 1
sharedMode: .zero 1
symbol: .zero 8
outputSize: .zero 4
output: .zero 3072
input: .zero 16386
