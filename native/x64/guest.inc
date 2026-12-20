# Same checked native leaves and calls in an ELF process and a UEFI test.
# A dot is replaced with the low hex digit of a checked result, or a status
# letter, only after comparing the entire word and the return status.
.text
.macro trial fn, a, b, c, status, want, initial=-42
    mov qword ptr [rip+word], \initial
    movabs rcx, \a
    movabs rdx, \b
    movabs r8, \c
    lea r9, [rip+word]
    call \fn
    cmp eax, \status
    jne .LfailedCall
    mov rdx, [rip+word]
    movabs r8, \want
    cmp rdx, r8
    jne .LfailedCall
    .if \status == 0
        and edx, 15
        lea r8, [rip+.LhexDigits]
        mov al, [r8+rdx]
    .elseif \status == 37
        mov al, 'R'
    .else
        mov al, 'O'
    .endif
    mov [rbx], al
    inc rbx
.endm

cycle:
    push rbx
    sub rsp, 32
    lea rbx, [rip+report+4]
.ifdef SHARED_TRIALS
    trial claim,   1, 5, 0, 0, 1, 0
    trial claim,   4, 5, -1, 0, 5, 1
.ifdef WRONG_EXPECTATION
    trial claim,   2, 5, 0, 0, 5, 4
.else
    trial claim,   2, 5, 0, 37, 4, 4
.endif
    trial claim,   1, -1, 0, 0, -1, -2
    trial claim,   1, -1, 0, 33, -1, -1
    trial claim,   4, 0, 0, 33, -2, -2
    trial claim,   0, 0, 0, 0, 0, 0
    trial claim,   0, 0, 0, 37, 1, 1
    trial claim,  -1, -1, 0, 0, -1, 0
.else
    trial credit,  10, 4, 18, 0, 14
    trial credit,  10, 9, 15, 0, 15
    # A bad expectation tests failure reporting without changing code under test.
.ifdef WRONG_EXPECTATION
    trial credit,  -3, 4, -2, 0, 1
.else
    trial credit,  -3, 4, -2, 0, -2
.endif
    trial credit,  -1, 1, -2, 37, -42
    trial reserve,  0, 0, 0, 0, 0
    trial reserve, -1, 0, 0, 0, -2
    trial sum,      3, 4, 5, 0, 12
    trial sum,     -1, 1, 0, 33, -42
    trial sum,     -2, 1, 1, 33, -42
.endif
    xor eax, eax
    jmp .LdoneCalls
.LfailedCall:
    mov eax, 1
.LdoneCalls:
    add rsp, 32
    pop rbx
    ret

.LhexDigits: .ascii "0123456789abcdef"
.balign 16
.ifdef SHARED_TRIALS
claim:
    .incbin "out/emx-guest/claim.bin"
.else
credit:
    .incbin "out/emx-guest/credit.bin"
reserve:
    .incbin "out/emx-guest/reserve.bin"
sum:
    .incbin "out/emx-guest/sum.bin"
.endif
.data
.balign 8
word: .quad 0
report: .ascii "EMX .........\n"
