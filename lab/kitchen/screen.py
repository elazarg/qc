"""The kitchen: the desk's work in the words of cooking, in the place of everything below the top row.

    kitchen = Kitchen(desk, parent)     # the desk makes one, the first time the kitchen symbol is pressed
    kitchen.frame                       # what the desk shows in the place of its tiles, panel and ask line
    kitchen.shown() / kitchen.hidden()  # called as the desk puts it on and takes it off
    kitchen.draw()                      # on every change of the studio's state while it is on show
    kitchen.say(text, working)          # its own line at the bottom, for what the desk's status line says

A second way to the same studio, for thinking of a sound as a dish (`lab.kitchen.larder` lists its words). What
is on A and B, the phrase, the knobs and undo are the desk's own: whatever is done here is there on the desk, and
the other way round.

The player is the chef; the kitchen and its sous-chef help, quietly, or when asked (docs/KITCHEN.md). It is
light, as a kitchen is: white counters on a warm white wall, under the desk's dark top row. At the top, the two
plates (A and B; the one chosen is the dish shown), and beside them tasting: the guitar, the phrase once and
round, and undo. Below, the dish on the line: the guitar, then each ingredient as a station in the chain's
order, a tile to click, showing what was measured of the dish as it leaves it (listened to quietly while the
unit is free, `lab.desk.stations`); under them its tastes (Shape knobs, three to a line) and what the chef finds
it too much of. Beside the dish, a card with three pages: the
ideas the sous-chef brought when asked (the round's designs), the cookbook (the player's own recipes, then
documented sounds) and this dish
written as a recipe, with the heart that keeps it; an ingredient picked on the line takes the card's place, with
what the dish is as it leaves it, its preparations and substitutes. At the bottom, the line where the sous-chef is asked for something, and the kitchen's own status line.
"""

import tkinter as tk

from lab.desk.hints import hint, named
from lab.desk.knob_track import KnobTrack
from lab.desk.theme import FONT, GLYPH, block_glyph, icon_font, mix
from lab.kitchen import larder
from lab.sound import knobs as knob_table
from lab.tools.common import flow, scrolled, wheel

# The kitchen's colours: a warm white wall, white counters with a thin edge, tiles of a slightly darker white,
# and dark warm ink. Every text colour is 4.5:1 or more on the wall and the counters.
WALL = "#f6f1e9"
COUNTER = "#ffffff"
EDGE = "#e3dacc"
TILE = "#f4eee5"
FAINT = "#d8cfc1"           # a course's symbol where it has nothing; the tastes' rails
INK = "#2a2522"
SOFT = "#4d4640"
SUBTLE = "#62594f"
DIM = "#73695f"
LINK = "#2c6a58"            # what is clicked to go somewhere, or to cook: a herb green
PLAYING = "#2f9a5c"
FAULT = "#b3261e"
SIDE = {"a": "#2f66d0", "b": "#c0601a"}

CARD = 370              # the card's width, in pixels
TEXT = CARD - 44        # the width the card's sentences wrap at
ASK = "Ask the sous-chef for a sound, a song or a change"
# Each course's symbol: the staples, a drop of something, a sprig of leaves. The cookbook is a book.
COURSE_GLYPHS = {"Base": "", "Seasoning": "", "Garnish": ""}
BOOK = ""
GAP = 10                # between the parts of the counter
TRACK = 96              # a taste's track, in pixels: three to a line fit the dish at the smallest window
ACROSS = 3              # tastes to a line
STATION = 118           # a station's width on the line, in pixels: four to a row at the smallest window
BARS = 40               # the height of a station's bars
PAGES = ("Ideas", "Cookbook", "This dish")


def counter(parent, **options):
    """A white counter with a thin edge: the panels of the kitchen."""
    return tk.Frame(parent, bg=COUNTER, highlightthickness=1, highlightbackground=EDGE, **options)


def chip(parent, text, action, *, glyph=None, faded=False, lit=None, wrap=0):
    """A thing on the counter to click: an ingredient, a preparation, a substitute. `lit` is the colour of the
    one picked, which it is drawn in; `faded` an ingredient left out."""
    bg = mix(lit, COUNTER, .14) if lit else TILE
    found = tk.Frame(parent, bg=bg, cursor="hand2", padx=8, pady=5, highlightthickness=1,
                     highlightbackground=lit or bg)
    parts = [found]
    if glyph:
        mark = tk.Label(found, text=glyph, font=icon_font(13), bg=bg, fg=lit or (FAINT if faded else SUBTLE))
        mark.pack(side="left", padx=(0, 8))
        parts.append(mark)
    words = tk.Label(found, text=text, font=(FONT, 9, "bold" if lit else "normal"), bg=bg, justify="left",
                     anchor="w", wraplength=wrap, fg=DIM if faded else INK if lit else SOFT)
    words.pack(side="left", fill="x", expand=True)
    parts.append(words)
    for part in parts:
        part.bind("<ButtonRelease-1>", lambda _: action())
    found.words = words
    return found


