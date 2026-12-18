---
name: card
description: Ask with a card instead of plain choices when the answer needs more than one pick, such as a form to fill in, an approval with a note, dates, or several fields at once. Use for 카드, 양식, 폼, 신청서, 입력 받기, or approval with details.
compatibility: Runs only inside the InternKim agent, whose ask_input tool takes a card.
metadata:
  kim.intern.tool-references: "ask_input"
---

# Card

A card is `ask_input` with `card` in place of `choices`. The InternKim web and app draw it under the question; notifications and apps without cards show the question and each button as a numbered option.

Ask with `choices` when one pick from a short list answers the question. Use a card when the person fills in or adjusts values, answers several things at once, or approves something whose details they should see first.

## Write it

1. Before your first card in a conversation, read `<skill>/references/express.md`. It is the grammar and the only components the messenger draws.
2. Write `question` as a complete sentence that stands alone, since some readers see only it.
3. Put one A2UI Express block in `card`.
4. Give every Button an Event of its own, named for what it does, such as `approve_expense`, and put the inputs it should send in its context. Two buttons with one event name are refused, since the answer could not say which was pressed.
5. Write every label in the requester's language.

## After

The answer is the pressed button's label and the values its context named. A refused card names the line to fix: fix that line and ask again. Where a card cannot be shown, ask with `choices`.
