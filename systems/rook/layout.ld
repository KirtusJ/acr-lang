ENTRY(start)
SECTIONS {
 . = 0x8000;
 .text : { *(.entry) *(.text*) }
 .rodata : { *(.rodata*) }
 .data : { *(.data*) }
 ASSERT(SIZEOF(.data) == 0, "payload is read-only, initialize state in BSS")
 ASSERT(. <= 0x17e00, "payload exceeds BIOS read")
 . = 0x20000;
 .bss (NOLOAD) : { *(.bss*) *(COMMON) }
 ASSERT(. <= 0x30000, "BSS overflow")
 /DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) }
}
