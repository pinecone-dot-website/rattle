---
title: Machine numbers
weight: 5
experiment: overflow
question: Can a deposit make you poor?
description: Fill a 16-bit gift card past its limit and compare three ways a computer can add.
---
The first four experiments count with whole numbers that never run out. A computer stores each number in a fixed number of bits. A gift card that keeps its balance in 16 bits can hold at most 65,535 cents, or **$655.35**.

Ines has $655.00 on her card. She adds 36 cents.

## Three ways to add

| Rule | $655.00 + $0.36 | $655.00 + $1.00 |
| --- | ---: | ---: |
| Wrapping | $0.00 | $0.64 |
| Saturating | $655.35 | $655.35 |
| Checked | Declined, $0.36 returned | Declined, $1.00 returned |

**Wrapping** keeps only the lowest 16 bits. The true sum, 65,536 cents, needs a 17th bit, so the card drops it and reads zero. A processor's ordinary add instruction behaves this way.

**Saturating** stops at the largest value. Ines has $655.35 and the extra cents are gone. The playground used the same idea for subtraction, stopping at zero, and nothing was lost there. Here, money is.

**Checked** addition tests whether the sum fits before changing the balance. If it doesn't, the card declines the deposit and hands the money back.

## Each rule keeps its own promise

AnTT proves that a wrapped result always fits in 16 bits, and that a saturated result never exceeds the true sum. Both claims are true. Neither says the money is safe.

The deposit contract makes three promises for every width and every balance that fits:

1. The new balance still fits.
2. Every cent is kept or handed back. The new balance plus the refund equals the old balance plus the deposit.
3. A deposit that fits is accepted.

Only the checked rule passes. The third promise rules out a lazy fix that refuses every deposit.

## Who has to check?

A checked deposit tests the sum while the program runs. A precondition moves that work to the caller, who must prove the sum fits before the addition can run at all. Rattle uses this idea to skip bounds checks: each caller proves its index is in range. Look for `add_within` in the mathematics below.

## What the proof covers

The proof holds for every register width, not only 16 bits. A 32-bit account reaches its limit at $42,949,672.95.

This is a model of machine arithmetic built from AnTT's whole numbers. It is not Rattle's own integer type, and it says nothing about how a particular processor or compiler adds. It also assumes the refund actually reaches Ines.
