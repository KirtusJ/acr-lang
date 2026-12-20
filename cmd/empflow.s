# Windows x64. Two Emperor stages and one bounded file, no process per frame.
.intel_syntax noprefix
.set ARG_UNIT, 2
.text
.include "cmd/args.inc"
.include "cmd/format.inc"
.include "cmd/read.inc"
.include "cmd/write.inc"
.include "cmd/flow.inc"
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
    cmp eax, 6
    jne .usage
    lea rbx, [rip+context]
    mov rsi, [r13+24]
    call .unsigned
    jc .usage
    lea rcx, [rax-1]
    .ifdef EMP_FOLD
    cmp rcx, 243
    .else
    cmp rcx, 109
    .endif
    ja .usage
    mov [rbx+Chunk], rax
    mov rsi, [r13+32]
    call .unsigned
    jc .usage
    mov [rbx+Left], rax
    mov rcx, [r13]
    lea rdx, [rbx+First+1024]
    mov r8d, 8208
    call .read
    test edx, edx
    jnz .io
    mov [rbx+First+496], eax
    mov rcx, [r13+8]
    lea rdx, [rbx+Second+1024]
    mov r8d, 8208
    call .read
    test edx, edx
    jnz .io
    mov [rbx+Second+496], eax
    mov r12, rbx
    mov rcx, [r13+16]
    mov edx, 0x80000000
    mov r8d, 1
    xor r9d, r9d
    mov qword ptr [rsp+32], 3
    mov qword ptr [rsp+40], 0x80
    mov qword ptr [rsp+48], 0
    call CreateFileW
    cmp rax, -1
    je .io
    mov r13, rax
    mov rcx, rax
    call GetFileType
    cmp eax, 1
    jne .closeError
    mov rcx, r13
    lea rdx, [r12+Bytes]
    call GetFileSizeEx
    test eax, eax
    jz .closeError
    cmp dword ptr [r12+Bytes+4], 0
    jne .closeError
    call .flow_init
    test eax, eax
    jnz .finish
.refill:
    mov eax, [r12+Bytes]
    test eax, eax
    jz .endCheck
    mov ecx, [r12+Chunk]
    .ifdef EMP_FOLD
    shl ecx, 8             # 256 chunks, at most 62464 bytes
    .else
    shl ecx, 9             # 512 chunks, at most 56320 bytes
    .endif
    cmp eax, ecx
    cmova eax, ecx
    lea r14, [rip+buffer]
    lea r15, [r14+rax]
.fill:
    mov rcx, r13
    mov rdx, r14
    mov r8, r15
    sub r8, r14
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call ReadFile
    test eax, eax
    jz .closeError
    mov eax, [rip+transferred]
    test eax, eax
    jz .closeError
    add r14, rax
    cmp r14, r15
    ja .closeError
    jb .fill
    lea r14, [rip+buffer]
.chunk:
    mov rax, r15
    sub rax, r14
    jz .refill
    cmp eax, [r12+Chunk]
    cmova eax, [r12+Chunk]
    mov ecx, eax
    mov rsi, r14
    .ifdef EMP_FOLD
    mov edi, [r12+StateSize]
    lea rdi, [r12+rdi+First+520]
    .else
    lea rdi, [r12+First+546]
    .endif
    rep movsb
    mov r14, rsi
    call .flow_push
    test eax, eax
    jz .chunk
    jmp .finish
.endCheck:
    mov rcx, r13
    lea rdx, [rip+last]
    mov r8d, 1
    lea r9, [rip+transferred]
    mov qword ptr [rsp+32], 0
    call ReadFile
    test eax, eax
    jz .closeError
    cmp dword ptr [rip+transferred], 0
    jne .closeError
    xor eax, eax
    call .flow_push
.finish:
    mov rcx, r13
    call CloseHandle
    test eax, eax
    jz .io
    lea rdi, [rip+record]
    mov rbx, r12
    literal .phaseKey
    num32 Phase
    literal .reasonKey
    num32 Reason
    literal .whereKey
    num32 Where
    literal .callsKey
    mov rax, [rbx+Calls]
    call .Ldecimal
    literal .attemptsKey
    mov rax, [rbx+Attempts]
    call .Ldecimal
    literal .bytesKey
    mov rax, [rbx+Committed]
    call .Ldecimal
    literal .spentKey
    mov rax, [rbx+Spent]
    call .Ldecimal
    literal .leftKey
    mov rax, [rbx+Left]
    call .Ldecimal
    .ifdef EMP_FOLD
    literal .foldValue
    cmp dword ptr [rbx+Phase], 6
    jne .noScalar
    mov rax, [rbx+Second+16]
    call .Ldecimal