def heading(parent, text, glyph=None):
    """A part's name, with its symbol."""
    head = tk.Frame(parent, bg=parent["bg"])
    if glyph:
        tk.Label(head, text=glyph, font=icon_font(12), bg=parent["bg"], fg=SUBTLE).pack(side="left", padx=(0, 6))
    tk.Label(head, text=text, bg=parent["bg"], fg=INK, font=(FONT, 9, "bold")).pack(side="left")
    return head


def words(parent, text, *, color=SOFT, size=9, bold=False, wrap=TEXT):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, font=(FONT, size, "bold" if bold else "normal"),
                    anchor="w", justify="left", wraplength=wrap)


def settings_words(settings):
    return " · ".join(f"{name} {value:g}" if isinstance(value, (int, float)) else f"{name} {value}"
                      for name, value in settings.items())


def button(parent, text, action, *, glyph=False, color=INK):
    return tk.Button(parent, text=text, command=action, relief="flat", borderwidth=0, padx=12, pady=5,
                     cursor="hand2", font=icon_font(13) if glyph else (FONT, 10, "bold"), bg=COUNTER, fg=color,
                     activebackground=TILE, activeforeground=color, highlightthickness=1, highlightbackground=EDGE,
                     highlightcolor=EDGE)


def link(parent, text, action):
    found = tk.Label(parent, text=text, bg=parent["bg"], fg=LINK, font=(FONT, 9, "bold"), cursor="hand2")
    found.bind("<ButtonRelease-1>", lambda _: action())
    return found


