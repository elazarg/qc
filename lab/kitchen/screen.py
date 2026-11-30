"""The kitchen: the desk's work in the words of cooking, in the place of everything below the top row.

    kitchen = Kitchen(desk, parent)     # the desk makes one, the first time the kitchen symbol is pressed
    kitchen.frame                       # what the desk shows in the place of its tiles, panel and ask line
    kitchen.shown() / kitchen.hidden()  # called as the desk puts it on and takes it off
    kitchen.draw()                      # on every change of the studio's state while it is on show
    kitchen.say(text, working)          # its own line at the bottom, for what the desk's status line says

A second way to the same studio, for thinking of a sound as a dish (`lab.kitchen.larder` lists its words). What
is on A and B, the phrase, the knobs and undo are the desk's own: whatever is done here is there on the desk, and
the other way round.

At the top, the two plates (A and B; the one chosen is the dish shown), and beside them tasting: the guitar, the
phrase once and round, and undo. Below, the dish: its three courses side by side, each ingredient a tile to
click, and its tastes (Shape knobs) under them. Beside the dish, a card: the cookbook, or the ingredient picked,
with its preparations and substitutes. At the bottom, the order line and the kitchen's own status line.
"""

import tkinter as tk

from lab.desk.hints import hint, named
from lab.desk.knob_track import KnobTrack
from lab.desk.theme import (ACCENT, DARK, DIM, FAULT, FONT, GLYPH, INK, LIVE, PAPER, RULE, SIDE, SOFT, SUBTLE, TILE,
                            block_glyph, icon_font, mix)
from lab.kitchen import larder
from lab.sound import knobs as knob_table
from lab.tools.common import flow, scrolled, wheel

CARD = 370              # the card's width, in pixels
TEXT = CARD - 40        # the width the card's sentences wrap at
ORDER = "What shall we cook?"
# Each course's symbol: the staples, a drop of something, a sprig of leaves. The cookbook is a book.
COURSE_GLYPHS = {"Base": "", "Seasoning": "", "Garnish": ""}
BOOK = ""
GAP = 10                # between the parts of the counter
TRACK = 170             # a taste's track, in pixels: two to a line fit the dish at the smallest window


def chip(parent, text, action, *, glyph=None, faded=False, lit=None, wrap=0):
    """A thing on the counter to click: an ingredient, a preparation, a substitute. `lit` is the colour of the
    one picked, which it is drawn in; `faded` an ingredient left out."""
    bg = mix(lit, TILE, .28) if lit else TILE
    found = tk.Frame(parent, bg=bg, cursor="hand2", padx=8, pady=5)
    parts = [found]
    if glyph:
        mark = tk.Label(found, text=glyph, font=icon_font(13), bg=bg, fg=lit or (DIM if faded else SUBTLE))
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
    tk.Label(head, text=text, bg=parent["bg"], fg=SOFT, font=(FONT, 9, "bold")).pack(side="left")
    return head


def settings_words(settings):
    return " · ".join(f"{name} {value:g}" if isinstance(value, (int, float)) else f"{name} {value}"
                      for name, value in settings.items())


def button(parent, text, action, *, glyph=False):
    return tk.Button(parent, text=text, command=action, relief="flat", borderwidth=0, padx=12, pady=5,
                     cursor="hand2", font=icon_font(13) if glyph else (FONT, 10, "bold"), bg=TILE, fg=INK,
                     activebackground=RULE, activeforeground=INK, highlightthickness=1, highlightbackground=RULE,
                     highlightcolor=RULE)


