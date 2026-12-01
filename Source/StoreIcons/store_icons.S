.intel_syntax noprefix
.section .train_code,"ax",@progbits
.global store_icons_preload_hook, store_icons_draw_hook
.hidden store_icons_preload, store_icons_clone

.macro SAVE_VOLATILE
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

.macro RESTORE_VOLATILE
    movdqu xmm0, [rsp + 0x20]
    movdqu xmm1, [rsp + 0x30]
    movdqu xmm2, [rsp + 0x40]
    movdqu xmm3, [rsp + 0x50]
    movdqu xmm4, [rsp + 0x60]
    movdqu xmm5, [rsp + 0x70]
    add rsp, 0x80
    pop r11
    pop r10
    pop r9
    pop r8
    pop rdx
    pop rcx
    pop rax
.endm

# Capture the dealer's AssetServer before the native store mode and image filters.
store_icons_preload_hook:
    mov [rbp + 0xa8], rax
    pushfq
    test rax, rax
    je .Lpreload_done
    SAVE_VOLATILE
    mov rcx, rax
    call store_icons_preload
    RESTORE_VOLATILE
.Lpreload_done:
    popfq
    jmp store_icons_preload_continue

# Preserve the complete product identity for the existing button handlers.
store_icons_draw_hook:
    movzx edi, byte ptr [r12 + 0x34]
    movzx ebx, byte ptr [r12 + 0x35]
    pushfq
    cmp bx, 0x81
    je .Lpick_card
    cmp bx, 1
    je .Lpick_card
    cmp bx, 2
    je .Lpick_card
    cmp bx, 3
    jne .Ldraw_stock
.Lpick_card:
    SAVE_VOLATILE
    movzx edx, word ptr [r12 + 0x34]
    lea rcx, [rbp + 0x6a0]
    call store_icons_clone
    mov [rsp + 0xb0], rax
    RESTORE_VOLATILE
    test eax, eax
    jz .Ldraw_stock
    popfq
    # The same strong handle fields the vanilla renderer passes at 0x144c16dd8.
    xor ecx, ecx
    mov rax, [rbp + 0x6a8]
    xor edx, edx
    jmp store_icons_draw_apply
.Ldraw_stock:
    popfq
    jmp store_icons_draw_continue

.section .note.GNU-stack,"",@progbits
