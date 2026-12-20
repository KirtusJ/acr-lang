# Windows x64, freestanding. One job runs a bundle of ordinary profile-1
# images. Only this caller owns file handles, lengths and persistent memory.
.intel_syntax noprefix
.set ARG_UNIT, 2
.set MaxImages, 512
.set MaxBytes, 67108864
.set MaxTurns, 2000000
.set MaxSteps, 1000000000
.set F, 512
.set O, 32
.text
.include "cmd/args.inc"
.include "cmd/format.inc"
.include "cmd/read.inc"
.include "cmd/write.inc"
.include "cmd/stream_io.inc"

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
    cmp dword ptr [rip+argc], 2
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
    cmp dword ptr [rip+argc], 5
    jne .usage
    mov rcx, [r13]
    call .path
    test edx, edx
    jnz .bundleIO
    lea rdx, [rip+bundle]
    mov r8d, MaxImages * 8208
    call .read
    test edx, edx
    jnz .bundleIO

    # Parse N only after establishing the header extent. One private
    # mailbox per image keeps a stable copy across nonsequential turns.
    lea rsi, [rip+bundle]
    lea r14, [rsi+rax]
    lea rbx, [rip+boxes]
.probe:
    inc dword ptr [rip+image]
    cmp dword ptr [rip+image], MaxImages
    ja .badCount
    mov rdx, r14
    sub rdx, rsi
    cmp rdx, 16
    jb .badHeader
    movzx ecx, word ptr [rsi+8]
    test ecx, ecx
    jz .badCount
    cmp ecx, 1024
    ja .badCount
    lea ecx, [rcx*8+16]
    cmp rcx, rdx
    ja .badCount
    cmp byte ptr [rsi+5], 1
    jne .badProfile
    cmp word ptr [rsi+10], 256
    jne .badInput
    cmp word ptr [rsi+12], 256
    jne .badOutput
    mov [rbx+496], ecx
    mov dword ptr [rbx+500], 256
    lea rdi, [rbx+1024]
    rep movsb
    # A zero-credit probe for every image, including unreachable ones.
    # At most MaxImages probes. None can execute a cell or spend credit.
    mov rcx, rbx
    call engine
    cmp dword ptr [rbx], 32
    jne .core
    cmp dword ptr [rbx+4], 16
    jne .broken
    cmp dword ptr [rbx+8], 0
    jne .broken
    add rbx, 16384
    cmp rsi, r14
    jb .probe
    mov eax, [rip+image]
    mov [rip+imageCount], eax
    mov dword ptr [rip+image], 1

    mov rcx, [r13+8]
    call .path
    test edx, edx
    jnz .inputIO
    lea rdx, [rip+input]
    mov r8d, MaxBytes
    call .read
    test edx, edx
    jnz .inputIO
    mov [rip+inputSize], rax
    mov rsi, [r13+16]
    lea rcx, [rip+.dash]
    call .Lmatch
    test eax, eax
    jnz .ready
    mov rcx, [r13+16]
    call .path
    test edx, edx
    jnz .assetIO
    lea rdx, [rip+asset]
    mov r8d, MaxBytes
    call .read
    test edx, edx
    jnz .assetIO
    mov [rip+assetSize], rax
.ready:
    mov rcx, [r13+24]
    call .path
    test edx, edx
    jnz .outputPath
    # Initial F0..11, output and scratch start zero. Read input at 0.
    lea rbx, [rip+boxes]
    lea rdi, [rbx+F+96]
    lea r8, [rip+input]
    mov r9, [rip+inputSize]
.window:
    # R8 points to the requested offset, R9 is the available length.
    # F12..14 are contiguous u64 sizes, F15 is the window extent.
    lea rsi, [rip+inputSize]
    mov ecx, 3
    rep movsq
    mov eax, 128
    cmp r9, rax
    cmovb eax, r9d
    stosq
    mov ecx, eax
    mov rsi, r8
    rep movsb
    mov ecx, 128
    sub ecx, eax
    xor eax, eax
    rep stosb

    # Charge each execution turn before dispatch. Reserve the offer,
    # then refund only the unused part of a valid synchronous reply.
    cmp dword ptr [rip+turns], MaxTurns
    jae .turnLimit
    inc dword ptr [rip+turns]
    mov eax, MaxSteps
    sub eax, [rip+steps]
    mov ecx, 1048576
    cmp eax, ecx
    cmova eax, ecx
    add [rip+steps], eax
    mov [rbx+504], eax
    mov rcx, rbx
    call engine
    mov eax, [rbx+504]
    sub eax, [rbx+8]
    jb .broken
    sub [rip+steps], eax
    cmp dword ptr [rbx], 0
    jne .core
    cmp dword ptr [rbx+12], 256
    jne .broken

    # All wire fields are unsigned 64-bit values. Check their full width
    # before using them as indices or narrowing them to byte counts.
    mov r12, [rbx+16]
    mov eax, [rip+imageCount]
    cmp r12, rax
    ja .badNext
    mov rax, [rip+outputSize]
    mov rcx, [rbx+O+112]        # O14 append count
    cmp rcx, 128
    ja .badAppend
    lea rdx, [rax+rcx]
    cmp rdx, MaxBytes
    ja .outputLimit
    mov r8, [rbx+O+120]         # O15 one-based offset slot, 0 disables
    cmp r8, 8192
    ja .badSlot
    test r8, r8
    jz .append
    lea rdi, [rip+scratch]
    mov [rdi+r8*8-8], rax       # pre-append F14
