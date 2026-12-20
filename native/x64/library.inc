# Closed PE32+ format. No arbitrary object input, relocation processing,
# imports, TLS or load-time entry. The code has no absolute references.
# File layout: headers 0..511, metadata 512..1023, then 1..4 code blocks.
.equ META,      512
.equ CODE,     1024
.equ SLOT,      128
.equ MAX_FUN,    16
.equ ADDRS,      64
.equ NAMES,     128
.equ ORDINALS,  192
.equ SPELLING,  224
.equ LENGTHS,   368
.equ DATA_RVA, 0x1000
.equ TEXT_RVA, 0x2000

.section .rdata,"dr"
.Limage:
    .ascii "MZ"
    .zero 58
    .long 0x80
    .zero 64
    .ascii "PE\0\0"
    .short 0x8664, 2
    .long 0,0,0
    .short 240, 0x2022
    .short 0x20b
    .byte 0,0
.LcodeSize:
    .long 0,512,0,0,TEXT_RVA
    .quad 0x180000000
    .long 4096,512
    .short 6,0,0,0,6,0
    .long 0,0x3000,512,0
    .short 3,0x160
    .quad 0x100000,4096,0x100000,4096
    .long 0,16
    .long DATA_RVA,512
    .zero 15*8
    .ascii ".rdata\0\0"
    .long 512,DATA_RVA,512,META,0,0
    .short 0,0
    .long 0x40000040
    .ascii ".text\0\0\0"
.LtextSize:
    .long 0,TEXT_RVA,0,CODE,0,0
    .short 0,0
    .long 0x60000020
    .zero META-(.-.Limage)
    # IMAGE_EXPORT_DIRECTORY. Ordinal base one, names in ASCII order.
    .long 0,0,0,DATA_RVA+40,1
    .long 0,0,DATA_RVA+ADDRS,DATA_RVA+NAMES,DATA_RVA+ORDINALS
    .asciz "Emperor.dll"
.LimageEnd:
.set SIZE_OFF, .LcodeSize-.Limage
.set TEXT_OFF, .LtextSize-.Limage
.set PREFIX_SIZE, .LimageEnd-.Limage
.bss
.balign 8
functions: .zero 4
slotIndex: .zero 4
packed: .zero 1
verifying: .zero 1
wideName: .zero 18

.text
.pack:
    mov byte ptr [rip+packed], 1
.library:
    mov eax, [rip+argc]
    sub eax, 3
    test eax, 1
    jnz .usage
    shr eax, 1
    dec eax
    cmp eax, MAX_FUN
    jae .usage
    inc eax
    jmp .initImage

# Make a second canonical file from bounded fields at FIXED offsets. No
# untrusted RVA is ever dereferenced. Compare every byte, including slack.
.verify:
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
    cmp eax, CODE+512
    jb .invalidImage
    mov byte ptr [rip+verifying], 1
    mov eax, [rip+input+META+20]
    dec eax
    cmp eax, MAX_FUN
    jae .invalidImage
    inc eax
.initImage:
    mov [rip+functions], eax
    lea rsi, [rip+.Limage]
    lea rdi, [rip+output]
    mov ecx, OFFSET PREFIX_SIZE
    rep movsb
    mov [rip+output+META+20], eax
    mov [rip+output+META+24], eax
    cmp byte ptr [rip+sharedMode], 0
    je .extent
    mov dword ptr [rip+output+META+384], 0x31534143   # CAS1
.extent:
    shl eax, 7
    add eax, 511
    and eax, -512
    lea rdi, [rip+output]
    mov [rdi+SIZE_OFF], eax
    mov [rdi+TEXT_OFF], eax
    mov [rdi+TEXT_OFF+8], eax
    lea edx, [rax+CODE]
    mov [rip+outputSize], edx
    cmp byte ptr [rip+verifying], 0
    je .pad
    cmp edx, [rip+size]
    jne .invalidImage
.pad:
    lea rdi, [rip+output+CODE]
    mov ecx, eax
    mov al, 0xcc
    rep stosb
.nextSymbol:
    mov ecx, [rip+slotIndex]
    cmp byte ptr [rip+verifying], 0
    jne .fromImage
    shl ecx, 4
    mov rsi, [r13+rcx+16]
    jmp .symbolStart
.fromImage:
    lea eax, [rcx+rcx*8]
    lea rsi, [rip+input+META+SPELLING]
    add rsi, rax
    lea rdi, [rip+wideName]
    xor eax, eax
    mov ecx, 8
.widen:
    lodsb
    stosw
    loop .widen
    lea rsi, [rip+wideName]
    jmp .symbolStart

.libraryFile:
    mov ecx, [rip+slotIndex]
    lea edx, [rcx+rcx*8]
    lea rdi, [rip+output+META+SPELLING]
    mov rax, [rip+symbol]
    mov [rdi+rdx], rax
    test ecx, ecx
    jz .ordered
    # Zero-padded short names compare in dictionary order after BSWAP.
    mov r8, [rdi+rdx-9]
    bswap rax
    bswap r8
    cmp rax, r8
    jbe .badName
.ordered:
    lea rdi, [rip+output+META]
    add edx, DATA_RVA+SPELLING
    mov [rdi+NAMES+rcx*4], edx
    mov [rdi+ORDINALS+rcx*2], cx
    mov eax, ecx
    shl eax, 7
    add eax, TEXT_RVA
    mov [rdi+ADDRS+rcx*4], eax
    cmp byte ptr [rip+verifying], 0
    jne .imageSlot
    shl ecx, 4
    mov rcx, [r13+rcx+24]
    jmp .loadFunction
.imageSlot:
    lea rsi, [rip+input+META+LENGTHS]
    movzx eax, byte ptr [rsi+rcx]
    shl ecx, 7
    lea rsi, [rip+input+CODE]
    add rsi, rcx

# RSI = source bytes, EAX = byte count. Check the copy in its final slot.
.append:
    cmp eax, SLOT
    ja .invalidImage
    mov edx, [rip+slotIndex]
    lea rdi, [rip+output+META+LENGTHS]
    mov [rdi+rdx], al
    shl edx, 7
    lea rdi, [rip+output+CODE]
    add rdi, rdx
    mov rbx, rdi
    mov ecx, eax
    rep movsb
    mov rcx, rbx
    mov edx, eax
    call .checkByMode
    test eax, eax
    jnz .invalidImage
    inc dword ptr [rip+slotIndex]
    mov eax, [rip+slotIndex]
    cmp eax, [rip+functions]
    jb .nextSymbol
    cmp byte ptr [rip+verifying], 0
    jne .compareImage
    mov rcx, [r13+8]
    call .path
    test edx, edx
    jnz .io
    jmp .publishFile
.compareImage:
    lea rsi, [rip+input]
    lea rdi, [rip+output]
    mov ecx, [rip+outputSize]
    repe cmpsb
    je .success
.invalidImage:
    lea rsi, [rip+.LbadImage]
    mov edi, OFFSET .LbadImageLen
    mov r15d, 1
    jmp .report
.badName:
    cmp byte ptr [rip+verifying], 0
    jne .invalidImage
    jmp .usage
.section .rdata,"dr"
.LbadImage: .ascii "emx: invalid native library or instruction stream\n"
.set .LbadImageLen, .-.LbadImage
.text
