.intel_syntax noprefix
.section .train_code,"ax",@progbits

.equ RSG_DEALER_GROUP, 3
.equ RSG_DEALER_SUBTYPE, 1
.equ FUEL_TRAILER_KIND, 2
.equ RSG_PENDING_TRAILER, 0x82

.global rsg_paid_descriptor
rsg_paid_descriptor:
    cmp dl, RSG_DEALER_SUBTYPE
    je rsg_dealer_row_get
    lea rax, [rip + rsg_stock_fuel_row]
    ret

.global rsg_dealer_action_equal
rsg_dealer_action_equal:
    # The native switch shares this comparison for selecting and buying a row.
    cmp r8d, RSG_DEALER_GROUP
    je rsg_stock_action_compare_subtype
    test r8d, r8d
    je rsg_stock_action_compare_subtype
    jmp rsg_stock_action_compare_done

.global rsg_paid_key
rsg_paid_key:
    # The native key dispatch copied subtype from EDX into EAX above its jump table.
    cmp al, RSG_DEALER_SUBTYPE
    jne .Lstock_paid_key
    lea rax, [rip + .Lpurchase_key]
    mov edx, .Lpurchase_key_end - .Lpurchase_key
    ret
.Lstock_paid_key:
    lea rax, [rip + rsg_stock_fuel_key]
    mov edx, 12
    ret

.global rsg_purchase_preview
rsg_purchase_preview:
    # The dealer keeps this predicted ID pending until it sees that trailer.
    # Preview and delivery must use the same native formatter and fleet.
    cmp r8b, RSG_DEALER_GROUP
    jne .Lstock_preview
    cmp r9b, RSG_DEALER_SUBTYPE
    jne .Lstock_preview
    lea rax, [rdx + 0x29e8]
    lea r9, [rdx + 0x2878]
    mov rdx, rax
    mov r8d, RSG_PENDING_TRAILER
    jmp rsg_stock_id_generate
.Lstock_preview:
    sub rsp, 0x58
    cmp r8b, 4
    jmp rsg_stock_preview_continue

.global rsg_paid_queue
rsg_paid_queue:
    mov byte ptr [rdi + 0x11f0], cl
    cmp cl, FUEL_TRAILER_KIND
    jne .Lqueue_done
    cmp word ptr [rbp + 0x19d6], (RSG_DEALER_SUBTYPE << 8) | RSG_DEALER_GROUP
    jne .Lqueue_done
    # Carry the subtype in the request's typed enum byte across the app-sim copy.
    mov byte ptr [rdi + 0x11f0], RSG_PENDING_TRAILER
.Lqueue_done:
    jmp rsg_stock_queue_continue

.global rsg_delivery_kind
rsg_delivery_kind:
    movzx ebx, byte ptr [rax + 0x11f0]
    cmp bl, RSG_PENDING_TRAILER
    jne .Ldelivery_kind_done
    mov ebx, FUEL_TRAILER_KIND
.Ldelivery_kind_done:
    jmp rsg_stock_kind_continue

.global rsg_delivery_id_request
rsg_delivery_id_request:
    cmp r8b, FUEL_TRAILER_KIND
    jne .Ldelivery_call
    lea r10, [rbp - 0x40]
    cmp dword ptr [rbp + 0x3270], 2
    cmove r10, qword ptr [rbp + 0x3278]
    cmp byte ptr [r10 + 0x11f0], RSG_PENDING_TRAILER
    jne .Ldelivery_call
    # Pass the extended type only to the native ID formatter. The live trailer type stays 2.
    mov r8d, RSG_PENDING_TRAILER
.Ldelivery_call:
    call rsg_stock_id_generate
    jmp rsg_delivery_id_continue

.global rsg_id_reserved_trailers
rsg_id_reserved_trailers:
    cmp r8b, RSG_PENDING_TRAILER
    je .Lreserved_custom
    movzx eax, r8b
    shl eax, 3
    lea rcx, [rip + rsg_stock_id_names]
    mov rcx, qword ptr [rax + rcx]
    mov qword ptr [rsp + 0xa8], rcx
    lea rcx, [rip + rsg_stock_id_lengths]
    mov rax, qword ptr [rax + rcx]
    jmp rsg_id_reserved_continue
.Lreserved_custom:
    lea rcx, [rip + .Lid_stem]
    mov qword ptr [rsp + 0xa8], rcx
    mov eax, .Lid_stem_end - .Lid_stem
    jmp rsg_id_reserved_continue

.global rsg_id_unreserved_trailers
rsg_id_unreserved_trailers:
    cmp r8b, RSG_PENDING_TRAILER
    je .Lunreserved_custom
    movzx eax, r8b
    shl eax, 3
    lea rcx, [rip + rsg_stock_id_names]
    jmp rsg_id_unreserved_continue
.Lunreserved_custom:
    lea rsi, [rip + .Lid_stem]
    test rbx, rbx
    je .Lunreserved_empty
    mov r14d, .Lid_stem_end - .Lid_stem
    jmp rsg_id_active_continue
.Lunreserved_empty:
    mov r15d, .Lid_stem_end - .Lid_stem
    jmp rsg_id_empty_continue

.global rsg_id_format_reserved
rsg_id_format_reserved:
    lea r10, [rip + .Lid_stem]
    lea rdx, [rip + rsg_stock_id_format]
    lea r11, [rip + .Lcustom_id_format]
    cmp qword ptr [rsp + 0xa8], r10
    cmove rdx, r11
    jmp rsg_id_format_reserved_continue

.global rsg_id_format_active
rsg_id_format_active:
    lea r10, [rip + .Lid_stem]
    lea rdx, [rip + rsg_stock_id_format]
    lea r11, [rip + .Lcustom_id_format]
    cmp rsi, r10
    cmove rdx, r11
    jmp rsg_id_format_active_continue

.global rsg_id_format_empty
rsg_id_format_empty:
    lea r10, [rip + .Lid_stem]
    lea rdi, [rip + rsg_stock_id_format]
    lea r11, [rip + .Lcustom_id_format]
    cmp rsi, r10
    cmove rdi, r11
    jmp rsg_id_format_empty_continue

.section .rodata
.Lpurchase_key:
    .ascii "ready-set-gas-semi"
.Lpurchase_key_end:
.Lid_stem:
    .ascii "ready-set-gas"
.Lid_stem_end:
.Lcustom_id_format:
    # The native UTF-8 format encoding for two default arguments and a '-' literal.
    .byte 0xc0, 1, 0x2d, 0xc0, 0

.section .note.GNU-stack,"",@progbits
