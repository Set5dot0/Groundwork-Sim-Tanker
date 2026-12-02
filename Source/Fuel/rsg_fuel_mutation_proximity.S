.intel_syntax noprefix
.section .train_code,"ax",@progbits
.hidden rsg_machine_fuel_allowed, rsg_trailer_fuel_allowed

# The dispatcher has already resolved and validated both entity indices.
# Preserve its live fuel amount and branch flags around the proximity query.
.macro save_dispatch_state
    pushfq
    push rax
    push rcx
    push rdx
    push r8
    push r9
    push r10
    push r11
    sub rsp, 0x80
    movdqu [rsp + 0x20], xmm0
    movdqu [rsp + 0x30], xmm1
    movdqu [rsp + 0x40], xmm2
    movdqu [rsp + 0x50], xmm3
    movdqu [rsp + 0x60], xmm4
    movdqu [rsp + 0x70], xmm5
.endm

.macro restore_dispatch_or_skip rejection
    test eax, eax
    movdqu xmm0, [rsp + 0x20]
    movdqu xmm1, [rsp + 0x30]
    movdqu xmm2, [rsp + 0x40]
    movdqu xmm3, [rsp + 0x50]
    movdqu xmm4, [rsp + 0x60]
    movdqu xmm5, [rsp + 0x70]
    lea rsp, [rsp + 0x80]
    pop r11
    pop r10
    pop r9
    pop r8
    pop rdx
    pop rcx
    pop rax
    jnz .Lallowed\@
    popfq
    jmp \rejection
.Lallowed\@:
    popfq
.endm

.global rsg_guard_machine_transfer
rsg_guard_machine_transfer:
    save_dispatch_state
    mov rdx, rcx
    mov rcx, rax
    mov r8, r15
    call rsg_machine_fuel_allowed
    restore_dispatch_or_skip rsg_fuel_dispatch_skip
    movzx edx, byte ptr [rcx + 0x616]
    jmp rsg_machine_transfer_resume

.global rsg_guard_trailer_transfer
rsg_guard_trailer_transfer:
    save_dispatch_state
    mov rdx, rsi
    mov rcx, rax
    mov r8, r15
    call rsg_trailer_fuel_allowed
    restore_dispatch_or_skip rsg_fuel_dispatch_skip
    movss xmm3, dword ptr [rax + 0x21c]
    jmp rsg_trailer_transfer_resume

.section .note.GNU-stack,"",@progbits
