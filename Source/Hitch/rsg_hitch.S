.intel_syntax noprefix
.text

# The persisted kind remains FuelTrailer (2). These checks use the same
# String length, capacity and literal prefix contract as trailer_identity.c.
.macro tagged record, stock
    pushfq
    cmp byte ptr [\record+0x230], 2
    jne .Luntagged_kind\@
    push r10
    push r11
    mov r10, [\record+0x50]
    cmp r10, 14
    jbe .Luntagged\@
    cmp r10, [\record+0x40]
    ja .Luntagged\@
    mov r11, [\record+0x48]
    test r11, r11
    jz .Luntagged\@
    cmp dword ptr [r11], 0x64616572    # read
    jne .Luntagged\@
    cmp dword ptr [r11+4], 0x65732d79  # y-se
    jne .Luntagged\@
    cmp dword ptr [r11+8], 0x61672d74  # t-ga
    jne .Luntagged\@
    cmp word ptr [r11+12], 0x2d73      # s-
    jne .Luntagged\@
    pop r11
    pop r10
    popfq
    jmp .Ldone\@
.Luntagged\@:
    pop r11
    pop r10
.Luntagged_kind\@:
    popfq
    jmp \stock
.Ldone\@:
.endm

.macro branch name, record, compare:req, original_above:req, normal:req, stock_above:req, custom:req
    .global \name
\name:
    \compare
    \original_above .Labove\@
    jmp \normal
.Labove\@:
    tagged \record, .Lstock\@
    jmp \custom
.Lstock\@:
    jmp \stock_above
.endm

branch rsg_hitch_vehicle_step, rsi, "cmp r8b,1", ja, rsg_hitch_vehicle_step_next, rsg_hitch_vehicle_step_pickup, rsg_hitch_vehicle_step_next
branch rsg_hitch_trailer_step, rsi, "cmp r8b,1", ja, rsg_hitch_trailer_step_next, rsg_hitch_trailer_step_pickup, rsg_hitch_trailer_step_next
branch rsg_hitch_restore, r13, "cmp dl,1", ja, rsg_hitch_restore_next, rsg_hitch_restore_pickup, rsg_hitch_restore_next

.global rsg_hitch_pickup_candidate
rsg_hitch_pickup_candidate:
    cmp r8b, 1
    jbe .Lpickup_skip
    tagged rbp, .Lpickup_accept
.Lpickup_skip:
    jmp rsg_hitch_pickup_candidate_skip
.Lpickup_accept:
    jmp rsg_hitch_pickup_candidate_accept

.global rsg_hitch_tractor_candidate
rsg_hitch_tractor_candidate:
    cmp r8b, 1
    jbe .Ltractor_accept
    tagged rbp, .Ltractor_skip
    mov r8d, 1                       # fifth wheel for the subsequent socket call
.Ltractor_accept:
    jmp rsg_hitch_tractor_candidate_accept
.Ltractor_skip:
    jmp rsg_hitch_tractor_candidate_skip

.global rsg_hitch_release
rsg_hitch_release:
    cmp r9, 2
    jb .Lrelease_tractor
    tagged rdi+rcx, .Lrelease_pickup
.Lrelease_tractor:
    jmp rsg_hitch_release_tractor
.Lrelease_pickup:
    jmp rsg_hitch_release_pickup

.global rsg_hitch_hud
rsg_hitch_hud:
    cmp r8b, 1
    jbe .Lhud_tractor
    tagged rsi-0x230, .Lhud_pickup
    mov r8d, 1
.Lhud_tractor:
    jmp rsg_hitch_hud_tractor
.Lhud_pickup:
    jmp rsg_hitch_hud_pickup

.global rsg_hitch_hud_config
rsg_hitch_hud_config:
    movzx eax, byte ptr [rsi]
    tagged rsi-0x230, .Lhud_stock_config
    lea rax, [rip+rsg_tanker_config]
    jmp rsg_hitch_hud_config_next
.Lhud_stock_config:
    mov rax, [r15+rax*8]
    jmp rsg_hitch_hud_config_next

