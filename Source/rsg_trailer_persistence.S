.intel_syntax noprefix
.section .train_code,"ax",@progbits

# The native save merge restores unmatched trailer records for the runtime-
# namespace. A purchased Ready-Set-Gas trailer uses ready-set-gas-<ordinal>.
# Let only that native fuel kind and identity through the same merge path.
.global rsg_restore_saved_trailer_identity
rsg_restore_saved_trailer_identity:
    cmp qword ptr [r14], rax
    je rsg_restore_saved_trailer_accept

    pushfq
    cmp byte ptr [rbx + 0x230], 2
    jne .Lreject
    cmp r15, 15
    jb .Lreject
    cmp r15, 34
    ja .Lreject
    cmp r15, qword ptr [rbx + 0x40]
    ja .Lreject
    push rax
    push rcx
    movabs rax, 0x65732d7964616572
    cmp qword ptr [r14], rax
    jne .Lreject_registers
    cmp dword ptr [r14 + 8], 0x61672d74
    jne .Lreject_registers
    cmp word ptr [r14 + 12], 0x2d73
    jne .Lreject_registers
    mov ecx, 14
.Lcheck_digit:
    movzx eax, byte ptr [r14 + rcx]
    sub eax, '0'
    cmp eax, 9
    ja .Lreject_registers
    inc ecx
    cmp rcx, r15
    jb .Lcheck_digit
    pop rcx
    pop rax
    popfq
    jmp rsg_restore_saved_trailer_accept

.Lreject_registers:
    pop rcx
    pop rax
.Lreject:
    popfq
    jmp rsg_restore_saved_trailer_skip

.section .note.GNU-stack,"",@progbits
