---
title: Retry lab
weight: 3
experiment: retry
question: Can a retry charge you twice?
description: Compare two banks when a phone loses a payment confirmation. Then retry a declined payment after the balance changes.
---
When a phone loses the reply to a payment, it may send the same request again. A bank that charges for every message can transfer money twice. Both accounts still add up to the right total, so checking the total alone misses the mistake.

In the lost reply example, Ines starts with $120.50. One $25.25 payment leaves her with $95.25. If the bank treats the retry as a new payment, she ends up with **$70.00**. The missing $25.25 is in Tomas’s account.

## What if the first payment failed?

Tomas tries to send $50.00 from an account with just $30.00. The bank declines, but his phone loses the reply. Before the phone tries again, Ines sends him $25.25.

Tomas now has $55.25. He can afford the payment. Should the bank send it this time?

The answer depends on whether he asked for a **new payment**. The phone attaches a unique number to each request so the bank can tell the difference.

1. **Repeat request 1.** The bank looks up the receipt and returns the original decline. Tomas keeps $55.25.
2. **Change the amount on request 1.** The bank reports a conflict. The original receipt stays intact.
3. **Send $50.00 with a fresh number.** The bank treats it as a new payment and approves it. Tomas has $5.25 left.

## What the proof covers

Keeping the two accounts’ total constant would still allow a bank to charge someone twice. The stronger rule says that repeating a payment request never moves the money again, even after any number of other payments.

The proof assumes the bank handles requests one at a time and keeps every receipt. It leaves open how a real bank would preserve those receipts through a crash.
