# Windows x64 timing adapter only. RCX mailbox, RDX reviewed engine pointer,
# R8D repetitions in [1, 32768]. Return sum of steps or -1 for wrong count.
.intel_syntax noprefix
.text
.globl run_batch
run_batch:
    mov rax, -1
    lea r9d, [r8-1]
    cmp r9d, 32767
    ja .out
    push rbx
    push rsi
    push rdi
    push r12
    sub rsp, 40
    mov rbx, rcx
    mov rsi, rdx
    mov edi, r8d
    xor r12d, r12d
.loop:
    mov rcx, rbx
    call rsi
    mov eax, [rbx + 8]
    add r12, rax
    dec edi
    jnz .loop
    mov rax, r12
    add rsp, 40
    pop r12
    pop rdi
    pop rsi
    pop rbx
.out:
    ret
