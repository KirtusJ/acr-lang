# Private adapter shared by the two file drivers. Requires a new zeroed
# object per job, both images and lengths installed. R12 points to the
# 128-byte context after the two mailboxes. RSP 16-byte aligned at calls.
# Clobbers volatile integer registers, RBX, RSI and RDI. Preserves R12-15.
# File length (0..2^32-1), chunk or record size and u64 credit set by driver.
.set First,-32768
.set Second,-16384
.set Bytes,0
.set Chunk,8
.set Left,16
.set Calls,24
.set Spent,32
.set Attempts,40
.set Committed,48
.set Phase,56
.set Reason,60
.set Where,64
.set Pending,68

.ifdef EMP_FOLD
.include "cmd/fold.inc"
.else
.flow_init:
    sub rsp, 40
    mov rax, [r12+Bytes]
    mov ecx, [r12+Chunk]
    xor edx, edx
    div rcx
    test rdx, rdx
    setnz dl
    movzx edx, dl
    add rax, rdx
    # Two zero-credit probes, two calls per chunk, two at EOF.
    lea rax, [rax+rax+4]
    mov [r12+Attempts], rax
    lea rbx, [r12+First]
    mov dword ptr [rbx+500], 144
    mov dword ptr [r12+Phase], 1
    call .probe
    jne .flow_reject
    cmp dword ptr [rbx+1034], 0x01000090
    jne .flow_reject
    lea rbx, [r12+Second]
    mov dword ptr [rbx+500], 256
    mov dword ptr [r12+Phase], 2
    call .probe
    jne .flow_reject
    cmp dword ptr [rbx+1034], 0x00200100
    jne .flow_reject
    jmp .flow_ready

.endif
.probe:
    sub rsp, 40
    # Zero budget. No cell can run, even with a malformed interface.
    mov dword ptr [rbx+504], 0
    inc qword ptr [r12+Calls]
    mov rcx, rbx
    call engine
    add rsp, 40
    cmp dword ptr [rbx], 32
    jne .probe_bad
    cmp dword ptr [rbx+4], 16
    jne .probe_bad
    cmp dword ptr [rbx+8], 0
    jne .probe_bad
    cmp byte ptr [rbx+1029], 1
    # Each failure leaves ZF clear. Return with the comparison intact.
.probe_bad:
    ret

.ifndef EMP_FOLD
# Driver has copied exactly EAX bytes to A input at relative byte 34.
# The only valid zero-length offer is EOF. Ready=0, complete=6.
.flow_push:
    sub rsp, 40
    cmp dword ptr [r12+Phase], 0
    jne .flow_broken
    mov ecx, [r12+Chunk]
    cmp [r12+Bytes], rcx
    cmovb ecx, [r12+Bytes]
    cmp eax, ecx
    jne .flow_broken
    mov eax, eax             # explicitly zero the upper half for addressing
    mov [r12+Pending], eax
    lea rbx, [r12+First]
    mov [rbx+544], al
    test eax, eax
    setz byte ptr [rbx+545]
    lea rdi, [rbx+rax+546]
    mov ecx, 110
    sub ecx, eax
    xor eax, eax
    rep stosb
    mov dword ptr [r12+Phase], 3
    call .charge
    jc .flow_broken
    cmp dword ptr [rbx], 0
    jne .flow_reject
    cmp dword ptr [rbx+12], 256
    jne .flow_reject
    movzx eax, byte ptr [rbx+64]
    cmp rax, [rbx+16]
    jne .flow_reject
    cmp eax, 55
    ja .flow_reject
    lea rsi, [rbx+64]
    lea rbx, [r12+Second]
    lea rdi, [rbx+544]
    mov ecx, 28
    rep movsq
    mov dword ptr [r12+Phase], 4
    call .charge
    jc .flow_broken
    cmp dword ptr [rbx], 0
    jne .flow_reject
    cmp dword ptr [rbx+12], 32
    jne .flow_reject
    mov rax, [rbx+16]
    cmp rax, [r12+First+16]
    jne .flow_reject
    # Single owner. Both replies accepted before either state changes.
    lea rsi, [r12+First+32]
    lea rdi, [r12+First+512]
    mov ecx, 4
    rep movsq
    lea rsi, [rbx+32]
    lea rdi, [rbx+512]
    mov ecx, 4
    rep movsq
    mov eax, [r12+Pending]
    test eax, eax
    jz .flow_done
    add [r12+Committed], rax
    sub [r12+Bytes], rax
.endif
.flow_ready:
    xor eax, eax
    mov [r12+Phase], eax
    add rsp, 40
    ret
.flow_done:
    mov rax, [r12+Attempts]
    cmp [r12+Calls], rax
    jne .flow_broken
    mov eax, 6
    jmp .flow_exit
.flow_reject:
    mov eax, [rbx]
    mov [r12+Reason], eax
    mov eax, [rbx+4]
    mov [r12+Where], eax
    mov eax, [r12+Phase]
    jmp .flow_exit
.flow_broken:
    mov eax, 5
.flow_exit:
    mov [r12+Phase], eax
    add rsp, 40
    ret

.charge:
    mov rax, [r12+Calls]
    cmp rax, [r12+Attempts]
    jae .charge_bad
    inc qword ptr [r12+Calls]
    mov eax, 1048576
    cmp [r12+Left], rax
    cmovb eax, [r12+Left]
    mov [rbx+504], eax
    # Reserve the offer. No refund until the synchronous call returns.
    sub [r12+Left], rax
    add [r12+Spent], rax
    sub rsp, 40
    mov rcx, rbx
    call engine
    add rsp, 40
    mov eax, [rbx+504]
    sub eax, [rbx+8]
    jb .charge_bad
    add [r12+Left], rax
    sub [r12+Spent], rax
    clc
    ret
.charge_bad:
    stc
    ret
