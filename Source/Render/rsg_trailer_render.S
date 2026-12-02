.intel_syntax noprefix
.section .text,"ax",@progbits
.set .Ltagged_presentation, 0x54475352

# The world keeps its stock trailer discriminants. Only the private renderer
# argument uses bit 8 to carry the persistent instance identity to entity creation.
.macro load_trailer_render_kind symbol, record, output, tag, continuation
.global \symbol
\symbol:
    movzx \output, BYTE PTR [\record + 0x230]
    pushfq
    cmp \output, 2
    jne .Lexit\@
    push r10
    push r11
    mov r11, QWORD PTR [\record + 0x50]
    cmp r11, 14
    jbe .Lrestore\@
    cmp r11, QWORD PTR [\record + 0x40]
    ja .Lrestore\@
    mov r10, QWORD PTR [\record + 0x48]
    test r10, r10
    je .Lrestore\@
    movabs r11, 0x65732d7964616572
    cmp QWORD PTR [r10], r11
    jne .Lrestore\@
    cmp DWORD PTR [r10 + 8], 0x61672d74
    jne .Lrestore\@
    cmp WORD PTR [r10 + 12], 0x2d73
    jne .Lrestore\@
    mov \output, \tag
.Lrestore\@:
    pop r11
    pop r10
.Lexit\@:
    popfq
    jmp \continuation
.endm

load_trailer_render_kind rsg_render_new_kind, rsi, r9d, 0x102, rsg_render_new_kind_continue
load_trailer_render_kind rsg_render_saved_kind, rdi, r9d, 0x102, rsg_render_saved_kind_continue
# The larger model uses the platform trailer's six-wheel animation rig.
load_trailer_render_kind rsg_render_wheel_kind, rsi, eax, 1, rsg_render_wheel_kind_continue

.global rsg_render_remember_tag
rsg_render_remember_tag:
    mov BYTE PTR [rbp + 0x16d], r9b
    # +0x16c is unused in the entity creation frame. The native unwind flags
    # live in the two bytes after the native kind and must retain their values.
    push rax
    mov ax, r9w
    mov BYTE PTR [rbp + 0x16c], ah
    pop rax
    jmp rsg_render_remember_tag_continue

.global rsg_render_model_path
rsg_render_model_path:
    pushfq
    cmp BYTE PTR [rbp + 0x16c], 1
    jne .Lstock_path
    lea rax, [rip + rsg_stock_trailer_model_path_table]
    lea r8, [rip + .Lmodel_path]
    mov r9d, .Lmodel_path_end - .Lmodel_path
    popfq
    jmp rsg_render_model_path_continue
.Lstock_path:
    lea rax, [rip + rsg_stock_trailer_model_length_table]
    popfq
    jmp rsg_render_stock_path_continue

.macro choose_trailer_name symbol, custom_continue, stock_continue
.global \symbol
\symbol:
    pushfq
    cmp BYTE PTR [rbp + 0x16c], 1
    jne .Lstock_name\@
    lea rax, [rip + .Lmodel_name]
    mov ecx, .Lmodel_name_end - .Lmodel_name
    popfq
    jmp \custom_continue
.Lstock_name\@:
    lea rax, [rip + rsg_stock_trailer_name_table]
    popfq
    jmp \stock_continue
.endm

choose_trailer_name rsg_render_body_name, rsg_render_body_name_continue, rsg_render_stock_body_name_continue
choose_trailer_name rsg_render_model_name, rsg_render_model_name_continue, rsg_render_stock_model_name_continue

.global rsg_render_model_scale
rsg_render_model_scale:
    pushfq
    cmp BYTE PTR [rbp + 0x16c], 1
    jne .Lstock_scale
    movss xmm0, DWORD PTR [rax]
    popfq
    jmp rsg_render_model_scale_continue
.Lstock_scale:
    movss xmm0, DWORD PTR [rax + r13 * 4]
    popfq
    jmp rsg_render_model_scale_continue

# Trailer presentation carries a 24-byte payload with the native kind at
# +0x10. The 0x90-byte component copy carries the extra marker in its padding.
.global rsg_render_light_presentation
rsg_render_light_presentation:
    mov BYTE PTR [rbp + 0xe0], bl
    pushfq
    cmp BYTE PTR [rbp + 0x16c], 1
    jne .Lstock_light_presentation
    mov DWORD PTR [rbp + 0xe4], .Ltagged_presentation
    popfq
    jmp rsg_render_light_presentation_continue
