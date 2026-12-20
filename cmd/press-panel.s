# Folio Press, Windows x64. The four bindings choose files and one bundle.
# Only the sibling empstream.exe executes programs or writes documents.
.intel_syntax noprefix
.set MaxPath, 240
.set Filter, 16
.set InSpec, 16
.set OutSpec, 24
.set RowSize, 32

# Store English labels once. Widen to UTF-16 at startup. Selected file
# paths stay in their native UTF-16 representation throughout.
.section .rdata,"dr"
.macro label name, value
    .set \name, wideText + (.-textStart)*2
    .asciz "\value"
.endm
textStart:
label title, "Folio Press"
label instruction, "What would you like to do?"
label newOnly, "Choose a new name when you save. Existing files stay unchanged."
label createLabel, "Create PDF\nTypeset a plain text document."
label figureLabel, "Create with figure\nAdd a P6 PPM image at a line containing only !"
label previewLabel, "Preview as HTML\nSave a browser preview of a Folio Press PDF."
label extractLabel, "Extract text\nSave the text from a Folio Press PDF."
label openText, "Choose a Press text document"
label openPdf, "Choose a PDF made with Folio Press"
label openPpm, "Choose a P6 PPM figure"
label savePdf, "Save a new PDF"
label saveHtml, "Save a new HTML preview"
label saveText, "Save a new text file"
label textDescription, "Text documents (*.txt)"
label pdfDescription, "PDF documents (*.pdf)"
label ppmDescription, "P6 portable pixmaps (*.ppm)"
label htmlDescription, "HTML documents (*.html)"
label textPattern, "*.txt"
label pdfPattern, "*.pdf"
label ppmPattern, "*.ppm"
label htmlPattern, "*.html"
label success, "File saved"
label failure, "Folio Press could not finish"
label invalid, "Use the requested file types on a local disk. Choose a new output name. Keep each full path within 240 characters."
label unavailable, "Check that empstream.exe and the Emperor bundles are in the Folio Press folder."
label rejected, "The program rejected the input or reached a limit. Check the file format and try again."
label writeError, "Check the files, the available disk space and permission to create a new file. Check the destination before retrying."
label dialogError, "Windows could not open the document picker."
label runArg, "--run"
label checkArg, "--check"
label createArg, "create"
label figureArg, "figure"
label previewArg, "preview"
label extractArg, "extract"
label dash, "-"
label runnerName, "empstream.exe"
label pressName, "press.emps"
label proofName, "proof.emps"
label extractName, "extract.emps"
.set textLength, .-textStart

.balign 8
# IFileDialog filter name and pattern, then picker title.
textIn: .quad textDescription, textPattern, openText
pdfIn: .quad pdfDescription, pdfPattern, openPdf
ppmIn: .quad ppmDescription, ppmPattern, openPpm
textOut: .quad textDescription, textPattern, saveText
pdfOut: .quad pdfDescription, pdfPattern, savePdf
htmlOut: .quad htmlDescription, htmlPattern, saveHtml
bindings:
    .quad createArg, pressName, textIn, pdfOut
    .quad figureArg, pressName, textIn, pdfOut
    .quad previewArg, proofName, pdfIn, htmlOut
    .quad extractArg, extractName, pdfIn, textOut
# CommCtrl.h packs TASKDIALOG_BUTTON and TASKDIALOGCONFIG on one byte.
buttons:
    .long 101
    .quad createLabel
    .long 102
    .quad figureLabel
    .long 103
    .quad previewLabel
    .long 104
    .quad extractLabel
task:
    .long taskEnd-task
    .quad 0, 0
    .long 0x18, 8                 # command links, allow cancellation, Cancel
    .quad title, 0, instruction, 0
    .long 4
    .quad buttons
    .long 101, 0
    .quad 0
    .long 0
    .quad 0, 0, 0, 0, 0, newOnly, 0, 0
    .long 0
taskEnd:
.if taskEnd-task != 160
    .error "TASKDIALOGCONFIG layout"
.endif
openClass:
    .long 0xdc1c5a9c
    .short 0xe88a,0x4dde
    .byte 0xa5,0xa1,0x60,0xf8,0x2a,0x20,0xae,0xf7
saveClass:
    .long 0xc0b4e2f3
    .short 0xba21,0x4773
    .byte 0x8d,0xba,0x33,0x5e,0xc9,0x46,0xeb,0x8b
fileDialog:
    .long 0x42f85136
    .short 0xdb7e,0x439c
    .byte 0x85,0xf1,0xe4,0x07,0x5d,0x13,0x5f,0xc8

