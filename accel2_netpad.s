.set noreorder
.set noat
.text

# Injected at 0xA10000. The game calls this through the original pad reader's
# call site. Port 0 produces one sample per frame; port 1 uses its agreed pair.
    addiu   $sp, $sp, -32
    sd      $ra, 0($sp)
    sw      $a0, 8($sp)
    sw      $a2, 12($sp)
    lui     $t0, 0xa1
hold:
    lw      $t1, 0x208($t0)
    bne     $t1, $zero, hold
    nop
    jal     0x1747f0
    nop
    lui     $t0, 0xa1
    lw      $t1, 0x204($t0)
    beq     $t1, $zero, done
    lw      $t2, 8($sp)
    lw      $t3, 12($sp)
    beq     $t2, $zero, capture
    lw      $t4, 0x20c($t0)
    addiu   $t5, $zero, 1
    bne     $t2, $t5, done
    addiu   $t6, $zero, 36
    beq     $t4, $zero, done
    nop
    b       locate_agreed
    nop

capture:
    addiu   $t4, $t4, 1
    andi    $t5, $t4, 31
    sll     $t5, $t5, 6
    addu    $t5, $t5, $t0
    addiu   $t5, $t5, 0x1404
    move    $t7, $t3
    addiu   $t8, $t5, 32
capture_word:
    lw      $t6, 0($t7)
    sw      $t6, 0($t5)
    addiu   $t5, $t5, 4
    bne     $t5, $t8, capture_word
    addiu   $t7, $t7, 4
    # Sample the actual battle clock and PRNG while the game thread is at
    # this frame's input barrier, before publishing the capture tag.
    lui     $t6, 0x6b
    lw      $t7, 0x28d4($t6)
    sw      $t7, 0($t5)
    lw      $t7, 0x28d8($t6)
    sw      $t7, 4($t5)
    sw      $zero, 8($t5)
    sw      $zero, 12($t5)
    lw      $t7, 0x210($t0)
    sw      $t7, 16($t5)
    sw      $zero, 0x210($t0)
    lui     $t6, 0x40
    lw      $t7, -0x50a8($t6)
    lui     $t6, 0x10
    sltu    $t8, $t7, $t6
    bne     $t8, $zero, commit_capture
    andi    $t8, $t7, 7
    bne     $t8, $zero, commit_capture
    lui     $t6, 0x200
    addiu   $t6, $t6, -0xb0
    sltu    $t8, $t7, $t6
    beq     $t8, $zero, commit_capture
    nop
    lw      $t6, 0xa8($t7)
    sw      $t6, 8($t5)
    lw      $t6, 0xac($t7)
    sw      $t6, 12($t5)
commit_capture:
    sync
    sw      $t4, -36($t5)
    sw      $t4, 0x20c($t0)
    addiu   $t6, $zero, 4

locate_agreed:
    andi    $t5, $t4, 31
    sll     $t5, $t5, 7
    addu    $t5, $t5, $t0
    addiu   $t5, $t5, 0x400
wait_agreed:
    lw      $t1, 0x204($t0)
    beq     $t1, $zero, done
    lw      $t7, 0($t5)
    bne     $t7, $t4, wait_agreed
    nop
    sync
    lw      $t7, 8($sp)
    bne     $t7, $zero, copy_agreed
    lw      $t7, 68($t5)
    beq     $t7, $zero, copy_agreed
    nop
    # Only port 0 advances the native countdown, after both peers agree.
    sw      $t5, 16($sp)
    lui     $a0, 0x6b
    jal     0x1eba80
    addiu   $a0, $a0, 0x28d0
    lw      $t5, 16($sp)
    lw      $t3, 12($sp)
    addiu   $t6, $zero, 4
copy_agreed:
    addu    $t5, $t5, $t6
    addiu   $t8, $t5, 32
apply_word:
    lw      $t7, 0($t5)
    sw      $t7, 0($t3)
    addiu   $t5, $t5, 4
    bne     $t5, $t8, apply_word
    addiu   $t3, $t3, 4
    # A configured local pad returns 32 bytes. Return the same size when
    # applying the remote player's data even if that local pad is disconnected.
    addiu   $v0, $zero, 32

done:
    ld      $ra, 0($sp)
    jr      $ra
    addiu   $sp, $sp, 32

    # The original clock call site is redirected here. While online, record
    # eligibility for the next pad barrier. Offline retains the native call.
    .org 0x1c0
clock_request:
    lui     $t0, 0xa1
    lw      $t1, 0x204($t0)
    beq     $t1, $zero, offline_clock
    lbu     $t1, 0($a0)
    # The native countdown advances only when none of the low three bits are set.
    andi    $t1, $t1, 7
    bne     $t1, $zero, clock_done
    addiu   $t1, $zero, 1
    sw      $t1, 0x210($t0)
clock_done:
    jr      $ra
    nop
offline_clock:
    j       0x1eba80
    nop

    .org 0x300
rng_trace:
    # ra is the game caller, and v1 contains the next state.
    addiu   $sp, $sp, -48
    sd      $t0, 0($sp)
    sd      $t1, 8($sp)
    sd      $t2, 16($sp)
    sd      $t3, 24($sp)
    sd      $t4, 32($sp)
    lui     $t0, 0xa1
    lw      $t1, 0x204($t0)
    beq     $t1, $zero, rng_global_store
    lui     $t2, 0x35
    addiu   $t2, $t2, -0x1950
    bne     $ra, $t2, rng_global_trace
    nop
    b       rng_record
    sd      $3, 0x220($t0)
rng_global_trace:
    sd      $3, 0xa8($s0)
rng_record:
    lw      $t1, 0x218($t0)
    andi    $t2, $t1, 255
    sll     $t2, $t2, 5
    addu    $t2, $t2, $t0
    addiu   $t2, $t2, 0x1c00
    lw      $t3, 0x20c($t0)
    sw      $t3, 0($t2)
    sw      $ra, 4($t2)
    sd      $3, 8($t2)
    lui     $t3, 0x6b
    lw      $t4, 0x28d0($t3)
    sw      $t4, 16($t2)
    lw      $t4, 0x28d4($t3)
    sw      $t4, 20($t2)
    addiu   $t1, $t1, 1
    sync
    sw      $t1, 24($t2)
    sw      $t1, 0x218($t0)
    b       rng_done
    nop
rng_global_store:
    sd      $3, 0xa8($s0)
rng_done:
    ld      $t0, 0($sp)
    ld      $t1, 8($sp)
    ld      $t2, 16($sp)
    ld      $t3, 24($sp)
    ld      $t4, 32($sp)
    addiu   $sp, $sp, 48
    j       0x17b7e8
    and     $2, $2, $4

    .org 0x3c00
rng_input:
    # The caller's original return address is saved on the native stack.
    # Only this observed call site uses the shared initial seed and its own
    # call count. Other callers keep using the native RNG state.
    lui     $a2, 0xa1
    lw      $a3, 0x204($a2)
    beq     $a3, $zero, rng_native_input
    ld      $ra, 8($sp)
    lui     $a3, 0x35
    addiu   $a3, $a3, -0x1950
    bne     $ra, $a3, rng_native_input
    nop
    b       rng_multiply
    ld      $a0, 0x220($a2)
rng_native_input:
    ld      $a0, 0xa8($s0)
rng_multiply:
    lui     $ra, 0x18
    j       0x16f4f0
    addiu   $ra, $ra, -0x4834
