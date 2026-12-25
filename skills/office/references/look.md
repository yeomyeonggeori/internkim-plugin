# Look

A file's look is decided once, from its subject, and written as twelve values. Code derives every color, size, space and table style from them, so a page or a document only names styles and never sets a color, a font or a size of its own.

## Write it

`look.json` in a deck's folder, `<title>.look.json` beside any other file. Write the fields in this order:

```json
{
  "subject": "three physical things a person in this subject's world touches or sees every day, each with its material or color",
  "signature": "the one device this file is remembered by, in a sentence",
  "paper": "#RRGGBB", "ink": "#RRGGBB", "accent": "#RRGGBB", "support": "#RRGGBB",
  "display": "family", "text": "family",
  "contrast": "quiet | firm | loud",
  "corner": "square | soft | round",
  "grouping": "rule | tint | block",
  "density": "airy | regular | compact"
}
```

- **subject** comes first because the rest is taken from it: a tool, a surface, a uniform, a sign. A heading of the file names a topic, and a topic has no color, so it is not one of the three. With the titles covered, a file about a fish market and one about a payments API must not be mistaken for each other.
- **paper, ink, accent, support** are colors of those things. Paper is the page: the lightest or the darkest of them whatever its hue, so blue, pink, yellow, green or near-black as the thing is, never a pale grey or beige because it is safe. A vivid hue goes lighter or darker until text rests on it; its full strength is for the accent. Ink is the text and reads on paper at 7:1, accent the one color kept for what matters most, support a second color for charts. Printed files turn a dark paper into ink on white by themselves.
- **display** sets titles and large figures, **text** everything else. `office guide look` says what each family is like; add `"figures": "family"` only when numbers should differ from titles.
- **contrast** is how far titles and figures stand from body text: quiet for a file read at a desk, firm for a meeting, loud for a room.
- **corner** and **grouping** say how parts are held together: hairline rules, tinted panels or inverted blocks.
- **signature** is one device a reader sees on every page and could name afterwards, and nothing else decorative: a shape from the subject that holds a number or a label, such as a route sign or a luggage tag. A deck draws it once, in `signature.svg`.

What the person asks for (a color, a mood, a font, "like our last report") overrides everything here. Then the company's brand color, which `office guide look` gives as the accent. Only then the subject.

Some looks turn up whatever the subject is and read as nobody's choice: white with a corporate blue or teal and pale rounded cards; warm cream with a serif and terracotta; near-black with one acid accent. Without a stated preference, do not spend the freedom there; `office check` answers `LOOK_COMMON` when a look is one of them, and the look is then chosen again from other things the subject names. `office guide look` also lists the looks of this person's recent files: a new subject does not repeat one.

## Check it

`office check look.json` refuses colors that do not read against each other and a family the skill does not have, then answers with every color and size it derived. To change the look later, change a value and run the same `create` or `merge` again.
