# Optional PR 3 test. Three fixed .emp programs and two bytes per turn.
# No host service supplies movement, contacts, fruit selection or tile values.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    and rsp, -16
    sub rsp, 32
    lea r12, [rip+movebox]
    lea r13, [rip+snakebox]
    lea rbp, [rip+tilesbox]
    lea r14, [rip+digits]
    lea r15, [rip+turns]
.turn:
    lea rax, [rip+limit]
    cmp r15, rax
    je .done
    ja .error
    mov al, [r13+516]
    mov [r12+514], al
    mov al, [r15]
    mov [r12+515], al
    mov rcx, r12
    call engine
    cmp dword ptr [r12], 0
    jne .error
    cmp qword ptr [r12+16], 255
    ja .error
    mov al, [r12+16]
    mov [r13+512], al
    mov al, [r15+1]
    mov [r13+515], al
    add r15, 2
    mov rcx, r13
    call engine
    cmp dword ptr [r13], 0
    jne .error
    cmp dword ptr [r13+12], 226
    jne .error
    cmp qword ptr [r13+16], 3
    ja .error
    mov rbx, r13
    jmp .emit
.next:
    cmp rbx, rbp
    je .turn
    # A loss retains the previous state. Otherwise transfer the result.
    cmp qword ptr [r13+16], 2
    je .kept
    movzx ecx, byte ptr [r13+32]
    test ecx, ecx
    jz .error
    cmp ecx, 224
    ja .error
    mov ax, [r13+32]
    mov [r13+513], ax
    lea rdi, [r13+516]
    lea rsi, [r13+34]
    mov ecx, 224
    rep movsb
.kept:
    # Raster accepts a byte count followed by a list of tiles.
    mov al, [r13+513]
    mov [rbp+512], al
    lea rsi, [r13+516]
    lea rdi, [rbp+513]
    mov ecx, 224
    rep movsb
    mov rcx, rbp
    call engine
    cmp dword ptr [rbp], 0
    jne .error
    mov rbx, rbp
.emit:
    .include "pcpos/frame.inc"
.balign 16
engine:
    .incbin "out/compact.bin"
digits:
    .ascii "0123456789abcdef"
turns:
    .incbin "out/arcade.turns"
limit:

.data
line:
    .ascii "EP3 "
payload:
    .zero 576
    .byte 10
endline:
.balign 16
movebox:
    .zero 496
    .long moveend-moveimage, 4, 1048576, 0
    .byte 16, 14
    .zero 510
moveimage:
    .incbin "out/arcade_move.emp"
moveend:
    .zero 16384-(.-movebox)
snakebox:
    .zero 496
    .long snakeend-snakeimage, 228, 1048576, 0
    .byte 0, 12, 108, 0, 105,104,103,102,101,100,116,132,148,149,150,151
    .zero 496
snakeimage:
    .incbin "out/arcade_snake.emp"
snakeend:
    .zero 16384-(.-snakebox)
tilesbox:
    .zero 496
    .long tilesend-tilesimage, 225, 1048576, 0
    .zero 512
tilesimage:
    .incbin "out/arcade_raster.emp"
tilesend:
    .zero 16384-(.-tilesbox)
