# Look

A file's look is eleven values taken from its subject. Code derives every color, size, space and table style from them, so nothing in the file sets a color, a font or a size of its own.

The command that makes a file chooses its look from the request and the file's own headings, and keeps it: `look.json` in a deck's folder, `<title>.look.json` beside any other file. Leave it as it is unless the person asks for a color, a mood or a font, or wants files to match.

## Change it

- A file already made: change the value in its look file and run the same `create` or `merge` again.
- A new file the person described ("in our green", "set it in Gowun Dodum", "like our last report"): the request reaches the choice, so make the file first and read the look file; change only what does not follow the person's words.
- On a host that gives the command no model, the result says the look is `plain`: write the look file yourself, every value from three things of the subject's world, and run the command again.
- Files that belong together: pass one look file to each with `--look`, or copy it into the deck's folder as `look.json`.

```json
{
  "subject": "three physical things of this subject's world, a phrase each with its material or color",
  "paper": "#RRGGBB", "ink": "#RRGGBB", "accent": "#RRGGBB", "support": "#RRGGBB",
  "display": "family", "text": "family",
  "contrast": "quiet | firm | loud",
  "corner": "square | soft | round",
  "grouping": "rule | tint | block",
  "density": "airy | regular | compact"
}
```

- **paper** is the page, light or dark: its hue is kept, and code sets it as pale or as deep as reading needs. **ink** is the text, at 7:1 on paper. **accent** is the one color kept for what matters most, **support** a second color for charts. A printed file turns a dark paper into ink on white by itself.
- **display** sets titles and large figures, **text** everything else; the list after this guide says what each family is like. A font the person names that the skill does not ship is looked for among the attachments, the data room, its cache and Google Fonts; `REQUESTED_FONT_UNAVAILABLE` says it was not found, and the reply then offers to rebuild when the person attaches the font file.
- **contrast** is how far titles and figures stand from body text: quiet for a file read at a desk, loud for a room.
- **shown** is a deck's alone, how its readers meet it: `desk`, `room`, `far` or `loop`. The first check answers it from the request. In `far` and `loop` every text is large and the foot goes, and a loop runs by itself. Change it when the person moves the deck, such as from a talk to the screen in the hall.
- **reading** is left out, or `"reading": "large"` for readers who see poorly, as many old people do, and for text read off a wall: a printed file's text grows by a third.

The command refuses a look whose colors do not read against each other and names the two.