# This pickup-only query's kind value 2 is shared by both fuel trailers.
# Keep its existing result for native trailers and skip the custom tanker.
.global rsg_hitch_pickup_hint
rsg_hitch_pickup_hint:
    cmp byte ptr [rbp+0x230], bl
    jne .Lhint_skip
    tagged rbp, .Lhint_stock
.Lhint_skip:
    jmp rsg_hitch_pickup_hint_skip
.Lhint_stock:
    jmp rsg_hitch_pickup_hint_next

# Stock callers use this as an output-only 7-float vector. Change only the
# third argument at sites with the complete source trailer record.
.macro socket name, record, next
    .global \name
\name:
    tagged \record, .Lsocket_stock\@
    mov r8d, 1
.Lsocket_stock\@:
    call rsg_hitch_native_socket
    jmp \next
.endm
socket rsg_socket_vehicle_first, rsi, rsg_socket_vehicle_first_next
socket rsg_socket_vehicle_follow, rdi, rsg_socket_vehicle_follow_next
socket rsg_socket_vehicle_joint, rdi, rsg_socket_vehicle_joint_next
socket rsg_socket_trailer_first, rsi, rsg_socket_trailer_first_next
socket rsg_socket_trailer_follow, rsi, rsg_socket_trailer_follow_next
socket rsg_socket_trailer_joint, rsi, rsg_socket_trailer_joint_next
socket rsg_socket_attach, rdi+rsi, rsg_socket_attach_next

.global rsg_socket_reposition
rsg_socket_reposition:
    tagged rsi+rax, .Lreposition_stock
    mov eax, 1
    jmp .Lreposition_call
.Lreposition_stock:
    movzx eax, byte ptr [rsi+rax+0x230]
.Lreposition_call:
    lea rcx, [rsp+0x24]
    mov r14, r8
    mov rdi, rdx
    mov rdx, r8
    mov r8d, eax
    call rsg_hitch_native_socket
    jmp rsg_socket_reposition_next


# These two inlined solver updates dispatch through constant config rows.
# Custom trailers select the shared row before entering the same solver.
.global rsg_socket_vehicle_adjust
rsg_socket_vehicle_adjust:
    tagged rdi, .Lvehicle_adjust_stock
    mov r8d, 1
    call rsg_hitch_native_socket
    lea rax, [rip+rsg_tanker_config]
    jmp rsg_socket_vehicle_adjust_solve
.Lvehicle_adjust_stock:
    call rsg_hitch_native_socket
    jmp rsg_socket_vehicle_adjust_next

.global rsg_socket_trailer_adjust
rsg_socket_trailer_adjust:
    tagged r15, .Ltrailer_adjust_stock
    lea rcx, [rbp+0xc0]
    mov rdx, r14
    mov r8d, 1
    mov r15d, 2
    call rsg_hitch_native_socket
    lea rax, [rip+rsg_tanker_config]
    jmp rsg_socket_trailer_adjust_solve
.Ltrailer_adjust_stock:
    movzx r15d, byte ptr [r15+0x230]
    lea rcx, [rbp+0xc0]
    mov rdx, r14
    mov r8d, r15d
    call rsg_hitch_native_socket
    jmp rsg_socket_trailer_adjust_next

# Closest-tractor/height query keeps the fully selected configuration in R12
# across native calls and uses the platform kind only for its socket-formula
# and vehicle-eligibility arguments. Native axle and hitch geometry remain
# independent of the kind passed into the socket routine.
.global rsg_hitch_height
rsg_hitch_height:
    movzx ebx, byte ptr [rcx+0x230]
    tagged rcx, .Lheight_stock
    lea r12, [rip+rsg_tanker_config]
    mov ebx, 1
    jmp rsg_hitch_height_next
.Lheight_stock:
    lea r12, [rip+rsg_hitch_config_table]
    mov r12, [r12+rbx*8]
    jmp rsg_hitch_height_next

# Stock and custom configurations share the native layout but live at
# separate addresses. Replay both stock instructions on the fallback.
.macro config name, record, base, index, out, next, multiplier=8, table=rsg_hitch_config_table
    .global \name
