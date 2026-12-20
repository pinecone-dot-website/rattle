---
title: How it works
description: A test checks an example. A proof explains why a rule holds for every input the rule covers.
---
## Start with a promise

Suppose a program should transfer money only when the sender has enough. Try sending $10 from a $5 account. If it succeeds, you have found a **counterexample**. A single counterexample can disprove the promise.

If the test passes, you still have every other balance and amount to consider.

## Write the contract

A contract puts the promise in precise terms. For any two balances and a transfer amount in nonnegative whole cents, the program must move exactly that amount when the sender can pay. Otherwise, both balances must stay unchanged.

Making the units and the two cases explicit gives us something a computer can check.

## Check the reasoning

An AI can propose a program and a mathematical argument for why it meets the contract. A proof assistant called [AnTT](https://github.com/anthropics/rattle/tree/main/antt) checks the steps. Its kernel is the part that decides whether the proof follows from the rules.

A rejected proof might mean the program has a bug. It might also mean the argument is incomplete. Finding a specific input that breaks the rule helps tell those cases apart.

## Try a recorded example

On the [experiment pages](/experiments/), the sliders and buttons replay results prepared before publication. You can compare two programs instantly, even when the proof checker is offline. In the Retry Lab the faulty bank is a separate simulation.

Open **Inspect the mathematics** to read the program, the rule and the proof that AnTT checked. A single row of numbers shows what happened for one input. The proof explains why the rule holds across all allowed inputs.

## Read the fine print

A proof is only as useful as the contract. Two transfers can preserve the total while charging a customer twice. The retry experiment adds a separate rule to catch that mistake.

These walkthroughs describe research models using AnTT’s native whole-number arithmetic. They rely on the checker and its underlying tools. They do not certify a deployed application, its hardware or the AI’s interpretation of your words.
