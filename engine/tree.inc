# Direct branches only. Entry has the zero-extended opcode in r11d.
    cmp r11d, 0x20
    jae .Lupper
    cmp r11d, 0x10
    jae .Lgroup16
.Lgroup0:
    cmp r11d, 0
    je .return
    cmp r11d, 1
    je .const
    cmp r11d, 2
    je .put
    cmp r11d, 3
    je .high
    cmp r11d, 4
    je .get8
    cmp r11d, 5
    je .get64
    jmp .inconsistent
.Lgroup16:
    cmp r11d, 16
    je .plus
    cmp r11d, 17
    je .minus
    cmp r11d, 18
    je .product
    cmp r11d, 19
    je .divide
    cmp r11d, 20
    je .remainder
    cmp r11d, 21
    je .and
    cmp r11d, 22
    je .or
    cmp r11d, 23
    je .xor
    cmp r11d, 24
    je .left
    cmp r11d, 25
    je .right
    jmp .inconsistent
.Lupper:
    cmp r11d, 0x30
    jb .Lgroup32
    cmp r11d, 0x40
    jae .Lgroup64
    jmp .Lgroup48
.Lgroup32:
    cmp r11d, 32
    je .eq
    cmp r11d, 33
    je .lt
    cmp r11d, 34
    je .select
    cmp r11d, 35
    je .require
    jmp .inconsistent
.Lgroup48:
    cmp r11d, 48
    je .Lif
    cmp r11d, 49
    je .Ljump
    cmp r11d, 50
    je .Lend
    cmp r11d, 51
    je .Lrepeat
    jmp .inconsistent
.Lgroup64:
    cmp r11d, 0x45
    jbe .Lmemory
    jmp .inconsistent
