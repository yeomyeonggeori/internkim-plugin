from staged_deck_fixture import PICTURE

BALLAST = '<svg aria-hidden="true" width="1400" height="560" style="flex: 0 1 560px; min-height: 0; width: 100%"></svg>'

HEADING = "<h2>Revenue grew 18 percent in the third quarter</h2>"
BODY = "<p>The logistics business closed the quarter above its plan in every region.</p>"

SEEDED_STYLE = """
.short { max-height: 700px; }
.callout { border-left: 10px solid var(--accent); padding: 24px 28px; background: var(--surface); }
.strip { position: relative; padding: 28px 40px; background: var(--surface); }
.strip > i.bar { position: absolute; left: 0; top: 0; width: 8px; height: 100%; background: var(--accent); }
.column { width: 560px; }
.middle { text-align: center; }
.loose-rows > div { display: flex; gap: var(--s4); }
.wide-line { width: 1460px; text-align: right; }
.narrow-cell { width: 110px; word-break: break-all; }
.spill { position: absolute; left: 1200px; top: 400px; width: 700px; margin: 0; }
.short-card { height: 70px; padding: 28px; background: var(--surface); border-radius: var(--corner); }
.stacked-a { position: absolute; left: 96px; top: 300px; width: 700px; margin: 0; }
.stacked-b { position: absolute; left: 160px; top: 312px; width: 700px; margin: 0; }
.tall-number { flex: 1; display: flex; flex-direction: column; justify-content: center; padding: 28px; background: var(--surface); border-radius: var(--corner); }
.amount { width: 330px; font-size: var(--size-figure); line-height: 1; }
.amount .unit { font-size: 0.3em; margin-left: 10px; }
"""

FOOT = PICTURE


UNFOOTED = {"FOOT_NOT_REACHED", "WIDTH_NOT_REACHED", "CARD_NOT_FILLED"}


def footed(content):
    if isinstance(content, tuple):
        return content[0], content[1] + FOOT
    return content + FOOT

SEEDED = {name: content if name in UNFOOTED else footed(content) for name, content in {
    "CANVAS_NOT_FILLED": (' class="short"', f'{HEADING}{BODY}'),
    "ONE_SIDED_ACCENT_BAR": f'{HEADING}<div><div class="callout">{BODY}</div></div>',
    "BROKEN_WORD": f'{HEADING}<div class="narrow-cell">Subscription renews monthly</div>',
    "OUT_OF_FRAME": f'{HEADING}<p class="spill">The logistics business closed the quarter above its plan in every region.</p>',
    "CONTENT_OVERFLOW": f'{HEADING}<div><div class="short-card"><p>The logistics business closed the quarter above its plan in every region.</p><p>Costs fell in each of the four quarters while volume grew.</p></div></div>',
    "CONTENT_OVERLAP": f'{HEADING}<p class="stacked-a">The logistics business closed the quarter above its plan in every region.</p><p class="stacked-b">The logistics business closed the quarter above its plan in every region.</p>',
    "FOOT_NOT_REACHED": f'{HEADING}{BODY}',
    "WIDTH_NOT_REACHED": f'{HEADING}<p class="column">The logistics business closed the quarter above its plan in every region.</p>{PICTURE.replace("width: 100%", "width: 560px")}',
    "CENTRED_TEXT": f'{HEADING}<p class="middle">Every region is above its plan.</p>',
    "COLUMNS_DRIFT": f'{HEADING}<div class="loose-rows"><div><p>North</p><p>Above plan</p></div><div><p>South and islands</p><p>Above plan</p></div><div><p>West</p><p>On plan</p></div></div>',
    "OUTSIDE_MARGINS": f'{HEADING}<p class="wide-line">The logistics business closed the third quarter above its plan in every region it serves, and by the widest margin in the south.</p>',
    "CARD_NOT_FILLED": f'{HEADING}<div class="tall-number"><p class="big">18%</p></div>',
    "SIZE_OUTSIDE_LOOK": f'{HEADING}<p style="font-size: 27px">The logistics business closed the quarter above its plan in every region.</p>',
    "COLOR_OUTSIDE_LOOK": f'{HEADING}<p style="color: #7A00FF">The logistics business closed the quarter above its plan in every region.</p>',
    "FONT_OUTSIDE_LOOK": f'{HEADING}<p style="font-family: MaruBuri">The logistics business closed the quarter above its plan in every region.</p>',
    "CHART_COLLAPSED": f'{HEADING}<figure data-chart="bar" data-labels="Q1, Q2" data-values="10, 12" style="flex: none; width: 600px; height: 120px; min-height: 0"></figure>',
    "TEXT_RUNT": f'{HEADING}<p class="amount">4.5<span class="unit">억 원</span></p>',
}.items()}