.append:
    lea rsi, [rbx+O+128]
    lea rdi, [rip+output]
    add rdi, rax
    rep movsb
    mov [rip+outputSize], rdx

    # O12/O13 select a window after both writes, including on the final
    # turn. Invalid requests discard all private work before publication.
    mov rax, [rbx+O+96]
    cmp rax, 4
    ja .badSource
    lea rsi, [rip+sizes]
    mov r9, [rsi+rax*8]
    mov rdx, [rbx+O+104]
    sub r9, rdx
    jb .badOffset
    test r12, r12
    jz .commit
    lea rsi, [rip+sources]
    mov r8, [rsi+rax*8]
    add r8, rdx
    mov [rip+image], r12d
    lea rsi, [rbx+O]
    dec r12d
    shl r12d, 14
    lea rbx, [rip+boxes]
    add rbx, r12
    lea rdi, [rbx+F]
    mov ecx, 12
    rep movsq
    jmp .window
.commit:
    cmp qword ptr [rip+outputSize], 0
    je .empty
    call .publish
    test edx, edx
    jnz .outputIO
    xor ebp, ebp
    mov edx, -1
    xor r15d, r15d
    jmp .report

# Core status and cell offset pass through. Host errors use status >=256
# and a header or reply byte offset where applicable. Never log file bytes.
.core:
    mov ebp, [rbx]
    mov edx, [rbx+4]
    test ebp, ebp
    jz .broken
    lea r10, [rip+.coreName]
    mov r11d, 4
    mov r15d, 1
    jmp .report
.coreName: .ascii "core"
.macro reject label, status, name, off=-1, rc=1
\label:
    mov ebp, \status
    mov edx, \off
    lea r10, [rip+1f]
    mov r11d, OFFSET .nameSize\@
    mov r15d, \rc
    jmp .report
1:  .ascii "\name"
    .set .nameSize\@, .-1b
.endm
reject .bundleIO, 256, bundle_file, -1, 2
reject .inputIO, 257, input_file, -1, 2
reject .assetIO, 258, asset_file, -1, 2
reject .outputPath, 259, output_path, -1, 2
reject .outputIO, 260, output_file, -1, 2
reject .badHeader, 261, incomplete_header, 0
reject .badCount, 262, image_extent, 8
reject .badProfile, 263, profile, 5
reject .badInput, 264, input_width, 10
reject .badOutput, 265, output_width, 12
reject .broken, 266, invalid_reply
reject .turnLimit, 267, turn_limit
reject .badNext, 268, next_image
reject .badSource, 269, source, 96
reject .badOffset, 270, source_offset, 104
reject .badAppend, 271, append_count, 112
reject .badSlot, 272, scratch_slot, 120
reject .outputLimit, 273, output_limit, 112
reject .empty, 274, empty_output

.report:
    mov ebx, edx
    lea rdi, [rip+record]
    literal .Lstatus
    mov eax, ebp
    call .Ldecimal
    literal .imageKey
    mov eax, [rip+image]
    call .Ldecimal
    literal .Loffset
    mov eax, ebx
    call .Ldecimal
    literal .turnsKey
    mov eax, [rip+turns]
    call .Ldecimal
    literal .Lspent
    mov eax, [rip+steps]
    call .Ldecimal
    literal .bytesKey
    xor eax, eax
    test r15d, r15d
    cmovz eax, [rip+outputSize]
    call .Ldecimal
    mov ecx, -11
    test r15d, r15d
    jz .endRecord
    literal .errorKey
    mov rsi, r10
    mov ecx, r11d
    rep movsb
    mov al, '"'
    stosb
    mov ecx, -12
.endRecord:
    mov ax, 0x0a7d
    stosw
    lea rsi, [rip+record]
    sub rdi, rsi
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
    jnz .done
    mov r15d, 2
.done:
    mov ecx, r15d
    call ExitProcess
    ud2

.imageKey: .ascii ",\"image\":"
.set .Llen_.imageKey, .-.imageKey
.turnsKey: .ascii ",\"turns\":"
.set .Llen_.turnsKey, .-.turnsKey
.bytesKey: .ascii ",\"bytes\":"
.set .Llen_.bytesKey, .-.bytesKey
.errorKey: .ascii ",\"error\":\""
.set .Llen_.errorKey, .-.errorKey
.dash: .asciz "-"
.guide:
    .ascii "Emperor binary stream adapter   Windows x64\n"
    .ascii "empstream BUNDLE INPUT ASSET_OR_- NEW_OUTPUT\n"
    .ascii "Use trusted local disk paths and 1..512 concatenated 256-in/256-out profile-1 images.\n"
    .ascii "Limits: 64 MiB per data file, 2000000 turns, 1000000000 steps.\n"
.set .guideSize, .-.guide
.balign 16
engine:
    .incbin "out/stream-engine.bin"

.data
.balign 8
sources: .quad input, input, asset, output, scratch
sizes: .quad 0
inputSize: .quad 0
assetSize: .quad 0
outputSize: .quad 0
scratchSize: .quad 65536

.bss
.balign 16
boxes: .zero MaxImages * 16384
bundle: .zero MaxImages * 8208
input: .zero MaxBytes
asset: .zero MaxBytes
output: .zero MaxBytes
scratch: .zero 65536
record: .zero 256
size: .zero 8
image: .zero 4
imageCount: .zero 4
turns: .zero 4
steps: .zero 4
argc: .zero 4
transferred: .zero 4
last: .zero 1
