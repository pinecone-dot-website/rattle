---
title: Software factory
weight: 4
experiment: factory
question: Should the vending machine return your quarter?
description: Ask an AI to build a machine that sells water for 75¢. Two different refund policies fit that request.
---

> Build a machine that sells water for 75 cents and tea for $1.25.

You put in a quarter and choose water. Should the machine keep your credit while you find more coins, or return the quarter immediately?

Both answers fit the request. A proof can establish either policy once you choose one.

## From words to rules

In the full experiment, an AI drafts the rules and a second review looks for ambiguity. A person reviews the choices before the AI selects an implementation from a limited set of operations. AnTT checks the resulting proof against the approved rules.

The two prepared contracts differ on underpayment. Suppose you decide to keep partial payments as credit, refund sold-out selections and return all credit on a jam. Here is what three separate purchases should look like.

| Inserted | Water selection | Result                 |
| -------: | --------------- | ---------------------- |
|    $0.25 | In stock        | $0.25 credit           |
|    $1.00 | In stock        | Water and $0.25 change |
|    $1.00 | Jammed          | $1.00 refund           |

## What the proof covers

Every cent inserted must be accounted for as **credit, money returned or sales revenue** after any finite sequence of actions. If the machine keeps a dollar after a jam and clears the credit, that dollar disappears from the accounting. The proof fails.

The model assumes accurate jam detection and enough change. You still have to decide whether the rules express what you meant.