CLEAN_STYLE = """
.split { display: flex; gap: 64px; align-items: stretch; flex: 1; }
.split.spread { flex: none; align-items: center; }
.split > * { flex: 1; }
.split > p, .split > div { align-self: center; }
table { height: 560px; }
.stages { display: flex; flex-direction: column; justify-content: space-between; flex: 1; list-style: none; padding: 0; margin: 0; }
.stages li { display: flex; flex: 1; gap: 24px; align-items: center; border-bottom: 1px solid var(--line); }
.stages b { width: 220px; color: var(--accent); }
.wide { flex: 2; }
.narrow { flex: 1; }
figure { width: 900px; height: 560px; }
.stretch { flex: 1; align-items: stretch; }
.stretch > .card { justify-content: center; }
.split.spread > .narrow { align-self: center; display: flex; flex-direction: column; gap: 16px; padding: 48px; background: var(--surface); border-radius: var(--corner); }
"""

CLEAN = [
    [
        f'<h1>Third quarter results beat the plan</h1>{BODY}',
        f'{HEADING}<div class="split"><figure data-chart="bar" data-labels="Q1, Q2, Q3, Q4 plan" data-values="96, 110, 128, 140" data-unit="M"></figure><p>Q3 was the strongest quarter of the year, ahead of Q2 by 16 percent.</p></div>',
        f'<h2>Regional results</h2><table><tr><th>Region</th><th>Revenue</th><th>Plan</th></tr><tr><td>Seoul</td><td>52M</td><td>48M</td></tr><tr><td>Busan</td><td>41M</td><td>40M</td></tr><tr><td>Daegu</td><td>35M</td><td>33M</td></tr></table>',
        '<h2>Four steps for the fourth quarter</h2><ol class="stages"><li><b>October</b><span>Open the Incheon depot</span></li><li><b>November</b><span>Move peak routes to night shifts</span></li><li><b>December</b><span>Review cost per parcel with the board</span></li><li><b>January</b><span>Publish the new route map</span></li></ol>',
    ],
    [
        '<h1>Cold chain readiness review</h1><p>Prepared for the operations committee</p>',
        '<h2>Spoilage fell to 0.8 percent</h2><div class="split spread"><div class="wide"><p>Sensors on all 41 trucks report every minute, and alerts reach the dispatcher in under two.</p></div><div class="narrow"><div class="figure accent">0.8%</div><p>spoilage, down from 2.1%</p></div></div>' + PICTURE,
        '<h2>Where the losses came from</h2><div class="row stretch"><div class="card" style="flex:2"><h3>Door openings</h3><p>Most losses followed long loading stops at two depots, which now have a second dock door and a fixed stop limit.</p></div><div class="card"><h3>Power cuts</h3><p>Two events, both covered by backup units.</p></div></div>',
    ],
    [
        '<h1>Hiring plan for the next two quarters</h1>',
        '<h2>Headcount by team</h2><div class="split"><figure data-chart="bar" data-labels="Operations, Sales, Support, Data" data-values="12, 8, 6, 4" data-unit=""></figure><p>Operations carries half of the plan because the new depot opens in October.</p></div>',
        '<h2>Costs and timing</h2><table><tr><th>Team</th><th>Start</th><th>Cost</th></tr><tr><td>Operations</td><td>October</td><td>$480k</td></tr><tr><td>Sales</td><td>January</td><td>$320k</td></tr></table>',
    ],
]

VARIANT_STYLE = SEEDED_STYLE + """
.topbar { border-top: 8px solid var(--accent); padding: 28px; background: var(--surface); }
.clipper { height: 40px; overflow: hidden; }
.torn-number { width: 270px; font-size: var(--size-figure); line-height: 1; }
.torn-number .unit { font-size: 0.3em; margin-left: 14px; }
.icon-over { position: absolute; left: 100px; top: 306px; width: 90px; height: 90px; }
.low-column { position: absolute; left: 96px; top: 860px; width: 500px; margin: 0; }
"""

SEEDED_VARIANTS = [
    ("ONE_SIDED_ACCENT_BAR", f'{HEADING}<div><div class="topbar">{BODY}</div></div>'),
    ("ONE_SIDED_ACCENT_BAR", f'{HEADING}<div><div class="strip"><i class="bar"></i>{BODY}</div></div>'),
    ("CONTENT_OVERFLOW", f'{HEADING}<div><div class="clipper"><p>The logistics business closed the quarter above its plan in every region.</p><p>Costs fell in each of the four quarters while volume grew.</p></div></div>'),
    ("OUT_OF_FRAME", f'{HEADING}<p class="low-column">The logistics business closed the quarter above its plan in every region and beyond.</p>'),
    ("OUT_OF_FRAME", f'{HEADING}<svg class="icon-over" style="left:1540px" aria-hidden="true" width="90" height="90"></svg>{BODY}'),
    ("CONTENT_OVERLAP", f'{HEADING}<svg class="icon-over" aria-hidden="true" width="90" height="90"></svg><p class="stacked-a">The logistics business closed the quarter above its plan in every region.</p>'),
    ("BROKEN_WORD", f'{HEADING}<table style="width: 110px"><tr><td style="word-break: break-all">$19/month</td></tr></table>'),
    ("BROKEN_WORD", f'{HEADING}<p class="torn-number">8.4<span class="unit">%</span></p>'),
]
