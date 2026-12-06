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