class Kitchen:
    def __init__(self, desk, parent):
        self.desk, self.studio = desk, desk.studio
        self.frame = tk.Frame(parent, bg=WALL, padx=20, pady=12)
        self.on = False
        self.picked = None              # (side, row, column) of the ingredient whose card is open
        self.page = "Cookbook"          # the card's page while no ingredient is picked
        self.round_seen = None          # the round whose ideas were last opened: new ones open when they arrive
        self.recipe = None              # the recipe opened in the cookbook, by its target
        self.every_substitute = False   # whether the card lists every substitute, or those that go with the dish
        self.dragging = False           # a taste is being turned: the dish is left as it is
        self.dish_key = self.card_key = None
        self.stations = []              # the line's stations on the dish, the guitar first, as tiles
        self.line_row = self.line_panel = self.tastes_panel = None
        self.across = 0                 # stations to a row of the line, as last laid out
        self.complaint_chips = []       # what the dish can be sent back for, as chips
        self.tabs = {}                  # the card's pages, by name, while no ingredient is picked
        self.filling = None             # the job that works out the courses' height once the layout is idle
        self.build()
        # A job still waiting when the kitchen goes is cancelled with it.
        self.frame.bind("<Destroy>", lambda event: event.widget is self.frame and self.filling
                        and self.frame.after_cancel(self.filling), add="+")

    # ---- building ----

    def build(self):
        frame = self.frame
        top = tk.Frame(frame, bg=WALL)
        top.pack(fill="x")
        self.plates = {}
        for side in ("a", "b"):
            plate = tk.Frame(top, bg=COUNTER, padx=12, pady=6, cursor="hand2", highlightthickness=2,
                             highlightbackground=EDGE)
            plate.pack(side="left", padx=(0, 8))
            letter = tk.Label(plate, text=side.upper(), font=(FONT, 13, "bold"), fg=SIDE[side], bg=COUNTER)
            letter.pack(side="left")
            name = tk.Label(plate, font=(FONT, 10), fg=INK, bg=COUNTER, padx=8)
            name.pack(side="left")
            for part in (plate, letter, name):
                part.bind("<ButtonRelease-1>", lambda _, side=side: self.studio.select(side))
            self.plates[side] = (plate, letter, name)
        # Tasting, beside the plates it tastes: the guitar, the phrase once and round; then undo.
        self.undo = tk.Label(top, text=GLYPH["undo"], font=icon_font(14), bg=WALL, fg=SOFT, cursor="hand2",
                             padx=8)
        self.undo.pack(side="right")
        self.undo.bind("<ButtonRelease-1>", lambda _: self.studio.undo())
        named(self.undo, self.studio.undo_words)
        self.transport = {}
        for mode, glyph, said in (("phrase", GLYPH["loop"], "Keep tasting the phrase"),
                                  ("once", GLYPH["once"], "Taste the phrase once"),
                                  ("guitar", GLYPH["heard"], None)):
            press = button(top, glyph, self.desk.mute_or_hear if mode == "guitar"
                           else lambda mode=mode: self.desk.toggle_play(mode), glyph=True)
            press.pack(side="right", padx=(0, 4 if mode != "phrase" else 12))
            named(press, (lambda: self.desk.unable("guitar") or ("Mute the guitar" if self.studio.live
                                                                  else "Hear the guitar through the dish"))
                  if mode == "guitar" else (lambda mode=mode, said=said: self.desk.unable(mode) or said))
            self.transport[mode] = press

        # From the bottom up, so that in a small window the dish gives way and these are never squeezed.
        self.status = tk.Label(frame, bg=WALL, fg=INK, font=(FONT, 10), anchor="w", justify="left")
        self.status.pack(side="bottom", fill="x", pady=(6, 0))
        asking = counter(frame)
        asking.pack(side="bottom", fill="x", pady=(GAP + 2, 0))
        self.ask_line = tk.Entry(asking, font=(FONT, 12), bg=COUNTER, fg=INK, relief="flat", insertbackground=INK)
        self.ask_line.pack(side="left", fill="x", expand=True, ipady=8, padx=12)
        self.ask_line.bind("<Return>", lambda _: self.ask())
        self.ask_words = tk.Label(asking, text=ASK, bg=COUNTER, fg=DIM, font=(FONT, 12), cursor="xterm")
        self.ask_words.bind("<ButtonRelease-1>", lambda _: self.ask_line.focus_set())
        self.show_ask_words()

        middle = tk.Frame(frame, bg=WALL)
        middle.pack(fill="both", expand=True, pady=(GAP + 2, 0))
        middle.columnconfigure(0, weight=1)
        middle.rowconfigure(0, weight=1)
        # The dish scrolls when it is taller than its place; the card, of one width, beside it.
        self.dish_holder = tk.Frame(middle, bg=WALL)
        self.dish_holder.grid(row=0, column=0, sticky="nsew")
        self.dish_view, self.dish = scrolled(self.dish_holder, thumb=FAINT)
        self.dish_view.pack(fill="both", expand=True)
        self.card_place = counter(middle, width=CARD, padx=14, pady=12)
        self.card_place.grid(row=0, column=1, sticky="ns", padx=(GAP // 2, 0))
        self.card_place.pack_propagate(False)
        self.dish_holder.bind("<Configure>", lambda _: self.fill_height(), add="+")

    # ---- coming and going ----

    def shown(self):
        self.on = True
        self.dish_key = self.card_key = None
        self.draw()

    def hidden(self):
        self.on = False
        self.studio.ear.stations.walk = None     # the line is listened to only while it is on show

    def say(self, text, working=""):
        """The line at the bottom: what the desk is working on, if anything, then what its status line says."""
        fault = self.studio.state.status_kind == "fault" and text
        self.status.configure(text=f"{working}   {text}" if working and text else working or text,
                            fg=FAULT if fault else INK if text else DIM)

    def tick(self):
        self.show_ask_words()

    # ---- drawing ----

    def draw(self):
        studio, state = self.studio, self.studio.state
        for side, (plate, letter, name) in self.plates.items():
            sound = studio.sound(side)
            chosen = state.side == side
            bg = mix(SIDE[side], COUNTER, .1) if chosen else COUNTER
            plate.configure(bg=bg, highlightbackground=SIDE[side] if chosen else EDGE)
            letter.configure(bg=bg)
            name.configure(bg=bg, text="?" if state.blind and sound else sound.name if sound else "Empty",
                           fg=INK if sound else DIM)
        for mode, press in self.transport.items():
            if mode == "guitar":
                press.configure(text=GLYPH["heard"] if studio.live else GLYPH["muted"],
                                fg=FAINT if self.desk.unable("guitar") else INK if studio.live else FAULT)
            else:
                press.configure(bg=mix(PLAYING, COUNTER, .22) if state.mode == mode else COUNTER,
                                fg=FAINT if self.desk.unable(mode) else INK)
        self.undo.configure(fg=SOFT if studio.history else FAINT)
        # Ideas the chef asked for open when they arrive, once: they are what was waited for.
        if state.round and state.round != self.round_seen and not state.blind:
            self.round_seen, self.page, self.picked = state.round, "Ideas", None
        sound = None if state.blind else studio.sound(state.side)
        if self.picked and (sound is None or self.picked[0] != state.side
                            or sound.chain.block(*self.picked[1:]) is None):
            self.picked, self.every_substitute = None, False
        line = studio.ear.stations
        line.walk = state.side if self.on and sound is not None else None
        known = line.known(sound) if sound is not None else []
        heard = tuple(None if record is None else "failed" in record for record in known)
        key = (state.side, state.blind, sound and sound.id, sound and sound.chain.digest(),
               sound and tuple(sorted(sound.knobs.items())), self.picked, heard, line.listening, line.asked)
        if key != self.dish_key and not self.dragging:
            self.dish_key = None            # until it is drawn whole
            self.draw_dish(sound)
            self.dish_key = key
        card = (state.side, state.b, state.round, sound and sound.id, sound and tuple(sound.marks), self.picked,
                self.page, self.recipe, self.every_substitute, self.picked and (heard, line.listening, line.asked))
        if card != self.card_key:
            self.card_key = None
            self.draw_card(sound)
            self.card_key = card

    def draw_dish(self, sound):
        """The dish: its three courses side by side, then its tastes and what it can be sent back for."""
        for child in self.dish.winfo_children():
            child.destroy()
        self.stations, self.complaint_chips, self.across = [], [], 0
        self.line_row = self.line_panel = self.tastes_panel = None
        if sound is None:
            empty = tk.Frame(self.dish, bg=WALL)
            empty.pack(fill="x", pady=(60, 0))
            tk.Label(empty, text=GLYPH["kitchen"], font=icon_font(40), bg=WALL, fg=FAINT).pack()
            said = ("Hidden while you compare blind." if self.studio.state.blind
                    else "Ask the sous-chef below, or prep something from the cookbook.")
            tk.Label(empty, text=said, bg=WALL, fg=SUBTLE, font=(FONT, 10)).pack(pady=(8, 0))
            return
        side = self.studio.state.side
        self.draw_line(sound)
        available = self.studio.available()
        tastes = larder.tastes(available)
        complaints = larder.complaints(available)
        if tastes or complaints:
            panel = self.tastes_panel = counter(self.dish, padx=10, pady=10)
            panel.pack(fill="x", pady=(GAP, 0), padx=(0, GAP // 2))
        if tastes:
            heading(panel, "Tastes", GLYPH["shape"]).pack(fill="x", pady=(0, 6))
            grid = tk.Frame(panel, bg=COUNTER)
            grid.pack(fill="x")
            grid.columnconfigure(tuple(range(ACROSS)), weight=1, uniform="taste")
            for index, (key, word) in enumerate(tastes):
                cell = tk.Frame(grid, bg=COUNTER)
                cell.grid(row=index // ACROSS, column=index % ACROSS, sticky="w", pady=3, padx=(0, 12))
                tk.Label(cell, text=word, bg=COUNTER, fg=SOFT, font=(FONT, 9), width=8, anchor="w").pack(side="left")
                track = KnobTrack(cell, knob_table.KNOBS[key][1], sound.knobs.get(key, 0.), SIDE[side],
                                  pressed=lambda: setattr(self, "dragging", True),
                                  released=lambda value, key=key: self.turned(key, value), length=TRACK,
                                  figures=False, rail=FAINT, rest=DIM)
                track.pack(side="left", padx=(4, 0))
                named(track, lambda track=track, key=key, word=word:
                      f"{word} {track.value:+.2f} · {knob_table.KNOBS[key][0]} on the desk")
        if complaints:
            # What the chef tastes too much of, said with a click; the sous-chef's remedy follows, and said again,
            # the next one (`Studio.ask`).
            back = tk.Frame(panel, bg=COUNTER)
            back.pack(fill="x", pady=(10 if tastes else 0, 0))
            heading(back, "Too").pack(side="left", anchor="n", padx=(0, 8), pady=(5, 0))
            holder = tk.Frame(back, bg=COUNTER)
            holder.pack(side="left", fill="x", expand=True)
            self.complaint_chips = chips = [chip(holder, complaint, lambda remark=remark: self.studio.ask(remark))
                                            for complaint, remark in complaints]
            # As many to a line as the row has room for once it is laid out; then the courses fit what is left.
            holder.bind("<Configure>", lambda event, chips=chips: event.width > 1 and (
                flow(event.widget, chips, width=event.width, gap=4), self.fill_height()), add="+")
        self.fill_height()
        wheel(self.dish_view)

    def draw_line(self, sound):
        """The line: the guitar, then each ingredient as a station in the chain's order, as many to a row as fit
        (`lay_line`). Each station shows what was measured of the dish as it leaves it: the measures of
        `larder.MEASURES` as bars from where the guitar has them, with a tick where the dish came in, and under
        them the largest change the station made. A station not yet listened to has its bars empty."""
        studio = self.studio
        side, line = studio.state.side, studio.ear.stations
        known = line.known(sound)
        self.line_row = tk.Frame(self.dish, bg=WALL)
        self.line_row.pack(fill="x")
        self.line_row.columnconfigure(0, weight=1)
        panel = self.line_panel = counter(self.line_row, padx=10, pady=10)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, GAP // 2))
        self.line_holder = tk.Frame(panel, bg=COUNTER)
        self.line_holder.pack(fill="x", anchor="n")
        guitar = self.station(GLYPH["guitar"], studio.state.instrument or "Guitar", larder.GUITAR, None, None,
                              lambda: None, said=lambda: "The guitar, dry: the produce, as it comes in.")
        self.stations.append(guitar)
        before = larder.GUITAR
        for index, ((row, column, block), record) in enumerate(zip(sound.chain.blocks, known)):
            after = larder.leaving(record)
            if after is None and block.bypass is True and before is not None:
                after = before                       # left out: the dish leaves as it came
            self.stations.append(self.station(
                block_glyph(block), block.name, after, before, record,
                lambda row=row, column=column: self.pick(row, column), faded=block.bypass is True,
                lit=SIDE[side] if self.picked == (side, row, column) else None,
                busy=line.listening == (sound.id, index),
                said=lambda block=block, after=after, record=record: self.station_words(block, after, record)))
            before = after
        self.line_holder.bind("<Configure>", lambda event: self.lay_line(event.width), add="+")

    def station(self, glyph, name, after, before, record, action, *, faded=False, lit=None, busy=False, said=None):
        """One station on the line: its symbol and name, the bars of the dish as it leaves it, and its change."""
        side = self.studio.state.side
        bg = mix(lit, COUNTER, .14) if lit else TILE
        edge = PLAYING if busy else lit or bg
        found = tk.Frame(self.line_holder, bg=bg, cursor="hand2", padx=8, pady=6, highlightthickness=1,
                         highlightbackground=edge)
        top = tk.Frame(found, bg=bg)
        top.pack(fill="x")
        mark = tk.Label(top, text=glyph, font=icon_font(13), bg=bg, fg=lit or (FAINT if faded else SUBTLE))
        mark.pack(side="left")
        title = tk.Label(found, text=name, font=(FONT, 9, "bold" if lit else "normal"), bg=bg, anchor="nw",
                         justify="left", wraplength=STATION - 16, height=2, fg=DIM if faded else INK if lit else SOFT)
        title.pack(fill="x", pady=(4, 2))
        bars = tk.Canvas(found, width=STATION - 16, height=BARS, bg=bg, highlightthickness=0)
        bars.pack()
        self.draw_bars(bars, after, before, SIDE[side])
        change = larder.changed(before, after) if record is not None and before is not None else []
        shown = f"{change[0][0]} {larder.figure(change[0][0], change[0][1])}" if change else ""
        note = tk.Label(found, text=shown, font=(FONT, 8), bg=bg, fg=SUBTLE, anchor="w", justify="left",
                        wraplength=STATION - 16, height=2)
        note.pack(fill="x", pady=(2, 0))
        for part in (found, top, mark, title, bars, note):
            part.bind("<ButtonRelease-1>", lambda _: action())
        if said is not None:
            named(found, said)
        found.title, found.note, found.bars = title, note, bars
        return found

    @staticmethod
    def draw_bars(canvas, after, before, color):
        """The measures as bars, each from where the guitar has it to where the dish has it as it leaves; a tick
        where it came in. Only the guitar's marks when nothing is known."""
        width, height = STATION - 16, BARS
        step = width / len(larder.MEASURES)
        for place, (name, _, _, plain, (low, high), _) in enumerate(larder.MEASURES):
            left, right = place * step + 3, (place + 1) * step - 3

            def y(value, low=low, high=high):
                share = (min(max(value, low), high) - low) / (high - low)
                return round(height - 1 - share * (height - 3))

            canvas.create_rectangle(left, 1, right, height - 1, fill=COUNTER, outline="")      # the gauge
            canvas.create_line(left, y(plain), right, y(plain), fill=FAINT)
            value = (after or {}).get(name)
            if value is not None:
                top, bottom = sorted((y(plain), y(value)))
                canvas.create_rectangle(left, top, right, max(bottom, top + 2), fill=mix(color, COUNTER, .3),
                                        outline="")
            came = (before or {}).get(name) if after is not None else None
            if came is not None and value is not None and abs(y(came) - y(value)) > 1:
                canvas.create_line(left - 2, y(came), right + 2, y(came), fill=SUBTLE)

    def station_words(self, block, after, record):
        """What a station says on hover: the gear it models, then what was measured as the dish leaves it."""
        real = larder.about(block.model)["real"] or block.name
        course = larder.course(block)
        if record is not None and "failed" in record:
            return f"{real} · {course}\nCould not be listened to: {record['failed']}"
        if after is None:
            return f"{real} · {course}\nNot listened to yet: it is, quietly, while the unit is free."
        measured = " · ".join(f"{name} {larder.figure(name, value)}" for name, value in after.items()
                              if value is not None)
        return f"{real} · {course}\nAs it leaves: {measured}"

    def lay_line(self, width):
        """As many stations to a row as the line's width holds, each the same width, in the chain's order."""
        across = max(1, (width + GAP // 2) // (STATION + GAP // 2))
        if across == self.across or not self.stations:
            return
        self.across = across
        for index, found in enumerate(self.stations):
            found.grid(row=index // across, column=index % across, sticky="nsew",
                       padx=(0, GAP // 2), pady=(0, GAP // 2))
        for column in range(across):
            self.line_holder.columnconfigure(column, minsize=STATION)
        self.fill_height()

    def fill_height(self):
        """The line stands as tall as the column leaves it beside the tastes, so the dish fills its place; when
        it holds more than that, the dish scrolls. Worked out once the layout is idle, not in the middle of it."""
        if self.filling is None:
            self.filling = self.frame.after_idle(self._fill_height)

    def _fill_height(self):
        self.filling = None
        row = self.line_row
        if row is None or not row.winfo_exists():
            return
        tastes = self.tastes_panel.winfo_reqheight() + GAP if self.tastes_panel is not None else 0
        wanted = max(0, self.dish_holder.winfo_height() - tastes - 2)
        if int(row.rowconfigure(0, "minsize")) != wanted:
            row.rowconfigure(0, minsize=wanted)

    # ---- the card ----

    def draw_card(self, sound):
        for child in self.card_place.winfo_children():
            child.destroy()
        block = sound.chain.block(*self.picked[1:]) if sound is not None and self.picked else None
        if block is None:
            tabs = tk.Frame(self.card_place, bg=COUNTER)
            tabs.pack(fill="x", pady=(0, 10))
            self.tabs = {}
            for page in PAGES:
                chosen = page == self.page
                tab = tk.Frame(tabs, bg=COUNTER, cursor="hand2")
                tab.pack(side="left", padx=(0, 14))
                said = tk.Label(tab, text=page, bg=COUNTER, fg=INK if chosen else DIM, cursor="hand2",
                                font=(FONT, 10, "bold" if chosen else "normal"))
                said.pack()
                tk.Frame(tab, bg=LINK if chosen else COUNTER, height=2).pack(fill="x", pady=(3, 0))
                for part in (tab, said):
                    part.bind("<ButtonRelease-1>", lambda _, page=page: self.open_page(page))
                self.tabs[page] = said
        view, card = scrolled(self.card_place, thumb=FAINT)
        view.pack(fill="both", expand=True)
        if block is not None:
            self.ingredient(card, sound, block)
        elif self.page == "Ideas":
            self.ideas(card)
        elif self.page == "This dish":
            self.this_dish(card, sound)
        else:
            self.cookbook(card)
        wheel(view)

    def ingredient(self, card, sound, block):
        """The card of the ingredient picked: what it is, ways to prepare it, and what could take its place."""
        side, row, column = self.picked
        course = larder.course(block)
        top = tk.Frame(card, bg=COUNTER)
        top.pack(fill="x")
        heading(top, course, COURSE_GLYPHS[course]).pack(side="left")
        link(top, f"‹ {self.page}", lambda: self.pick(row, column)).pack(side="right")
        head = tk.Frame(card, bg=COUNTER)
        head.pack(fill="x", pady=(10, 0))
        tk.Label(head, text=block_glyph(block), font=icon_font(20), bg=COUNTER, fg=SIDE[side]).pack(side="left",
                                                                                                  anchor="n")
        words(head, block.name, color=INK, size=12, bold=True, wrap=TEXT - 70).pack(side="left", fill="x",
                                                                                     expand=True, padx=10)
        known = larder.about(block.model)
        if known["careful"]:
            hint(head, known["careful"], color=DIM).pack(side="right", anchor="n")
        for said, color in ((known["real"] if known["real"] != block.name else "", SUBTLE), (known["says"], SOFT)):
            if said:
                words(card, said, color=color).pack(fill="x", pady=(8, 0))
        if not isinstance(block.bypass, tuple):
            switch = chip(card, "Put it back in" if block.bypass else "Leave it out",
                          lambda: self.studio.switch_block(row, column))
            switch.pack(anchor="w", pady=(12, 0))
        self.leaves(card, sound, row, column)
        ways = larder.preparations(block.model)
        if ways:
            heading(card, "Preparations").pack(fill="x", pady=(16, 6))
            holder = tk.Frame(card, bg=COUNTER)
            holder.pack(fill="x")
            chips = []
            for name, settings in ways:
                found = chip(holder, name, lambda name=name, settings=settings:
                             self.studio.set_block(row, column, settings, name))
                named(found, settings_words(settings))
                chips.append(found)
            flow(holder, chips, width=TEXT, gap=4)
        others = larder.substitutes(block, sound.chain)
        if others:
            heading(card, "Substitutes").pack(fill="x", pady=(16, 6))
            fitting = [pair for pair in others if pair[1]]
            shown = others if self.every_substitute or not fitting else fitting
            holder = tk.Frame(card, bg=COUNTER)
            holder.pack(fill="x")
            chips = []
            for model, why in shown:
                found = chip(holder, model.name, lambda model=model: self.studio.substitute(row, column, model.id))
                named(found, why or larder.about(model.id)["says"] or model.name)
                chips.append(found)
            flow(holder, chips, width=TEXT, gap=4)
            if fitting and len(others) > len(fitting):
                link(card, "Fewer ‹" if self.every_substitute else f"All {len(others)} ›",
                     self.toggle_every_substitute).pack(anchor="w", pady=(8, 0))

    def leaves(self, card, sound, row, column):
        """What was measured of the dish as it leaves the ingredient's station, each measure with what the station
        changed of it; or that it has not been listened to yet, with a way to have it listened to now."""
        line = self.studio.ear.stations
        index = [(r, c) for r, c, _ in sound.chain.blocks].index((row, column))
        known = line.known(sound)
        heading(card, "As it leaves").pack(fill="x", pady=(16, 6))
        record = known[index]
        after = larder.leaving(record)
        if after is None:
            if line.listening == (sound.id, index):
                said = "Listening, silently…"
            elif record is not None:
                said = f"Could not be listened to: {record['failed']}"
            elif line.asked == (sound.id, index):
                said = "Listened to as soon as nothing plays."
            else:
                said = None
            if said:
                words(card, said, color=SUBTLE).pack(fill="x")
            else:
                link(card, "Listen now ›", lambda: (line.ask(sound, index), self.draw())).pack(anchor="w")
            return
        before = larder.GUITAR if index == 0 else larder.leaving(known[index - 1])
        table = tk.Frame(card, bg=COUNTER)
        table.pack(fill="x")
        table.columnconfigure(0, minsize=120)
        for place, (name, value) in enumerate((name, value) for name, value in after.items() if value is not None):
            tk.Label(table, text=name, bg=COUNTER, fg=SUBTLE, font=(FONT, 9), anchor="w").grid(
                row=place, column=0, sticky="w")
            tk.Label(table, text=larder.figure(name, value), bg=COUNTER, fg=INK, font=(FONT, 9), anchor="e").grid(
                row=place, column=1, sticky="e")
            came = (before or {}).get(name)
            moved = dict(larder.changed(before, after)).get(name) if came is not None else None
            tk.Label(table, text=f"{larder.figure(name, moved)} here" if moved is not None else "", bg=COUNTER,
                     fg=SIDE[self.studio.state.side], font=(FONT, 9), anchor="w").grid(
                row=place, column=2, sticky="w", padx=(12, 0))

    def entry(self, card, title, below, action, *, opened=False, lit=None):
        """One thing listed on a card's page: its name, a line under it, and what a click on it does."""
        found = tk.Frame(card, bg=mix(lit, COUNTER, .1) if lit else TILE if opened else COUNTER, padx=10, pady=7,
                         cursor="hand2")
        found.pack(fill="x", pady=(0, 2))
        parts = [words(found, title, color=INK if opened or lit else SOFT, size=10, bold=opened or bool(lit),
                       wrap=TEXT - 20)]
        if below:
            parts.append(words(found, below, color=DIM, wrap=TEXT - 20))
        for part in parts:
            part.pack(fill="x")
            part.configure(cursor="hand2")
        for part in (found, *parts):
            part.bind("<ButtonRelease-1>", lambda _: action())
        return found

    def ideas(self, card):
        """What the sous-chef brought for what the chef asked: the round's three designs, each put on B by a click,
        and three more on request."""
        studio = self.studio
        found = studio.round()
        if not found:
            words(card, "Ask the sous-chef for something, and three ideas come here.", color=SUBTLE).pack(fill="x")
            return
        if found.get("request"):
            words(card, f"For “{found['request']}”", color=SUBTLE).pack(fill="x", pady=(0, 8))
        for place, candidate in enumerate(found["candidates"]):
            sound = studio.store.sound(candidate["sound"])
            self.entry(card, f"{place + 1}   {sound.name}", str(candidate.get("differs") or ""),
                       lambda place=place: studio.step(place),
                       lit=SIDE["b"] if candidate["sound"] == studio.state.b else None)
        under = tk.Frame(card, bg=COUNTER)
        under.pack(fill="x", pady=(8, 0))
        if found.get("previous"):
            link(under, "‹ Earlier", studio.round_back).pack(side="left")
        link(under, "Next three ›" if found.get("next") else "Three more ›", studio.round_forward).pack(side="right")

    def cookbook(self, card):
        """The cookbook: the player's own recipes (the sounds kept), then documented sounds, one opened at a time
        with what goes into it and Prep it."""
        studio = self.studio
        kept = larder.yours(studio.store)
        if kept:
            heading(card, "Your recipes", GLYPH["kept"]).pack(fill="x", pady=(0, 6))
            for sound in kept:
                self.entry(card, sound.name, str(sound.origin.get("request") or ""),
                           lambda sound=sound: studio.put(studio.state.side, sound))
        heading(card, "From the book", BOOK).pack(fill="x", pady=(12 if kept else 0, 6))
        for recipe in larder.cookbook():
            target = recipe["target"]
            opened = target == self.recipe
            also = " · ".join(str(alias) for alias in recipe.get("aliases", ())[:2])
            entry = self.entry(card, target, "" if opened else also, lambda target=target: self.open_recipe(target),
                               opened=opened)
            if not opened:
                continue
            for step in recipe.get("chain", ()):
                line = tk.Frame(entry, bg=entry["bg"])
                line.pack(fill="x", pady=(8, 0))
                words(line, str(step.get("block") or ""), color=SUBTLE, wrap=TEXT - 20).pack(fill="x")
                choice = words(line, str(step.get("choice") or ""), color=INK, wrap=TEXT - 20)
                choice.pack(fill="x")
                if step.get("why"):
                    named(choice, str(step["why"]))
                if step.get("settings"):
                    words(line, str(step["settings"]), wrap=TEXT - 20).pack(fill="x")
            under = tk.Frame(entry, bg=entry["bg"])
            under.pack(fill="x", pady=(10, 2))
            button(under, "Prep it", lambda target=target: studio.ask(target), color=LINK).pack(side="left")
            if recipe.get("documented_gear"):
                hint(under, str(recipe["documented_gear"]), color=DIM).pack(side="left", padx=(6, 0))

    def this_dish(self, card, sound):
        """The dish written as a recipe: what was asked for, its method in the chain's order with the amounts
        stated, the tastes it was seasoned to; and the heart that keeps it among the player's recipes."""
        if sound is None:
            words(card, "Nothing on this plate yet.", color=SUBTLE).pack(fill="x")
            return
        words(card, sound.name, color=INK, size=12, bold=True).pack(fill="x")
        request = sound.origin.get("request")
        if request:
            words(card, f"Asked for “{request}”", color=DIM).pack(fill="x", pady=(2, 0))
        kept = "keeper" in sound.marks
        keep = chip(card, "Kept in your recipes" if kept else "Keep in your recipes",
                    lambda: self.studio.mark("keeper"), glyph=GLYPH["kept" if kept else "keep"],
                    lit=SIDE[self.studio.state.side] if kept else None)
        keep.pack(anchor="w", pady=(10, 0))
        method, seasoned = larder.written(sound)
        heading(card, "Method").pack(fill="x", pady=(16, 6))
        for number, (block, amounts, left_out) in enumerate(method, 1):
            line = tk.Frame(card, bg=COUNTER)
            line.pack(fill="x", pady=(0, 6))
            tk.Label(line, text=str(number), bg=COUNTER, fg=DIM, font=(FONT, 9, "bold"), width=2,
                     anchor="ne").pack(side="left", anchor="n")
            tk.Label(line, text=block_glyph(block), bg=COUNTER, fg=FAINT if left_out else SUBTLE,
                     font=icon_font(12)).pack(side="left", anchor="n", padx=(4, 6))
            text = tk.Frame(line, bg=COUNTER)
            text.pack(side="left", fill="x", expand=True)
            words(text, block.name + ("  (left out)" if left_out else ""), color=DIM if left_out else INK,
                  wrap=TEXT - 60).pack(fill="x")
            if amounts:
                words(text, amounts, color=SUBTLE, wrap=TEXT - 60).pack(fill="x")
        if seasoned:
            heading(card, "Seasoned").pack(fill="x", pady=(10, 6))
            words(card, " · ".join(f"{taste} {value:+.2f}" for taste, value in seasoned)).pack(fill="x")

    # ---- what is done here ----

    def pick(self, row, column):
        """An ingredient on the dish was clicked: its card opens, or, clicked again, the card's page is back."""
        place = (self.studio.state.side, row, column)
        self.picked = None if self.picked == place else place
        self.every_substitute = False
        self.draw()

    def open_page(self, page):
        self.page = page
        self.draw()

    def open_recipe(self, target):
        self.recipe = None if self.recipe == target else target
        self.draw()

    def toggle_every_substitute(self):
        self.every_substitute = not self.every_substitute
        self.draw()

    def turned(self, key, value):
        self.dragging = False
        sound = self.studio.sound(self.studio.state.side)
        if sound is not None:
            self.studio.turn({**sound.knobs, key: value})

    def ask(self):
        """What was typed goes to the sous-chef, as the desk's ask line sends it."""
        text = self.ask_line.get()
        self.ask_line.delete(0, "end")
        self.studio.ask(text)
        self.show_ask_words()

    def show_ask_words(self):
        """The words in the asking line while nothing is typed in it."""
        empty = not self.ask_line.get()
        if empty and not self.ask_words.winfo_manager():
            self.ask_words.place(x=13, rely=.5, anchor="w")
        elif not empty and self.ask_words.winfo_manager():
            self.ask_words.place_forget()
