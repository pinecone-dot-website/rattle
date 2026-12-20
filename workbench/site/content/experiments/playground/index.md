---
title: Proof playground
weight: 1
experiment: playground
question: How many slots are free?
description: Catch a counting error and turn a few examples into a rule that works for every input.
---
A buffer is a temporary storage area. Imagine eight parking spaces with three cars parked in them. How many more cars can fit?

## A plausible mistake

The first program adds the number of occupied spaces to the total capacity. It reports **eleven free spaces** in a lot with only eight. One example is enough to show that the program is wrong.

Subtracting instead gives five. But what if the sensor reports ten cars in a lot with eight spaces?

## A rule for every input

We decide that an overfull lot has zero free spaces. Our program uses whole numbers starting at zero, with subtraction that stops at zero.

| Capacity | Occupied | Free |
| ---: | ---: | ---: |
| 8 | 3 | 5 |
| 8 | 8 | 0 |
| 8 | 10 | 0 |

The rule is simple. Add the free spaces to the occupied spaces and you should get the larger of capacity and occupancy. In the last row, zero plus ten gives ten.

## What the proof covers

AnTT, the proof checker, checks that the subtraction program satisfies this rule for **every pair of nonnegative whole numbers**. Whether the sensor counted the cars correctly is a separate question.

Now imagine that same subtraction rule applied to a bank account.
