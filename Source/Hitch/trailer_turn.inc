# Both native towing passes solve the hitch at 120 Hz. XMM0 contains the
# normalized, collision-limited target heading. Advance along the short arc,
# then let the native solver place the chassis around the same kingpin.
# The native trigonometry immediately following this site clobbers XMM1–3.
.macro limit_towed_heading trailer
    movss xmm1, DWORD PTR [\trailer+0x1e0]
    ucomiss xmm1, DWORD PTR [rip+.Lturn_pi]
    ja .Lturn_done\@
    ucomiss xmm1, DWORD PTR [rip+.Lturn_minus_pi]
    jb .Lturn_done\@
    movaps xmm2, xmm0
    subss xmm2, xmm1
    ucomiss xmm2, DWORD PTR [rip+.Lturn_pi]
    jp .Lturn_done\@
    jbe .Lturn_lower\@
    subss xmm2, DWORD PTR [rip+.Lturn_circle]
    jmp .Lturn_magnitude\@
.Lturn_lower\@:
    ucomiss xmm2, DWORD PTR [rip+.Lturn_minus_pi]
    jae .Lturn_magnitude\@
    addss xmm2, DWORD PTR [rip+.Lturn_circle]
.Lturn_magnitude\@:
    movss xmm3, DWORD PTR [rip+.Lturn_step]
    ucomiss xmm2, xmm3
    ja .Lturn_apply\@
    movss xmm3, DWORD PTR [rip+.Lturn_minus_step]
    ucomiss xmm2, xmm3
    jae .Lturn_done\@
.Lturn_apply\@:
    # Existing finite headings come from native atan2(sin, cos). Keep the
    # result in the same closed range, even while crossing north on a turn.
    addss xmm3, xmm1
    ucomiss xmm3, DWORD PTR [rip+.Lturn_pi]
    jbe .Lturn_check_lower\@
    subss xmm3, DWORD PTR [rip+.Lturn_circle]
    jmp .Lturn_use\@
.Lturn_check_lower\@:
    ucomiss xmm3, DWORD PTR [rip+.Lturn_minus_pi]
    jae .Lturn_use\@
    addss xmm3, DWORD PTR [rip+.Lturn_circle]
.Lturn_use\@:
    movss xmm0, xmm3
.Lturn_done\@:
.endm

.pushsection .rodata
.p2align 2
.Lturn_step:       .float  0.01308996939  # 0.75 degrees/tick, 90 degrees/second
.Lturn_minus_step: .float -0.01308996939
.Lturn_pi:         .float  3.141592654
.Lturn_minus_pi:   .float -3.141592654
.Lturn_circle:     .float  6.283185307
.popsection