.data
.balign 8
paths: .quad runner, bundle
source: .quad 0
figure: .quad dash
target: .quad 0
inherit:
    .long 24,0
    .quad 0
    .long 1,0

.bss
.balign 8
wideText: .zero textLength*2
folder: .zero 512
runner: .zero 512
bundle: .zero 512
normalized: .zero 512
drive: .zero 8
command: .zero 2432
startup: .zero 104
process: .zero 24
readEnd: .zero 8
writeEnd: .zero 8
picker: .zero 8
item: .zero 8
reply: .zero 256
length: .zero 4
transferred: .zero 4
argc: .zero 4
choice: .zero 4
interactive: .zero 4
dry: .zero 4
result: .zero 4

.text
.global start
start:
    cld
    and rsp, -16
    sub rsp, 96
    lea rdi, [rip+wideText]
    lea rsi, [rip+textStart]
    mov ecx, OFFSET textLength
.widen:
    movzx eax, byte ptr [rsi]
    inc rsi
    stosw
    dec ecx
    jnz .widen
    call GetCommandLineW
    mov rcx, rax
    lea rdx, [rip+argc]
    call CommandLineToArgvW
    test rax, rax
    jz .usage
    mov r12, rax
    mov eax, [rip+argc]
    cmp eax, 1
    je .gui
    cmp eax, 2
    jne .arguments
    mov rcx, [r12+8]
    lea rdx, [rip+checkArg]
    call .equal
    jne .usage
    mov dword ptr [rip+dry], 1
    jmp .dialogs

.arguments:
    sub eax, 5
    cmp eax, 1
    ja .usage
    mov rcx, [r12+8]
    lea rdx, [rip+runArg]
    call .equal
    jne .usage
    lea r15, [rip+bindings]
    xor ebx, ebx
.lookup:
    mov rcx, [r12+16]
    mov rdx, [r15]
    call .equal
    je .found
    add r15, RowSize
    inc ebx
    cmp ebx, 4
    jb .lookup
    jmp .usage
.found:
    mov rax, [r12+24]
    mov [rip+source], rax
    mov rax, [r12+32]
    cmp ebx, 1
    jne .single
    cmp dword ptr [rip+argc], 6
    jne .usage
    mov [rip+figure], rax
    mov rax, [r12+40]
    jmp .explicit
.single:
    cmp dword ptr [rip+argc], 5
    jne .usage
.explicit:
    mov [rip+target], rax
    jmp .dispatch

.gui:
    mov dword ptr [rip+interactive], 1
.dialogs:
    mov rcx, -4                    # per-monitor DPI awareness v2
    call SetProcessDpiAwarenessContext
    xor ecx, ecx
    mov edx, 6                     # apartment threaded, no legacy DDE
    call CoInitializeEx
    test eax, eax
    js .pickerError
    xor ebx, ebx
    cmp dword ptr [rip+dry], 0
    jne .select
    lea rcx, [rip+task]
    lea rdx, [rip+choice]
    xor r8d, r8d
    xor r9d, r9d
    call TaskDialogIndirect
    test eax, eax
    js .pickerFailed
    mov ebx, [rip+choice]
    cmp ebx, 2
    je .cancel
    sub ebx, 101
    cmp ebx, 3
    ja .pickerFailed
.select:
    mov eax, ebx
    imul eax, RowSize
    lea r15, [rip+bindings]
    add r15, rax
    mov r12, [r15+InSpec]
    lea r13, [rip+source]
    call .choose
    test eax, eax
    js .pickerFailed
    cmp ebx, 1
    jne .destination
    lea r12, [rip+ppmIn]
    lea r13, [rip+figure]
    call .choose
    test eax, eax
    js .pickerFailed
.destination:
    mov r12, [r15+OutSpec]
    lea r13, [rip+target]
    call .choose
    test eax, eax
    js .pickerFailed
    cmp dword ptr [rip+dry], 0
    je .finishDialogs
    inc ebx
    cmp ebx, 4
    jb .select
    call CoUninitialize
    xor ecx, ecx
    jmp .exit
.finishDialogs:
    call CoUninitialize
    jmp .dispatch
.pickerFailed:
    cmp eax, 0x800704c7            # HRESULT_FROM_WIN32(ERROR_CANCELLED)
    je .cancel
    call CoUninitialize
.pickerError:
    lea r8, [rip+dialogError]
    mov ebp, 3
    jmp .error
.cancel:
    call CoUninitialize
    mov ecx, 4
    jmp .exit

