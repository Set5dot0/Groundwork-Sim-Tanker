.intel_syntax noprefix
.section .text,"ax",@progbits
.global rsg_pump_quote_tolerance

# EBX holds the native trailer type. Type 2 takes the pump all the way to
# exactly full. Other trailers keep the original stop tolerance.
rsg_pump_quote_tolerance:
    cmp ebx, 2
    je .Lfuel_trailer
    movss xmm0, dword ptr [rip + rsg_stock_quote_tolerance]
    jmp rsg_quote_continue
.Lfuel_trailer:
    xorps xmm0, xmm0
    jmp rsg_quote_continue

.section .note.GNU-stack,"",@progbits