\name:
    lea \base, [rip+\table]
    tagged \record, .Lconfig_stock\@
    lea \out, [rip+rsg_tanker_config]
    jmp \next
.Lconfig_stock\@:
    mov \out, [\base+\index*\multiplier]
    jmp \next
.endm
config rsg_config_drive_primary, rsi, rax, r8, rdx, rsg_config_drive_primary_next
config rsg_config_drive_alignment, rsi, rcx, r8, rcx, rsg_config_drive_alignment_next
config rsg_config_drive_kingpin, rsi, rdx, rax, rax, rsg_config_drive_kingpin_next
config rsg_config_drive_mass, rdx, rcx, rax, rax, rsg_config_drive_mass_next
config rsg_config_hitch_candidate, rbp, rcx, rax, rax, rsg_config_hitch_candidate_next
config rsg_config_hitch_attach, rdi+rsi, rcx, rax, rax, rsg_config_hitch_attach_next
config rsg_config_hitch_reposition, rsi+rdi, rcx, rax, rbx, rsg_config_hitch_reposition_next
config rsg_config_step_primary, rsi, rax, r8, rdi, rsg_config_step_primary_next
config rsg_config_step_alignment, rsi, rcx, r8, rcx, rsg_config_step_alignment_next
config rsg_config_step_kingpin, rsi, rdx, rax, rax, rsg_config_step_kingpin_next
config rsg_config_step_mass, r15, rcx, rax, rax, rsg_config_step_mass_next
config rsg_config_support, rbx, rcx, r14, rcx, rsg_config_support_next
config rsg_config_suspension, rsi, rcx, rax, rcx, rsg_config_suspension_next

config rsg_config_vehicle_distance, rsi, rcx, rax, rax, rsg_config_vehicle_distance_next
config rsg_config_operation_clearance, r12, rcx, rax, r14, rsg_config_operation_clearance_next
config rsg_config_sim_weight, rsi, rdx, rcx, rcx, rsg_config_sim_weight_next
config rsg_config_transport, r12, rcx, rax, rdi, rsg_config_transport_next
config rsg_config_position, rbx, rcx, rax, rax, rsg_config_position_next

.global rsg_config_area
rsg_config_area:
    tagged rax+rdx, .Larea_stock
    lea r9, [rip+rsg_tanker_config]
    jmp rsg_config_area_next
.Larea_stock:
    movzx r9d, byte ptr [rax+rdx+0x230]
    mov r9, [r8+r9*8]
    jmp rsg_config_area_next

.global rsg_config_tractor_weight
rsg_config_tractor_weight:
    tagged rbx, .Ltractor_weight_stock
    lea rax, [rip+rsg_tanker_config]
    jmp .Ltractor_weight_resume
.Ltractor_weight_stock:
    mov rax, [rcx+rax*8]
.Ltractor_weight_resume:
    mov r8, [rbx+0x80]
    jmp rsg_config_tractor_weight_next


# The native contact writer duplicates data from the stock axle table for
# the first two right-side wheels. Use the custom row on both sides.
.global rsg_config_wheel
rsg_config_wheel:
    lea rcx, [rip+rsg_hitch_config_table]
    tagged rdi, .Lwheel_config_stock
    lea r14, [rip+rsg_tanker_config]
    lea r15, [r14+0x6c]
    jmp rsg_config_wheel_next
.Lwheel_config_stock:
    mov r14, [rcx+rax]
    jmp rsg_config_wheel_next

.macro axle_sample name, output, original, custom, next
    .global \name
\name:
    pushfq
    push r10
    lea r10, [rip+rsg_tanker_config]
    cmp r14, r10
    pop r10
    jne .Lnative_sample\@
    movss \output, DWORD PTR [\custom]
    popfq
    jmp \next
.Lnative_sample\@:
    movss \output, DWORD PTR [\original]
    popfq
    jmp \next
.endm

axle_sample rsg_wheel_right_track, xmm9, rbx+rax, r14+0x70, rsg_wheel_right_track_next
axle_sample rsg_wheel_right_front, xmm5, rbx+rcx, r14+0x60, rsg_wheel_right_front_next
axle_sample rsg_wheel_right_middle, xmm5, rbx+rax, r14+0x64, rsg_wheel_right_middle_next

