.intel_syntax noprefix
.text

# These local adapters call specific native arithmetic slices in an anonymous
# image. The C harness provides RET stops before full-game state is accessed.
.global native_paid_fill
.type native_paid_fill, @function
native_paid_fill:
    movaps xmm1, xmm0
    jmp rdi
.size native_paid_fill, . - native_paid_fill

.global native_transfer
.type native_transfer, @function
native_transfer:
    push r14
    sub rsp, 32
    mov rax, rdx
    movss xmm3, DWORD PTR [rax+0x21c]
    movaps xmm1, xmm0
    xorps xmm4, xmm4
    call rdi
    add rsp, 32
    pop r14
    ret
.size native_transfer, . - native_transfer

.global native_machine_transfer
.type native_machine_transfer, @function
native_machine_transfer:
    mov rax, rdx
    mov rcx, rsi
    movaps xmm1, xmm0
    jmp rdi
.size native_machine_transfer, . - native_machine_transfer

.global native_save_clamp
.type native_save_clamp, @function
native_save_clamp:
    push r13
    mov r13, rsi
    movdqa xmm8, XMMWORD PTR [rdx]
    movdqa xmm9, XMMWORD PTR [rcx]
    call rdi
    pop r13
    ret
.size native_save_clamp, . - native_save_clamp

.global native_hud_fraction
.type native_hud_fraction, @function
native_hud_fraction:
    mov rcx, rsi
    jmp rdi
.size native_hud_fraction, . - native_hud_fraction

.section .note.GNU-stack,"",@progbits
