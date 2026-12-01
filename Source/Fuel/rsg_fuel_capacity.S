.intel_syntax noprefix
.section .rodata,"a",@progbits
.p2align 2
rsg_semi_capacity_litres:
    .float 25000.0

.section .text,"ax",@progbits

# Mirror trailer_identity.c. The Rust String uses cap, ptr, len at +0x40.
# Read the identity only when the native object is a fuel trailer and the
# prefix plus at least one identity byte fits inside the owned string.
.macro check_semi base, displacement, stock
    cmp BYTE PTR [\base + (\displacement) + 0x230], 2
    jne \stock
    mov r11, QWORD PTR [\base + (\displacement) + 0x50]
    cmp r11, 14
    jbe \stock
    cmp r11, QWORD PTR [\base + (\displacement) + 0x40]
    ja \stock
    mov r10, QWORD PTR [\base + (\displacement) + 0x48]
    test r10, r10
    je \stock
    movabs r11, 0x65732d7964616572
    cmp QWORD PTR [r10], r11
    jne \stock
    cmp DWORD PTR [r10 + 8], 0x61672d74
    jne \stock
    cmp WORD PTR [r10 + 12], 0x2d73
    jne \stock
.endm

.macro save_scratch
    pushfq
    push r10
    push r11
.endm

.macro resume continuation
    pop r11
    pop r10
    popfq
    jmp \continuation
.endm

# These site-specific wrappers replace exactly one native capacity load.
.macro guarded_capacity symbol, record, displacement, output, continuation
.global \symbol
\symbol:
    save_scratch
    check_semi \record, \displacement, .Lstock\@
    movss \output, DWORD PTR [rip + rsg_semi_capacity_litres]
    resume \continuation
.Lstock\@:
    movss \output, DWORD PTR [rip + rsg_stock_fuel_capacity]
    resume \continuation
.endm

guarded_capacity rsg_hud_capacity, rcx, 0, xmm0, rsg_hud_capacity_continue
guarded_capacity rsg_transfer_receiver_capacity, rsi, 0, xmm2, rsg_transfer_receiver_continue
guarded_capacity rsg_paid_fill_capacity, rsi, 0, xmm0, rsg_paid_fill_continue
guarded_capacity rsg_sim_fill_fraction_capacity, rsi, -0x21c, xmm0, rsg_sim_fill_fraction_continue
guarded_capacity rsg_sim_trailer_fraction_capacity, rsi, 0, xmm0, rsg_sim_trailer_fraction_continue

.global rsg_paid_quote_capacity
rsg_paid_quote_capacity:
    save_scratch
    check_semi rax+rcx, 0, .Lstock_quote
    movss xmm6, DWORD PTR [rip + rsg_semi_capacity_litres]
    resume rsg_paid_quote_capacity_continue
.Lstock_quote:
    movss xmm6, DWORD PTR [rdx + rbx * 4]
    resume rsg_paid_quote_capacity_continue

.global rsg_paid_quote_tolerance
rsg_paid_quote_tolerance:
    save_scratch
    check_semi rax+rcx, 0, .Lstock_quote_tolerance
    xorps xmm0, xmm0
    resume rsg_paid_quote_tolerance_continue
.Lstock_quote_tolerance:
    movss xmm0, DWORD PTR [rip + rsg_stock_quote_tolerance]
    resume rsg_paid_quote_tolerance_continue

# Native incoming ZF is the result of comparing the trailer type to 2.
# Generators use the second capacity register exactly as in stock.
.macro pump_search symbol, record, displacement, output, continuation
.global \symbol
\symbol:
    jnz .Lgenerator\@
    save_scratch
    check_semi \record, \displacement, .Lstock_fuel\@
    movss \output, DWORD PTR [rip + rsg_semi_capacity_litres]
    resume \continuation
.Lstock_fuel\@:
    movaps \output, xmm11
    resume \continuation
.Lgenerator\@:
    movaps \output, xmm12
    jmp \continuation
.endm

pump_search rsg_pump_first_candidate_capacity, rbp, 0, xmm1, rsg_pump_first_candidate_continue
pump_search rsg_pump_next_candidate_capacity, rbx, -0x230, xmm2, rsg_pump_next_candidate_continue

.global rsg_restore_fuel_capacity
rsg_restore_fuel_capacity:
    save_scratch
    check_semi r13, 0, .Lstock_restore
    movss xmm1, DWORD PTR [rip + rsg_semi_capacity_litres]
    resume rsg_restore_fuel_capacity_continue
.Lstock_restore:
    movss xmm1, DWORD PTR [rcx + rax * 4]
    resume rsg_restore_fuel_capacity_continue

.section .note.GNU-stack,"",@progbits