# R12 is a COMDLG_FILTERSPEC followed by a title, R13 points at the
# result pointer. IShellItem returns an allocated, untruncated path.
.macro invoke method
    mov rcx, [rip+picker]
    mov rax, [rcx]
    call [rax+8*\method]
    test eax, eax
    js .release
.endm
.choose:
    sub rsp, 40
    lea rcx, [rip+openClass]
    mov r14d, 0x02101848           # local file picker, no recent entry
    lea rax, [rip+target]
    cmp r13, rax
    jne .create
    lea rcx, [rip+saveClass]
    mov r14d, 0x0211084c           # strict type, no test file creation
.create:
    xor edx, edx
    mov r8d, 1
    lea r9, [rip+fileDialog]
    lea rax, [rip+picker]
    mov [rsp+32], rax
    call CoCreateInstance
    test eax, eax
    js .return
    mov edx, r14d
    invoke 9                       # SetOptions
    mov edx, 1
    mov r8, r12
    invoke 4                       # SetFileTypes
    mov rdx, [r12+8]
    add rdx, 4                     # skip "*."
    invoke 22                      # SetDefaultExtension
    mov rdx, [r12+Filter]
    invoke 17                      # SetTitle
    cmp dword ptr [rip+dry], 0
    jne .release
    xor edx, edx
    invoke 3                       # Show
    lea rdx, [rip+item]
    invoke 20                      # GetResult
    mov rcx, [rip+item]
    mov rax, [rcx]
    mov edx, 0x80058000            # SIGDN_FILESYSPATH
    mov r8, r13
    call [rax+40]                  # IShellItem::GetDisplayName
    mov r14d, eax
    mov rcx, [rip+item]
    mov rax, [rcx]
    call [rax+16]
    mov eax, r14d
.release:
    mov r14d, eax
    mov rcx, [rip+picker]
    mov rax, [rcx]
    call [rax+16]
    mov eax, r14d
.return:
    add rsp, 40
    ret

# Every successful selection and every --run invocation meets here.
# R15 identifies the fixed row. Resolve both siblings from the actual
# module location, independent of argv[0], PATH and the current directory.
.dispatch:
    xor ecx, ecx
    lea rdx, [rip+folder]
    mov r8d, MaxPath+1
    call GetModuleFileNameW
    test eax, eax
    jz .missing
    cmp eax, MaxPath
    ja .missing
    lea rdi, [rip+folder]
.findParent:
    test eax, eax
    jz .missing
    cmp word ptr [rdi+rax*2-2], 92
    je .parent
    dec eax
    jmp .findParent
.parent:
    mov word ptr [rdi+rax*2], 0
    lea rdi, [rip+runner]
    lea rdx, [rip+runnerName]
    call .sibling
    lea rdi, [rip+bundle]
    mov rdx, [r15+8]
    call .sibling
    lea rsi, [rip+runner]
    xor edx, edx
    call .checkPath
    jc .missing
    lea rsi, [rip+bundle]
    xor edx, edx
    call .checkPath
    jc .missing
    mov rsi, [rip+source]
    mov rdx, [r15+InSpec]
    call .checkPath
    jc .invalid
    cmp ebx, 1
    jne .save
    mov rsi, [rip+figure]
    lea rdx, [rip+ppmIn]
    call .checkPath
    jc .invalid
.save:
    mov rsi, [rip+target]
    mov rdx, [r15+OutSpec]
    call .checkPath
    jc .invalid

    # Five fully quoted arguments, each <=240 units with no embedded
    # quotes or trailing slash. At most 1215 UTF-16 units including NUL.
    lea rdi, [rip+command]
    lea rdx, [rip+paths]
    mov ecx, 5
.quote:
    mov rsi, [rdx]
    add rdx, 8
    mov ax, 34
    stosw
.arg:
    lodsw
    test ax, ax
    jz .endArg
    stosw
    jmp .arg
.endArg:
    mov ax, 34
    stosw
    mov ax, 32
    stosw
    dec ecx
    jnz .quote
    mov word ptr [rdi-2], 0
    jmp .launch

.equal:
    mov ax, [rcx]
    cmp ax, [rdx]
    jne .endEqual
    add rcx, 2
    add rdx, 2
    test ax, ax
    jnz .equal
.endEqual:
    ret
.sibling:
    # At most 240 directory units and 13 fixed filename units plus NUL.
    lea rsi, [rip+folder]
.copyFolder:
    lodsw
    test ax, ax
    jz .copyLeaf
    stosw
    jmp .copyFolder
.copyLeaf:
    mov ax, [rdx]
    add rdx, 2
    stosw
    test ax, ax
    jnz .copyLeaf
    ret

.include "cmd/press-panel-run.s"