# The two integration passes have a separate hard-coded fuel geometry
# row for support forces. Both must resolve the same kingpin as attach.
.macro support_origin name, state, next
    .global \name
\name:
    tagged \state, .Lsupport_origin_stock\@
    lea rax, [rip+rsg_tanker_config]
    jmp \next
.Lsupport_origin_stock\@:
    lea rax, [rip+rsg_stock_fuel_config]
    jmp \next
.endm

.global rsg_vehicle_support_origin
rsg_vehicle_support_origin:
    mov rax, [rbp+0x6be0]
    jmp rsg_vehicle_support_origin_select
support_origin rsg_vehicle_support_origin_select, rax, rsg_vehicle_support_origin_next
support_origin rsg_trailer_support_origin, rsi, rsg_trailer_support_origin_next

.global rsg_tanker_support_length
rsg_tanker_support_length:
    tagged rbx, .Lsupport_length_stock
    lea rdx, [rip+rsg_tanker_config]
    mov ecx, 1
    jmp rsg_tanker_support_length_next
.Lsupport_length_stock:
    lea rdx, [rip+rsg_stock_fuel_config]
    jmp rsg_tanker_support_length_next

# Reuse the stock fifth-wheel response to tractor/trailer yaw error.
.macro yaw_step name, record, next, skip
    .global \name
\name:
    cmp BYTE PTR [\record+0x230], 1
    jbe .Lyaw_active\@
    tagged \record, .Lyaw_stock_skip\@
.Lyaw_active\@:
    jmp \next
.Lyaw_stock_skip\@:
    jmp \skip
.endm

yaw_step rsg_vehicle_yaw_step, rdi, rsg_vehicle_yaw_step_next, rsg_vehicle_yaw_step_skip
yaw_step rsg_trailer_yaw_step, rsi, rsg_trailer_yaw_step_next, rsg_trailer_yaw_step_skip

# The application uses a second copy of the same native chassis rows.
config rsg_app_hud_config, r15, rax, r14, rsi, rsg_app_hud_config_next, 8, rsg_app_config_table
config rsg_app_hud_capacity, r15, rax, r14, rax, rsg_app_hud_capacity_next, 8, rsg_app_config_table
config rsg_app_ground_config, r8, rdx, rcx, rcx, rsg_app_ground_config_next, 8, rsg_app_config_table

.global rsg_app_wheel_config
rsg_app_wheel_config:
    tagged rax, .Lapp_wheel_stock
    lea rax, [rip+rsg_tanker_config]
    jmp rsg_app_wheel_config_next
.Lapp_wheel_stock:
    movzx eax, byte ptr [rax+0x230]
    lea r10, [rip+rsg_app_config_table]
    mov rax, [r10+rax*8]
    jmp rsg_app_wheel_config_next


#include "trailer_turn.inc"

# Normalize the target using the displaced native call. The following
# instruction publishes the heading to both rendering and the kingpin solve.
.macro tanker_turn name, next
    .global \name
\name:
    call rsg_turn_native_atan2
    tagged rsi, .Ltanker_turn_return\@
    limit_towed_heading rsi
.Ltanker_turn_return\@:
    jmp \next
.endm
tanker_turn rsg_turn_vehicle, rsg_turn_vehicle_next
tanker_turn rsg_turn_trailer, rsg_turn_trailer_next

.section .rodata
.p2align 4
.global rsg_tanker_config
rsg_tanker_config:
    .zero 0x24
    .float 7600.0, 25000.0, 0.12
    .float 0.0, 1.20, 4.04
    .float 0.0, 0.0, 0.0, 0.0
    .float 2.682, 13.70, 0.0, 0.03, 0.0
    .float -5.428, -6.658, -7.888, -1.05, 1.05, 0.563
    .float 0.16, 0.12, 0.042, 0.105, 0.32, 0.10
    .long 0

.section .note.GNU-stack,"",@progbits