.noScalar:
    .endif
    literal .dataKey
    mov r15d, 1
    cmp dword ptr [rbx+Phase], 6
    jne .tail
    xor r15d, r15d
    lea rsi, [rbx+Second+512]
    lea r8, [rip+.Lhex]
    .ifdef EMP_FOLD
    mov ecx, [rbx+StateSize]
    .else
    mov ecx, 32
    .endif
.hex:
    movzx edx, byte ptr [rsi]
    mov eax, edx
    shr eax, 4
    and edx, 15
    mov al, [r8+rax]
    mov dl, [r8+rdx]
    mov [rdi], al
    mov [rdi+1], dl
    inc rsi
    add rdi, 2
    dec ecx
    jnz .hex
.tail:
    literal .Ltail
    lea rsi, [rip+record]
    sub rdi, rsi
    mov ecx, -11
    jmp .stream

.unsigned:
    xor eax, eax
    xor ecx, ecx
    mov r9d, 10
.digit:
    movzx r8d, word ptr [rsi]
    test r8d, r8d
    jz .parsed
    inc ecx
    cmp ecx, 20
    ja .badArg
    sub r8d, '0'
    cmp r8d, 9
    ja .badArg
    mul r9
    jc .badArg
    add rax, r8
    jc .badArg
    add rsi, 2
    jmp .digit
.parsed:
    test ecx, ecx
    jz .badArg
    clc
    ret
.badArg:
    stc
    ret

.closeError:
    mov rcx, r13
    call CloseHandle
.io:
    lea rsi, [rip+.message]
    mov edi, OFFSET .messageSize
    mov ecx, -12
    mov r15d, 2
    jmp .stream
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
.phaseKey: .ascii "{\"phase\":"
.set .Llen_.phaseKey, .-.phaseKey
.reasonKey: .ascii ",\"status\":"
.set .Llen_.reasonKey, .-.reasonKey
.whereKey: .ascii ",\"offset\":"
.set .Llen_.whereKey, .-.whereKey
.callsKey: .ascii ",\"calls\":"
.set .Llen_.callsKey, .-.callsKey
.attemptsKey: .ascii ",\"limit\":"
.set .Llen_.attemptsKey, .-.attemptsKey
.bytesKey: .ascii ",\"accepted\":"
.set .Llen_.bytesKey, .-.bytesKey
.spentKey: .ascii ",\"steps\":\""
.set .Llen_.spentKey, .-.spentKey
.leftKey: .ascii "\",\"left\":\""
.set .Llen_.leftKey, .-.leftKey
.dataKey: .ascii "\",\"output\":\""
.set .Llen_.dataKey, .-.dataKey
.ifdef EMP_FOLD
.foldValue: .ascii "\",\"value\":\""
.set .Llen_.foldValue, .-.foldValue
.message: .ascii "empfold: failed to read or close a bounded disk file\n"
.set .messageSize, .-.message
.guide:
    .ascii "Emperor record adapter   Windows x64\n"
    .ascii "empfold UPDATE.emp FINISH.emp FILE RECORD_BYTES TOTAL_STEPS\n"
    .ascii "Use fixed records (1..244 bytes) and a shared unsigned 64-bit step limit.\n"
    .ascii "See cmd/empfold.md for the state contract. Only exit 0 publishes a result.\n"
.else
.message: .ascii "empflow: failed to read or close a bounded disk file\n"
.set .messageSize, .-.message
.guide:
    .ascii "Emperor stream adapter   Windows x64\n"
    .ascii "empflow A.emp B.emp FILE CHUNK TOTAL_STEPS\n"
    .ascii "Use decimal chunk size 1..110 and a shared unsigned 64-bit step limit.\n"
    .ascii "See cmd/empflow.md for the two-stage contract. Only exit 0 publishes output.\n"
.endif
.set .guideSize, .-.guide
.balign 16
engine:
    .incbin "out/compact.bin"
.bss
.balign 16
boxes: .zero 32768
context: .zero 128
.ifdef EMP_FOLD
buffer: .zero 62464
record: .zero 1024
.else
buffer: .zero 56320
record: .zero 768
.endif
size: .zero 8
argc: .zero 4
transferred: .zero 4
last: .zero 1
