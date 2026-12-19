# Exclusive operand limits must be powers of two. Reserved opcodes
# use ffffffff. A high bit of 1 in byte zero permits any u32 k at
# this stage. REPEAT receives its separate range check in .block.
.macro limits x, y, z, imm
    .byte (\imm << 7), (256-\x), (256-\y), (256-\z)
.endm
    limits 16,1,1,0
    limits 16,1,1,1
    limits 16,16,1,0
    limits 16,16,1,1
    .rept 2
    limits 16,16,1,0
    .endr
    .fill 10,4,-1
    .rept 10
    limits 16,16,16,0
    .endr
    .fill 6,4,-1
    limits 8,16,16,0
    limits 8,16,16,0
    limits 16,16,8,0
    limits 8,1,1,0
    .fill 12,4,-1
    limits 8,1,1,0
    limits 1,1,1,0
    limits 2,1,1,0
    limits 1,16,1,1
    .fill 12,4,-1
    .rept 6
    limits 16,16,1,0
    .endr
