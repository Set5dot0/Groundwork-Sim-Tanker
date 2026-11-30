.intel_syntax noprefix
.text

# Enter the native vehicle-control gate immediately before trailer ownership
# is checked. The fixture stops the code before terrain processing.
.global native_hitch_drive_gate
.type native_hitch_drive_gate, @function
native_hitch_drive_gate:
    push rbp
    push rbx
    push r12
    sub rsp, 0x1c0
    mov rbp, rsp
    mov QWORD PTR [rbp+0x1a0], 1
    mov QWORD PTR [rbp+0x58], rdx
    movzx r8d, BYTE PTR [rsi+0x230]
    call rdi
    add rsp, 0x1c0
    pop r12
    pop rbx
    pop rbp
    ret
.size native_hitch_drive_gate, . - native_hitch_drive_gate

.section .note.GNU-stack,"",@progbits