class Kitchen:
    def __init__(self, desk, parent):
        self.desk, self.studio = desk, desk.studio
        self.frame = tk.Frame(parent, bg=PAPER)
        self.on = False
        self.picked = None              # (side, row, column) of the ingredient whose card is open
        self.recipe = None              # the recipe opened in the cookbook, by its target
        self.every_substitute = False   # whether the card lists every substitute, or those that go with the dish
        self.dragging = False           # a taste is being turned: the dish is left as it is
        self.dish_key = self.card_key = None
        self.names = []                 # the ingredients' names on the dish, to wrap at their course's width
        self.courses = {}               # each course's panel on the dish, by course
        self.course_row = self.tastes_panel = None
        self.filling = None             # the job that works out the courses' height once the layout is idle
        self.build()
        # A job still waiting when the kitchen goes is cancelled with it.
        self.frame.bind("<Destroy>", lambda event: event.widget is self.frame and self.filling
                        and self.frame.after_cancel(self.filling), add="+")

    # ---- building ----

    def build(self):
        frame = self.frame
        top = tk.Frame(frame, bg=PAPER)
        top.pack(fill="x")
        self.plates = {}
        for side in ("a", "b"):
            plate = tk.Frame(top, bg=TILE, padx=12, pady=6, cursor="hand2", highlightthickness=2,
                             highlightbackground=RULE)
            plate.pack(side="left", padx=(0, 8))
            letter = tk.Label(plate, text=side.upper(), font=(FONT, 13, "bold"), fg=SIDE[side], bg=TILE)
            letter.pack(side="left")
            name = tk.Label(plate, font=(FONT, 10), fg=INK, bg=TILE, padx=8)
            name.pack(side="left")
            for part in (plate, letter, name):
                part.bind("<ButtonRelease-1>", lambda _, side=side: self.studio.select(side))
            self.plates[side] = (plate, letter, name)
        # Tasting, beside the plates it tastes: the guitar, the phrase once and round; then undo.
        self.undo = tk.Label(top, text=GLYPH["undo"], font=icon_font(14), bg=PAPER, fg=SOFT, cursor="hand2",
                             padx=8)
        self.undo.pack(side="right")
        self.undo.bind("<ButtonRelease-1>", lambda _: self.studio.undo())
        named(self.undo, self.studio.undo_words)
        self.transport = {}
        for mode, glyph, words in (("phrase", GLYPH["loop"], "Keep tasting the phrase"),
                                   ("once", GLYPH["once"], "Taste the phrase once"),
                                   ("guitar", GLYPH["heard"], None)):
            press = button(top, glyph, self.desk.mute_or_hear if mode == "guitar"
                           else lambda mode=mode: self.desk.toggle_play(mode), glyph=True)
            press.pack(side="right", padx=(0, 4 if mode != "phrase" else 12))
            named(press, (lambda: self.desk.unable("guitar") or ("Mute the guitar" if self.studio.live
                                                                  else "Hear the guitar through the dish"))
                  if mode == "guitar" else (lambda mode=mode, words=words: self.desk.unable(mode) or words))
            self.transport[mode] = press

        # From the bottom up, so that in a small window the dish gives way and these are never squeezed.
        self.line = tk.Label(frame, bg=PAPER, fg=INK, font=(FONT, 10), anchor="w", justify="left")
        self.line.pack(side="bottom", fill="x", pady=(6, 0))
        order = tk.Frame(frame, bg=DARK, highlightthickness=1, highlightbackground=RULE)
        order.pack(side="bottom", fill="x", pady=(GAP + 2, 0))
        self.order = tk.Entry(order, font=(FONT, 12), bg=DARK, fg=INK, relief="flat", insertbackground=INK)
        self.order.pack(side="left", fill="x", expand=True, ipady=8, padx=12)
        self.order.bind("<Return>", lambda _: self.place_order())
        self.order_words = tk.Label(order, text=ORDER, bg=DARK, fg=DIM, font=(FONT, 12), cursor="xterm")
        self.order_words.bind("<ButtonRelease-1>", lambda _: self.order.focus_set())
        self.show_order_words()

        counter = tk.Frame(frame, bg=PAPER)
        counter.pack(fill="both", expand=True, pady=(GAP + 2, 0))
        counter.columnconfigure(0, weight=1)
        counter.rowconfigure(0, weight=1)
        # The dish scrolls when it is taller than its place; the card, of one width, beside it.
        self.dish_holder = tk.Frame(counter, bg=PAPER)
        self.dish_holder.grid(row=0, column=0, sticky="nsew")
        self.dish_view, self.dish = scrolled(self.dish_holder)
        self.dish_view.pack(fill="both", expand=True)
        self.dish.bind("<Configure>", lambda event: self.wrap_names(event.width), add="+")
        self.card_place = tk.Frame(counter, bg=DARK, width=CARD, padx=14, pady=12)
        self.card_place.grid(row=0, column=1, sticky="ns", padx=(GAP // 2, 0))
        self.dish_holder.bind("<Configure>", lambda _: self.fill_height(), add="+")
        self.card_place.pack_propagate(False)

    # ---- coming and going ----

    def shown(self):
        self.on = True
        self.dish_key = self.card_key = None
        self.draw()

    def hidden(self):
        self.on = False

    def say(self, text, working=""):
        """The line at the bottom: what the desk is working on, if anything, then what its status line says."""
        fault = self.studio.state.status_kind == "fault" and text
        self.line.configure(text=f"{working}   {text}" if working and text else working or text,
                            fg=FAULT if fault else INK if text else DIM)

    def tick(self):
        self.show_order_words()

    # ---- drawing ----

    def draw(self):
        studio, state = self.studio, self.studio.state
        for side, (plate, letter, name) in self.plates.items():
            sound = studio.sound(side)
            chosen = state.side == side
            bg = mix(SIDE[side], DARK, .22) if chosen else TILE
            plate.configure(bg=bg, highlightbackground=SIDE[side] if chosen else RULE)
            letter.configure(bg=bg)
            name.configure(bg=bg, text="?" if state.blind and sound else sound.name if sound else "Empty",
                           fg=INK if sound else DIM)
        for mode, press in self.transport.items():
            if mode == "guitar":
                press.configure(text=GLYPH["heard"] if studio.live else GLYPH["muted"],
                                fg=DIM if self.desk.unable("guitar") else INK if studio.live else FAULT)
            else:
                press.configure(bg=mix(LIVE, TILE, .4) if state.mode == mode else TILE,
                                fg=DIM if self.desk.unable(mode) else INK)
        self.undo.configure(fg=SOFT if studio.history else DIM)
        sound = None if state.blind else studio.sound(state.side)
        if self.picked and (sound is None or self.picked[0] != state.side
                            or sound.chain.block(*self.picked[1:]) is None):
            self.picked, self.every_substitute = None, False
        key = (state.side, state.blind, sound and sound.id, sound and sound.chain.digest(),
               sound and tuple(sorted(sound.knobs.items())), self.picked)
        if key != self.dish_key and not self.dragging:
            self.dish_key = None            # until it is drawn whole
            self.draw_dish(sound)
            self.dish_key = key
        card = (state.side, sound and sound.id, self.picked, self.recipe, self.every_substitute)
        if card != self.card_key:
            self.card_key = None
            self.draw_card(sound)
            self.card_key = card

    def draw_dish(self, sound):
        """The dish: its three courses side by side, then its tastes."""
        for child in self.dish.winfo_children():
            child.destroy()
        self.names = []
        self.courses = {}
        if sound is None:
            empty = tk.Frame(self.dish, bg=PAPER)
            empty.pack(fill="x", pady=(60, 0))
            tk.Label(empty, text=GLYPH["kitchen"], font=icon_font(40), bg=PAPER, fg=RULE).pack()
            words = ("Hidden while you compare blind." if self.studio.state.blind
                     else "Order below, or cook something from the cookbook.")
            tk.Label(empty, text=words, bg=PAPER, fg=SUBTLE, font=(FONT, 10)).pack(pady=(8, 0))
            return
        side = self.studio.state.side
        # The courses take the height the tastes leave (`fill_height`); each has the same width.
        courses = self.course_row = tk.Frame(self.dish, bg=PAPER)
        courses.pack(fill="x")
        courses.columnconfigure((0, 1, 2), weight=1, uniform="course")
        for place, (course, ingredients) in enumerate(larder.plate(sound.chain).items()):
            panel = tk.Frame(courses, bg=DARK, padx=10, pady=10)
            panel.grid(row=0, column=place, sticky="nsew", padx=(0, GAP // 2))
            heading(panel, course, COURSE_GLYPHS[course]).pack(fill="x", pady=(0, 8))
            self.courses[course] = panel
            if not ingredients:
                # Nothing in this course: its symbol, faint, where its ingredients would be.
                tk.Label(panel, text=COURSE_GLYPHS[course], font=icon_font(26), bg=DARK, fg=RULE).pack(expand=True)
            for r, column, block in ingredients:
                found = chip(panel, block.name, lambda r=r, column=column: self.pick(r, column),
                             glyph=block_glyph(block), faded=block.bypass is True,
                             lit=SIDE[side] if self.picked == (side, r, column) else None)
                found.pack(fill="x", pady=(0, 4))
                named(found, larder.about(block.model)["real"] or block.name)
                self.names.append(found.words)
        tastes = larder.tastes(self.studio.available())
        self.tastes_panel = None
        if tastes:
            panel = self.tastes_panel = tk.Frame(self.dish, bg=DARK, padx=10, pady=10)
            panel.pack(fill="x", pady=(GAP, 0), padx=(0, GAP // 2))
            heading(panel, "Tastes", GLYPH["shape"]).pack(fill="x", pady=(0, 6))
            grid = tk.Frame(panel, bg=DARK)
            grid.pack(fill="x")
            grid.columnconfigure((0, 1), weight=1, uniform="taste")
            for index, (key, word) in enumerate(tastes):
                cell = tk.Frame(grid, bg=DARK)
                cell.grid(row=index // 2, column=index % 2, sticky="w", pady=3)
                tk.Label(cell, text=word, bg=DARK, fg=SOFT, font=(FONT, 9), width=9, anchor="w").pack(side="left")
                track = KnobTrack(cell, knob_table.KNOBS[key][1], sound.knobs.get(key, 0.), SIDE[side],
                                  pressed=lambda: setattr(self, "dragging", True),
                                  released=lambda value, key=key: self.turned(key, value), length=TRACK,
                                  figures=False)
                track.pack(side="left", padx=(4, 0))
                named(track, lambda track=track, key=key, word=word:
                      f"{word} {track.value:+.2f} · {knob_table.KNOBS[key][0]} on the desk")
        self.wrap_names(self.dish.winfo_width())
        self.fill_height()
        wheel(self.dish_view)

    def fill_height(self):
        """The courses stand as tall as the column leaves them beside the tastes, so the dish fills its place;
        when they hold more than that, the dish scrolls. Worked out once the layout is idle, not in the middle
        of it."""
        if self.filling is None:
            self.filling = self.frame.after_idle(self._fill_height)

    def _fill_height(self):
        self.filling = None
        courses = self.course_row
        if courses is None or not courses.winfo_exists():
            return
        tastes = self.tastes_panel.winfo_reqheight() + GAP if self.tastes_panel is not None else 0
        wanted = max(0, self.dish_holder.winfo_height() - tastes - 2)
        if int(courses.rowconfigure(0, "minsize")) != wanted:
            courses.rowconfigure(0, minsize=wanted)

    def wrap_names(self, width):
        """An ingredient's name goes on to a second line rather than past its course's edge."""
        wrap = max(70, (width - 2 * GAP) // 3 - 84)     # less the course's and the tile's margins and the symbol
        for name in self.names:
            if name.winfo_exists() and name.cget("wraplength") != wrap:
                name.configure(wraplength=wrap)

    def draw_card(self, sound):
        for child in self.card_place.winfo_children():
            child.destroy()
        view, card = scrolled(self.card_place)
        view.pack(fill="both", expand=True)
        block = sound.chain.block(*self.picked[1:]) if sound is not None and self.picked else None
        if block is None:
            self.cookbook(card)
        else:
            self.ingredient(card, sound, block)
        wheel(view)

    def ingredient(self, card, sound, block):
        """The card of the ingredient picked: what it is, ways to prepare it, and what could take its place."""
        side, row, column = self.picked
        course = larder.course(block)
        top = tk.Frame(card, bg=DARK)
        top.pack(fill="x")
        heading(top, course, COURSE_GLYPHS[course]).pack(side="left")
        back = tk.Label(top, text="‹ Cookbook", bg=DARK, fg=ACCENT, font=(FONT, 9), cursor="hand2")
        back.pack(side="right")
        back.bind("<ButtonRelease-1>", lambda _: self.pick(row, column))
        head = tk.Frame(card, bg=DARK)
        head.pack(fill="x", pady=(10, 0))
        tk.Label(head, text=block_glyph(block), font=icon_font(20), bg=DARK, fg=SIDE[side]).pack(side="left",
                                                                                              anchor="n")
        tk.Label(head, text=block.name, font=(FONT, 12, "bold"), bg=DARK, fg=INK, padx=10, anchor="w",
                 wraplength=TEXT - 70, justify="left").pack(side="left", fill="x", expand=True)
        known = larder.about(block.model)
        if known["careful"]:
            hint(head, known["careful"]).pack(side="right", anchor="n")
        for words, color in ((known["real"] if known["real"] != block.name else "", SUBTLE), (known["says"], SOFT)):
            if words:
                tk.Label(card, text=words, bg=DARK, fg=color, font=(FONT, 9), wraplength=TEXT, justify="left",
                         anchor="w").pack(fill="x", pady=(8, 0))
        if not isinstance(block.bypass, tuple):
            switch = chip(card, "Put it back in" if block.bypass else "Leave it out",
                          lambda: self.studio.switch_block(row, column))
            switch.pack(anchor="w", pady=(12, 0))
        ways = larder.preparations(block.model)
        if ways:
            heading(card, "Preparations").pack(fill="x", pady=(16, 6))
            holder = tk.Frame(card, bg=DARK)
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
            holder = tk.Frame(card, bg=DARK)
            holder.pack(fill="x")
            chips = []
            for model, why in shown:
                found = chip(holder, model.name, lambda model=model: self.studio.substitute(row, column, model.id))
                named(found, why or larder.about(model.id)["says"] or model.name)
                chips.append(found)
            flow(holder, chips, width=TEXT, gap=4)
            if fitting and len(others) > len(fitting):
                more = tk.Label(card, text="Fewer ‹" if self.every_substitute else f"All {len(others)} ›",
                                bg=DARK, fg=ACCENT, font=(FONT, 9), cursor="hand2")
                more.pack(anchor="w", pady=(8, 0))
                more.bind("<ButtonRelease-1>", lambda _: self.toggle_every_substitute())

    def cookbook(self, card):
        """The cookbook: documented sounds, one opened at a time, with what goes into it and an order for it."""
        heading(card, "Cookbook", BOOK).pack(fill="x", pady=(0, 10))
        for recipe in larder.cookbook():
            target = recipe["target"]
            opened = target == self.recipe
            entry = tk.Frame(card, bg=TILE if opened else DARK, padx=10, pady=7, cursor="hand2")
            entry.pack(fill="x", pady=(0, 2))
            title = tk.Label(entry, text=target, bg=entry["bg"], fg=INK if opened else SOFT, cursor="hand2",
                             font=(FONT, 10, "bold" if opened else "normal"), anchor="w", justify="left",
                             wraplength=TEXT - 20)
            title.pack(fill="x")
            also = " · ".join(str(alias) for alias in recipe.get("aliases", ())[:2])
            parts = [entry, title]
            if also and not opened:
                aliases = tk.Label(entry, text=also, bg=entry["bg"], fg=DIM, font=(FONT, 9), anchor="w",
                                   cursor="hand2", wraplength=TEXT - 20, justify="left")
                aliases.pack(fill="x")
                parts.append(aliases)
            for part in parts:
                part.bind("<ButtonRelease-1>", lambda _, target=target: self.open_recipe(target))
            if not opened:
                continue
            for step in recipe.get("chain", ()):
                line = tk.Frame(entry, bg=entry["bg"])
                line.pack(fill="x", pady=(8, 0))
                tk.Label(line, text=str(step.get("block") or ""), bg=entry["bg"], fg=SUBTLE, font=(FONT, 9),
                         anchor="w").pack(fill="x")
                choice = tk.Label(line, text=str(step.get("choice") or ""), bg=entry["bg"], fg=INK,
                                  font=(FONT, 9), anchor="w", justify="left", wraplength=TEXT - 20)
                choice.pack(fill="x")
                if step.get("why"):
                    named(choice, str(step["why"]))
                if step.get("settings"):
                    tk.Label(line, text=str(step["settings"]), bg=entry["bg"], fg=SOFT, font=(FONT, 9),
                             anchor="w", justify="left", wraplength=TEXT - 20).pack(fill="x")
            under = tk.Frame(entry, bg=entry["bg"])
            under.pack(fill="x", pady=(10, 2))
            cook = button(under, "Cook it", lambda target=target: self.studio.ask(target))
            cook.configure(fg=ACCENT)
            cook.pack(side="left")
            if recipe.get("documented_gear"):
                hint(under, str(recipe["documented_gear"])).pack(side="left", padx=(6, 0))

    # ---- what is done here ----

    def pick(self, row, column):
        """An ingredient on the dish was clicked: its card opens, or, clicked again, the cookbook is back."""
        place = (self.studio.state.side, row, column)
        self.picked = None if self.picked == place else place
        self.every_substitute = False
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

    def place_order(self):
        text = self.order.get()
        self.order.delete(0, "end")
        self.studio.ask(text)
        self.show_order_words()

    def show_order_words(self):
        """The words in the order line while nothing is typed in it."""
        empty = not self.order.get()
        if empty and not self.order_words.winfo_manager():
            self.order_words.place(x=13, rely=.5, anchor="w")
        elif not empty and self.order_words.winfo_manager():
            self.order_words.place_forget()