.Lstock_light_presentation:
    mov DWORD PTR [rbp + 0xe4], 0
    popfq
    jmp rsg_render_light_presentation_continue

.macro check_light_presentation component, stock
    cmp BYTE PTR [\component + 0x10], 2
    jne \stock
    cmp DWORD PTR [\component + 0x14], .Ltagged_presentation
    jne \stock
.endm

.global rsg_render_light_update_key
rsg_render_light_update_key:
    pushfq
    check_light_presentation rdx, .Lstock_light_update_key
    mov r12d, .Lmodel_path_end - .Lmodel_basename
    lea rax, [rip + .Lmodel_basename]
    lea rcx, [rip + rsg_stock_trailer_lamp_key_table]
    popfq
    jmp rsg_render_light_update_key_continue
.Lstock_light_update_key:
    lea rcx, [rip + rsg_stock_trailer_lamp_key_lengths]
    popfq
    jmp rsg_render_stock_light_update_key_continue

.global rsg_render_light_create_key
rsg_render_light_create_key:
    pushfq
    mov rdx, QWORD PTR [rbp + 0xf8]
    check_light_presentation rdx, .Lstock_light_create_key
    mov r14d, .Lmodel_path_end - .Lmodel_basename
    lea rsi, [rip + .Lmodel_basename]
    lea rdx, [rip + rsg_stock_trailer_lamp_key_table]
    popfq
    jmp rsg_render_light_create_key_continue
.Lstock_light_create_key:
    lea rdx, [rip + rsg_stock_trailer_lamp_key_lengths]
    popfq
    jmp rsg_render_stock_light_create_key_continue

.global rsg_render_light_name_key
rsg_render_light_name_key:
    pushfq
    push rdx
    mov rdx, QWORD PTR [rbp + 0xf8]
    check_light_presentation rdx, .Lstock_light_name_key
    lea rcx, [rip + .Lmodel_basename]
    mov eax, .Lmodel_path_end - .Lmodel_basename
    pop rdx
    lea rdx, [rip + rsg_stock_trailer_lamp_key_lengths]
    popfq
    jmp rsg_render_light_name_key_continue
.Lstock_light_name_key:
    pop rdx
    lea rcx, [rip + rsg_stock_trailer_lamp_key_table]
    popfq
    jmp rsg_render_stock_light_name_key_continue

.global rsg_render_light_scale
rsg_render_light_scale:
    pushfq
    check_light_presentation r8, .Lstock_light_scale
    movss xmm1, DWORD PTR [rcx]
    popfq
    jmp rsg_render_light_scale_continue
.Lstock_light_scale:
    movss xmm1, DWORD PTR [rcx + rax * 4]
    popfq
    jmp rsg_render_light_scale_continue

# The game uses TailBrake for its red rear lamps. On the tanker center
# markers, discard the brake contribution before the stock running-light
# switch applies the rear running intensity.
.global rsg_render_center_marker_intensity
rsg_render_center_marker_intensity:
    dec sil
    movaps xmm0, xmm6
    cmp DWORD PTR [r12 + 0x10], 0x3f851eb8 # 1.04 m above the wheel plane
    jne .Lcenter_marker_done
    cmp DWORD PTR [r12 + 0x14], 0xc107c6a8 # -8.486 m at the rear lens face
    jne .Lcenter_marker_done
    push r11
    mov r11, QWORD PTR [rbp + 0x2c8]
    check_light_presentation r11, .Lcenter_marker_restore
    xorps xmm1, xmm1
.Lcenter_marker_restore:
    pop r11
.Lcenter_marker_done:
    jmp rsg_render_center_marker_intensity_continue

# Build an expanded copy of the game's lamp map once. The original contents
# and all seven existing keys are retained, with this trailer as an eighth key.
.global rsg_render_lamp_map
rsg_render_lamp_map:
    pushfq
    cmp BYTE PTR [rip + .Llamp_map_ready], 1
    je .Luse_lamp_map
    lock bts DWORD PTR [rip + .Llamp_map_lock], 0
    jc .Lawait_lamp_map
    push rcx
    push rdi
    push rsi
    cld
    lea rdi, [rip + .Llamp_map]
    lea rsi, [rip + rsg_stock_trailer_lamp_map]
    mov ecx, OFFSET FLAT:.Llamp_stock_length
    rep movsb
    lea rsi, [rip + .Lcustom_lamps]
    mov ecx, .Lcustom_lamps_end - .Lcustom_lamps
    rep movsb
    mov BYTE PTR [rip + .Llamp_map_ready], 1
    pop rsi
    pop rdi
    pop rcx
    jmp .Luse_lamp_map
