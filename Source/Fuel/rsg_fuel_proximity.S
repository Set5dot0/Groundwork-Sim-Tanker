.intel_syntax noprefix
.section .text,"ax",@progbits

.global rsg_depot_capture_coordinate
rsg_depot_capture_coordinate:
    # The candidate loop replaces RDI with its remaining byte count. Keep
    # its former world pointer in the free local beyond call shadow space.
    # The native code uses just XMM6.x; retain the entire depot point there.
    mov [rsp + 0x20], rdi
    movups xmm6, xmmword ptr [rbx + rcx]
    movss xmm8, dword ptr [rbx + rcx + 8]
    jmp rsg_depot_capture_continue

.macro save_distance_inputs
    sub rsp, 88
    movaps [rsp + 0x20], xmm0
    movaps [rsp + 0x30], xmm1
.endm

# Stock candidates replay the original hypotf with its original operands.
# A marked tanker returns either its socket distance or positive infinity,
# which takes the native ineligible-candidate branch.
.macro finish_distance
    xorps xmm2, xmm2
    ucomiss xmm0, xmm2
    jae .Lcustom_score\@
    movaps xmm0, [rsp + 0x20]
    movaps xmm1, [rsp + 0x30]
    add rsp, 88
    jmp rsg_native_hypot
.Lcustom_score\@:
    add rsp, 88
    ret
.endm

.macro depot_distance name, record
    .global \name
\name:
    mov rdx, [rsp + 0x28]
    save_distance_inputs
    movaps [rsp + 0x40], xmm6
    lea r8, [rsp + 0x40]
    lea rcx, [\record]
    call rsg_depot_candidate_score
    finish_distance
.endm

depot_distance rsg_depot_first_candidate, rbp
depot_distance rsg_depot_next_candidate, "rbx - 0x230"

.global rsg_machine_selector
rsg_machine_selector:
    # From the cab, use the stock selector for both fuel trailers.
    cmp byte ptr [rdx + 0x100c], 1
    jne .Lnative_machine_selector
    sub rsp, 72
    mov [rsp + 0x20], rcx
    mov [rsp + 0x28], rdx
    mov [rsp + 0x30], r8
    mov [rsp + 0x38], r9
    mov rcx, r9
    call rsg_is_custom_tanker
    mov rcx, [rsp + 0x20]
    mov rdx, [rsp + 0x28]
    mov r8, [rsp + 0x30]
    mov r9, [rsp + 0x38]
    add rsp, 72
    test eax, eax
    jnz rsg_select_machine_from_tanker
.Lnative_machine_selector:
    push r15
    push r14
    push r13
    jmp rsg_machine_selector_continue

.global rsg_generator_operator_distance
rsg_generator_operator_distance:
    save_distance_inputs
    lea rcx, [r15 - 0x238]
    mov rdx, rdi
    call rsg_dispense_operator_score
    finish_distance

.global rsg_generator_hose_distance
rsg_generator_hose_distance:
    save_distance_inputs
    lea rcx, [r15 - 0x238]
    lea rdx, [r13 - 0x238]
    mov r8, rdi
    call rsg_trailer_recipient_score
    finish_distance

.section .note.GNU-stack,"",@progbits
