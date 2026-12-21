---
title: How it works
description: Tests check the cases you try. A proof shows why a rule holds for every input it covers.
---

## What can a test miss?

Tomas has $55.25. Test two banking programs by sending that amount to Ines. Both pass.

Try again with the same balance and ask for $55.26. One bank declines. The other takes $55.25 from Tomas and credits Ines $55.26. **It just created a penny.**

That penny is a **counterexample**. It breaks the rule that transfers must keep the total unchanged. A proof must cover every balance and amount, including that extra cent.

Try it in the [bank ledger](/experiments/ledger/). Select **Exact balance**, then **1¢ over**.

## Write the contract

A contract puts the promise in precise terms. For any two balances and a transfer amount in nonnegative whole cents, the program must move exactly that amount when the sender can pay. Otherwise, both balances must stay unchanged.

Making the units and the two cases explicit gives us something a computer can check.

## Check the reasoning

An AI can propose a program and a mathematical argument for why it meets the contract. A proof assistant called [AnTT](https://github.com/anthropics/rattle/tree/main/antt) checks the steps. Its kernel is the part that decides whether the proof follows from the rules.

A rejected proof might mean the program has a bug. It might also mean the argument is incomplete. Finding a specific input that breaks the rule helps tell those cases apart.

## Try it yourself

On the [experiment pages](/experiments/), the sliders and buttons replay recorded results. You can compare two programs even when the checker is offline. In the retry lab the faulty bank is a separate simulation.

Open **Inspect the mathematics** to read the code, contract and proof. In the live [proof playground](/experiments/playground/), select **Start challenge** to break a rule, repair it and ask AnTT to check your edit.

## Read the fine print

A proof is only as useful as the contract. Two transfers can preserve the total while charging a customer twice. The retry experiment adds a separate rule to catch that mistake.

These walkthroughs describe research models using AnTT’s native whole-number arithmetic. They rely on the checker and its underlying tools. They do not certify a deployed application, its hardware or the AI’s interpretation of your words.
