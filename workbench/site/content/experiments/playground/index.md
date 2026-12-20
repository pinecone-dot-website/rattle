---
title: Proof playground
weight: 1
experiment: playground
question: How many parking spaces are free?
description: Catch a counting error and turn a few examples into a rule that works for every input.
---
Imagine a parking lot with eight spaces. Three cars are parked. How many more can fit?

## A plausible mistake

The first program adds the three parked cars to the lot’s capacity of eight. It reports **eleven free spaces** in a lot with only eight. One example is enough to show that the program is wrong.

Subtracting instead gives five. But what if the sensor reports ten cars in a lot with eight spaces?

## A rule for every input

We decide that an overfull lot has zero free spaces. Our program uses whole numbers starting at zero, with subtraction that stops at zero.

| Capacity | Cars reported | Free spaces |
| ---: | ---: | ---: |
| 8 | 3 | 5 |
| 8 | 8 | 0 |
| 8 | 10 | 0 |

Add the number of free spaces to the number of cars the sensor reports. The sum should equal whichever is greater, the lot’s capacity or the sensor’s count. In the first row, 5 + 3 equals the capacity of 8. In the last row, 0 + 10 equals the reported count of 10.

## What the proof covers

AnTT, the proof checker, checks that the subtraction program satisfies this rule for **every pair of nonnegative whole numbers**. Whether the sensor counted the cars correctly is a separate question.

## Why this matters in software

A memory buffer temporarily holds data. If it can hold eight items and already contains three, it has room for five more. The same proof covers the arithmetic in both cases. The program still has to count the items correctly.
