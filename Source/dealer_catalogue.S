.intel_syntax noprefix
.section .text,"ax",@progbits
.global rsg_insert_tanker_catalogue, rsg_catalogue_search_title, rsg_catalogue_card_title

# RSI is the sorted list length, RDI the pointer array, and RBP the
# native dealer frame. The machine list has spare native capacity.
rsg_insert_tanker_catalogue:
    pushfq
    push rcx
    push rdx
    push r8
    push r9
    push r10
    push r11
    sub rsp, 136
    movdqu [rsp + 32], xmm0
    movdqu [rsp + 48], xmm1
    movdqu [rsp + 64], xmm2
    movdqu [rsp + 80], xmm3
    movdqu [rsp + 96], xmm4
    movdqu [rsp + 112], xmm5
    mov rcx, rdi
    mov rdx, rsi
    mov r8, [rbp + 0x3c0]
    lea r9, [rip + rsg_stock_dealer_fuel_row]
    call rsg_insert_dealer_row
    mov rsi, rax
    movdqu xmm0, [rsp + 32]
    movdqu xmm1, [rsp + 48]
    movdqu xmm2, [rsp + 64]
    movdqu xmm3, [rsp + 80]
    movdqu xmm4, [rsp + 96]
    movdqu xmm5, [rsp + 112]
    add rsp, 136
    pop r11
    pop r10
    pop r9
    pop r8
    pop rdx
    pop rcx
    popfq
    lea rax, [rdi + rsi * 8]
    mov rbx, rdi
    jmp rsg_catalogue_draw_continue

# These branches already mean group 3. The subtype survives in BL in
# search/debug and ECX in card drawing. Subtype 0 keeps the stock name.
rsg_catalogue_search_title:
    pushfq
    cmp bl, 1
    jne .Lsearch_stock
    mov edx, 18
    lea rax, [rip + rsg_dealer_title]
    popfq
    jmp rsg_catalogue_search_continue
.Lsearch_stock:
    mov edx, 12
    lea rax, [rip + rsg_stock_catalogue_fuel_title]
    popfq
    jmp rsg_catalogue_search_continue

rsg_catalogue_card_title:
    pushfq
    cmp ecx, 1
    jne .Lcard_stock
    mov esi, 18
    lea rdi, [rip + rsg_dealer_title]
    popfq
    jmp rsg_catalogue_card_continue
.Lcard_stock:
    mov esi, 12
    lea rdi, [rip + rsg_stock_catalogue_fuel_title]
    popfq
    jmp rsg_catalogue_card_continue

# Both native dealer detail branches have already selected the fuel-trailer
# group.  Its subtype is still in AL when the renderer prepares the title.
.macro RSG_DETAIL_TITLE entry, continuation
.global \entry
\entry:
    pushfq
    cmp al, 1
    jne .Ldetail_stock_\@
    mov r9d, 18
    lea r8, [rip + rsg_dealer_title]
    jmp .Ldetail_done_\@
.Ldetail_stock_\@:
    mov r9d, 12
    lea r8, [rip + rsg_stock_catalogue_fuel_title]
.Ldetail_done_\@:
    popfq
    jmp \continuation
.endm

RSG_DETAIL_TITLE rsg_catalogue_detail_header, rsg_catalogue_detail_header_continue
RSG_DETAIL_TITLE rsg_catalogue_detail_label, rsg_catalogue_detail_label_continue

.section .note.GNU-stack,"",@progbits