.Lawait_lamp_map:
    pause
    cmp BYTE PTR [rip + .Llamp_map_ready], 1
    jne .Lawait_lamp_map
.Luse_lamp_map:
    lea rax, [rip + .Llamp_map]
    mov QWORD PTR [rbp + 0x18], rax
    mov QWORD PTR [rbp + 0x20], OFFSET FLAT:.Llamp_map_length
    mov QWORD PTR [rbp + 0x30], 0
    mov QWORD PTR [rbp + 0x38], rax
    mov QWORD PTR [rbp + 0x40], OFFSET FLAT:.Llamp_map_length
    popfq
    jmp rsg_render_lamp_map_continue

.section .rodata,"a",@progbits
.Lmodel_path:
    .ascii "models/"
.Lmodel_basename:
    .ascii "ready-set-gas-semi.glb"
.Lmodel_path_end:
.Lmodel_name:
    .ascii "Ready-Set-Gas Semi"
.Lmodel_name_end:
.Lcustom_lamps:
    .ascii ",\n"
    .ascii "  \"ready-set-gas-semi.glb\": [\n"
    .ascii "    {\"kind\":\"TailBrake\",\"position\":[-1.13,1.156,-8.529],\"yaw_degrees\":180,\"mount\":\"Body\",\"size\":[0.164,0.084],\"surface\":\"Fuel_Trailer_Body_lambert1\"},\n"
    .ascii "    {\"kind\":\"FrontMarker\",\"position\":[-0.88,1.55,5.039],\"yaw_degrees\":0,\"mount\":\"Body\",\"size\":[0.096,0.064],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[-1.262,1.57,-7.618],\"yaw_degrees\":-90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[-1.262,1.57,-4.6099],\"yaw_degrees\":-90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[-1.262,1.57,0.5665],\"yaw_degrees\":-90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[-1.262,1.57,3.89],\"yaw_degrees\":-90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[-1.262,1.57,4.64],\"yaw_degrees\":-90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"TailBrake\",\"position\":[1.13,1.156,-8.529],\"yaw_degrees\":180,\"mount\":\"Body\",\"size\":[0.164,0.084],\"surface\":\"Fuel_Trailer_Body_lambert1\"},\n"
    .ascii "    {\"kind\":\"FrontMarker\",\"position\":[0.88,1.55,5.039],\"yaw_degrees\":0,\"mount\":\"Body\",\"size\":[0.096,0.064],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[1.262,1.57,-7.618],\"yaw_degrees\":90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[1.262,1.57,-4.6099],\"yaw_degrees\":90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[1.262,1.57,0.5665],\"yaw_degrees\":90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[1.262,1.57,3.89],\"yaw_degrees\":90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"SideMarker\",\"position\":[1.262,1.57,4.64],\"yaw_degrees\":90,\"mount\":\"Body\",\"size\":[0.107,0.06],\"surface\":\"Fuel_Trailer_Body_lambert2\"},\n"
    .ascii "    {\"kind\":\"TailBrake\",\"position\":[-0.14,1.04,-8.486],\"yaw_degrees\":180,\"mount\":\"Body\",\"size\":[0.071,0.039]},\n"
    .ascii "    {\"kind\":\"TailBrake\",\"position\":[0.0,1.04,-8.486],\"yaw_degrees\":180,\"mount\":\"Body\",\"size\":[0.071,0.039]},\n"
    .ascii "    {\"kind\":\"TailBrake\",\"position\":[0.14,1.04,-8.486],\"yaw_degrees\":180,\"mount\":\"Body\",\"size\":[0.071,0.039]}\n"
    .ascii "  ]\n"
    .ascii "}\n"
.Lcustom_lamps_end:

.set .Llamp_stock_length, 0x280a
.set .Llamp_map_length, .Llamp_stock_length + .Lcustom_lamps_end - .Lcustom_lamps

.section .data,"aw",@progbits
.p2align 2
.Llamp_map_lock:
    .long 0
.Llamp_map_ready:
    .byte 0
.Llamp_map:
    .zero .Llamp_map_length

.section .note.GNU-stack,"",@progbits
