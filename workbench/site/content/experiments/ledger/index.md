---
title: Bank ledger
weight: 2
experiment: ledger
question: Can a transfer create money?
description: Follow a payment between two accounts and see how a missing check creates 75 cents.
---
Ines has $120.50. Tomas has $30.00. Together they have **$150.50**. Whatever they send each other, that total should stay the same.

## A transfer that works

Ines sends Tomas $25.25. She now has $95.25 and he has $55.25. The two balances still add up to $150.50.

## The missing check

Tomas tries to send $56.00 back. He is 75 cents short. The broken program subtracts $56.00 from his balance, stopping at zero, and credits Ines the full amount.

| Outcome | Ines | Tomas | Total |
| --- | ---: | ---: | ---: |
| Before | $95.25 | $55.25 | $150.50 |
| Broken transfer | $151.25 | $0.00 | $151.25 |
| Correct decline | $95.25 | $55.25 | $150.50 |

The program just created **75 cents**. To fix it, check the sender’s balance before changing either account.

## What the proof covers

For every pair of balances and every amount in whole cents, a funded transfer moves exactly the requested amount. An overdraft leaves both accounts unchanged. Either way, their total stays the same.

That guarantee covers one transfer at a time. What happens if the same payment arrives twice?
