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
# Both replacements retain the original CALL return address, including on
# the stock path where another trailer mod can recognize these walk sites.
.global rsg_tanker_walk_surface
rsg_tanker_walk_surface:
    sub rsp, 56
    mov [rsp + 32], rcx
    movss [rsp + 40], xmm1
    movss [rsp + 44], xmm2
    call rsg_is_custom_tanker
    mov rcx, [rsp + 32]
    movss xmm1, [rsp + 40]
    movss xmm2, [rsp + 44]
    test eax, eax
    jz .Lstock_surface
    mov rax, [rbp + 0xa00]
    movss xmm3, [rax + 0xff4]
    call rsg_tanker_find_surface
    add rsp, 56
    mov rdx, rax
    shr rdx, 32
    movd xmm0, edx
    ret
.Lstock_surface:
    add rsp, 56
    jmp rsg_native_trailer_surface

.section .note.GNU-stack,"",@progbits
