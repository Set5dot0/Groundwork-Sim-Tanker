.intel_syntax noprefix
.section .text,"ax",@progbits
.global rsg_fuel_collision

# Three native pushes have already executed, so RSP is aligned to 16.
# Leave the original prologue available to other trailer mods.
rsg_fuel_collision:
    sub rsp, 48
    mov [rsp + 32], rcx
    mov [rsp + 40], rdx
    mov rcx, rdx
    call rsg_is_custom_tanker
    mov rcx, [rsp + 32]
    mov rdx, [rsp + 40]
    add rsp, 48
    test eax, eax
    jnz .Lcustom
    push r13
    push r12
    push rsi
    jmp rsg_fuel_collision_resume
.Lcustom:
    pop r14
    pop r15
    pop rbp
    jmp rsg_tanker_collision_parts
.section .note.GNU-stack,"",@progbits
