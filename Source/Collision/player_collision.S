.intel_syntax noprefix
.section .text,"ax",@progbits
.global trailer_player_collision_entry

# The player update saves its pre-movement X/Z and feet height in the
# parent frame. Forward this position with the original native arguments.
trailer_player_collision_entry:
    sub rsp, 0x58
    mov eax, [rsp + 0x80]
    mov [rsp + 0x20], eax
    mov eax, [rsp + 0x88]
    mov [rsp + 0x28], eax
    mov eax, [rsp + 0x90]
    mov [rsp + 0x30], eax
    mov eax, [rbp + 0x938]
    mov [rsp + 0x40], eax
    mov eax, [rbp + 0x9a0]
    mov [rsp + 0x44], eax
    mov eax, [rbp + 0x93c]
    mov [rsp + 0x48], eax
    lea rax, [rsp + 0x40]
    mov [rsp + 0x38], rax
    call trailer_player_collision
    add rsp, 0x58
    ret

.section .note.GNU-stack,"",@progbits
