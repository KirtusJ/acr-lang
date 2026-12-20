ENTRY(start)
SECTIONS {
 . = 0x8000;
 .text : { *(.entry) *(.text*) }
 .rodata : { *(.rodata*) }
 .data : { *(.data*) }
 ASSERT(. <= 0x9e00, "payload exceeds BIOS read")
 . = 0x10000;
 .bss (NOLOAD) : { *(.bss*) *(COMMON) }
 ASSERT(. <= 0x20000, "BSS overflow")
 /DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) }
}
