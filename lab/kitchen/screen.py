"""The kitchen: the desk's work in the words of cooking, in the place of everything below the top row.

    kitchen = Kitchen(desk, parent)     # the desk makes one, the first time the kitchen symbol is pressed
    kitchen.frame                       # what the desk shows in the place of its tiles, panel and ask line
    kitchen.shown() / kitchen.hidden()  # called as the desk puts it on and takes it off
    kitchen.draw()                      # on every change of the studio's state while it is on show
    kitchen.say(text, working)          # its own line at the bottom, for what the desk's status line says

A second way to the same studio, for thinking of a sound as a dish (`lab.kitchen.larder` lists its words). What
is on A and B, the phrase, the knobs and undo are the desk's own: whatever is done here is there on the desk, and
the other way round.

From the top: the two plates (A and B; the one chosen is the dish shown); the dish, its ingredients laid out by
course, and its tastes (Shape knobs) under them; beside it a card, which is the cookbook, or the ingredient picked
on the dish with its preparations and substitutes. At the bottom the guitar and the phrase's transport, the order
line and the kitchen's own status line.
"""

import tkinter as tk

from lab.desk.hints import hint, named
from lab.desk.knob_track import KnobTrack
from lab.desk.theme import (ACCENT, CHOSEN, DARK, DIM, FAULT, FONT, GLYPH, INK, LIVE, PAPER, RULE, SIDE, SOFT, SUBTLE,
                            TILE, block_glyph, icon_font, mix)
from lab.kitchen import larder
from lab.sound import knobs as knob_table
from lab.tools.common import flow, scrolled, wheel

CARD = 370              # the card's width, in pixels
ORDER = "What shall we cook?"
TEXT = CARD - 40        # the width the card's sentences wrap at


def chip(parent, text, action, *, chosen=False, glyph=None, faded=False):
    """Something on the kitchen's counter to click: an ingredient, a preparation, a substitute."""
    found = tk.Frame(parent, bg=CHOSEN if chosen else TILE, cursor="hand2", padx=8, pady=4)
    parts = [found]
    if glyph:
        mark = tk.Label(found, text=glyph, font=icon_font(13), bg=found["bg"], fg=DIM if faded else SOFT)
        mark.pack(side="left", padx=(0, 6))
        parts.append(mark)
    words = tk.Label(found, text=text, font=(FONT, 9, "bold" if chosen else "normal"), bg=found["bg"],
                     fg=DIM if faded else INK if chosen else SOFT)
    words.pack(side="left")
    parts.append(words)
    for part in parts:
        part.bind("<ButtonRelease-1>", lambda _: action())
    found.words = words
    return found


def heading(parent, text):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=SUBTLE, font=(FONT, 9, "bold"), anchor="w")


def settings_words(settings):
    return " · ".join(f"{name} {value:g}" if isinstance(value, (int, float)) else f"{name} {value}"
                      for name, value in settings.items())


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
        self.build()

    # ---- building ----

    def build(self):
        frame = self.frame
        top = tk.Frame(frame, bg=PAPER)
        top.pack(fill="x")
        self.plates = {}
        for side in ("a", "b"):
            plate = tk.Frame(top, bg=TILE, padx=10, pady=4, cursor="hand2", highlightthickness=2,
                             highlightbackground=RULE)
            plate.pack(side="left", padx=(0, 8))
            letter = tk.Label(plate, text=side.upper(), font=(FONT, 12, "bold"), fg=SIDE[side], bg=TILE)
            letter.pack(side="left")
            name = tk.Label(plate, font=(FONT, 10), fg=INK, bg=TILE, padx=8)
            name.pack(side="left")
            for part in (plate, letter, name):
                part.bind("<ButtonRelease-1>", lambda _, side=side: self.studio.select(side))
            self.plates[side] = (plate, letter, name)
        self.undo = tk.Label(top, text=GLYPH["undo"], font=icon_font(14), bg=PAPER, fg=SOFT, cursor="hand2", padx=6)
        self.undo.pack(side="right")
        self.undo.bind("<ButtonRelease-1>", lambda _: self.studio.undo())
        named(self.undo, self.studio.undo_words)

        # From the bottom up, so that in a small window the dish gives way and these are never squeezed.
        self.line = tk.Label(frame, bg=PAPER, fg=INK, font=(FONT, 10), anchor="w", justify="left")
        self.line.pack(side="bottom", fill="x", pady=(6, 0))
        order = tk.Frame(frame, bg=DARK, highlightthickness=1, highlightbackground=RULE)
        order.pack(side="bottom", fill="x")
        self.order = tk.Entry(order, font=(FONT, 12), bg=DARK, fg=INK, relief="flat", insertbackground=INK)
        self.order.pack(side="left", fill="x", expand=True, ipady=8, padx=12)
        self.order.bind("<Return>", lambda _: self.place_order())
        self.order_words = tk.Label(order, text=ORDER, bg=DARK, fg=DIM, font=(FONT, 12), cursor="xterm")
        self.order_words.bind("<ButtonRelease-1>", lambda _: self.order.focus_set())
        self.show_order_words()
        stove = tk.Frame(frame, bg=PAPER)
        stove.pack(side="bottom", fill="x", pady=(10, 8))
        self.transport = {}
        for mode, glyph, words in (("guitar", GLYPH["heard"], None),
                                   ("once", GLYPH["once"], "Taste the phrase once"),
                                   ("phrase", GLYPH["loop"], "Keep tasting the phrase")):
            press = tk.Button(stove, text=glyph, font=icon_font(13), relief="flat", borderwidth=0, padx=12, pady=5,
                              cursor="hand2", bg=TILE, fg=INK, activebackground=RULE, activeforeground=INK,
                              highlightthickness=1, highlightbackground=RULE,
                              command=self.desk.mute_or_hear if mode == "guitar"
                              else lambda mode=mode: self.desk.toggle_play(mode))
            press.pack(side="left", padx=(0, 4))
            named(press, (lambda: self.desk.unable("guitar") or ("Mute the guitar" if self.studio.live
                                                                  else "Hear the guitar through the dish"))
                  if mode == "guitar" else (lambda mode=mode, words=words: self.desk.unable(mode) or words))
            self.transport[mode] = press

        counter = tk.Frame(frame, bg=PAPER)
        counter.pack(fill="both", expand=True, pady=(12, 0))
        counter.columnconfigure(0, weight=1)
        counter.rowconfigure(0, weight=1)
        # The dish scrolls when it is taller than its place; the card, of one width, beside it.
        self.dish_holder = tk.Frame(counter, bg=PAPER)
        self.dish_holder.grid(row=0, column=0, sticky="nsew")
        self.courses = []               # each course's row on the dish, with its ingredients, to lay out again
        self.dish_holder.bind("<Configure>", lambda event: self.reflow(event.width), add="+")
        self.dish_view, self.dish = scrolled(self.dish_holder)
        self.dish_view.pack(fill="both", expand=True)
        self.card_place = tk.Frame(counter, bg=DARK, width=CARD, padx=12, pady=10)
        self.card_place.grid(row=0, column=1, sticky="ns", padx=(14, 0))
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
        """The dish: its ingredients by course, then its tastes."""
        for child in self.dish.winfo_children():
            child.destroy()
        self.courses = []
        if sound is None:
            words = "Hidden while you compare blind." if self.studio.state.blind else "Nothing on this plate yet."
            tk.Label(self.dish, text=words, bg=PAPER, fg=SUBTLE, font=(FONT, 10)).pack(anchor="w")
            return
        side = self.studio.state.side
        for course, ingredients in larder.plate(sound.chain).items():
            heading(self.dish, course).pack(fill="x", pady=(0, 4))
            row = tk.Frame(self.dish, bg=PAPER)
            row.pack(fill="x", pady=(0, 10))
            if not ingredients:
                tk.Label(row, text="—", bg=PAPER, fg=DIM, font=(FONT, 9)).pack(anchor="w")
                continue
            chips = [chip(row, block.name, lambda r=r, column=column: self.pick(r, column),
                          chosen=self.picked == (side, r, column), glyph=block_glyph(block),
                          faded=block.bypass is True)
                     for r, column, block in ingredients]
            self.courses.append((row, chips))
        self.reflow()
        available = self.studio.available()
        tastes = larder.tastes(available)
        if tastes:
            heading(self.dish, "Tastes").pack(fill="x", pady=(4, 4))
            for key, word in tastes:
                line = tk.Frame(self.dish, bg=PAPER)
                line.pack(fill="x")
                said = tk.Label(line, text=word, bg=PAPER, fg=SOFT, font=(FONT, 9), width=10, anchor="w")
                said.pack(side="left")
                named(said, f"{knob_table.KNOBS[key][0]} on the desk")
                KnobTrack(line, knob_table.KNOBS[key][1], sound.knobs.get(key, 0.), SIDE[side],
                          pressed=lambda: setattr(self, "dragging", True),
                          released=lambda value, key=key: self.turned(key, value)).pack(side="left", padx=(6, 0))
        wheel(self.dish_view)

    def reflow(self, width=None):
        """The ingredients of each course, as many to a line as the dish's column has room for now."""
        if width is None:
            self.dish_holder.update_idletasks()     # just put on show, the column has no width until it is laid out
            width = self.dish_holder.winfo_width()
        width = max(240, width - 24)
        for row, chips in self.courses:
            if row.winfo_exists():
                flow(row, chips, width=width, gap=4)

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
        _, row, column = self.picked
        head = tk.Frame(card, bg=DARK)
        head.pack(fill="x")
        tk.Label(head, text=block_glyph(block), font=icon_font(16), bg=DARK, fg=SIDE[self.picked[0]]).pack(side="left")
        tk.Label(head, text=block.name, font=(FONT, 11, "bold"), bg=DARK, fg=INK, padx=8,
                 wraplength=TEXT - 120, justify="left").pack(side="left")
        back = tk.Label(head, text="‹ Cookbook", bg=DARK, fg=ACCENT, font=(FONT, 9), cursor="hand2")
        back.pack(side="right")
        back.bind("<ButtonRelease-1>", lambda _: self.pick(row, column))
        known = larder.about(block.model)
        if known["careful"]:
            hint(head, known["careful"]).pack(side="right")
        for words, color in ((known["real"] if known["real"] != block.name else "", SUBTLE), (known["says"], SOFT)):
            if words:
                tk.Label(card, text=words, bg=DARK, fg=color, font=(FONT, 9), wraplength=TEXT, justify="left",
                         anchor="w").pack(fill="x", pady=(6, 0))
        if not isinstance(block.bypass, tuple):
            switch = chip(card, "Put it back in" if block.bypass else "Leave it out",
                          lambda: self.studio.switch_block(row, column))
            switch.pack(anchor="w", pady=(10, 0))
        ways = larder.preparations(block.model)
        if ways:
            heading(card, "Preparations").pack(fill="x", pady=(12, 4))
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
            heading(card, "Substitutes").pack(fill="x", pady=(12, 4))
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
                more.pack(anchor="w", pady=(6, 0))
                more.bind("<ButtonRelease-1>", lambda _: self.toggle_every_substitute())

    def cookbook(self, card):
        """The cookbook: documented sounds, one opened at a time, with what goes into it and an order for it."""
        head = tk.Frame(card, bg=DARK)
        head.pack(fill="x", pady=(0, 8))
        tk.Label(head, text=GLYPH["sounds"], font=icon_font(15), bg=DARK, fg=SOFT).pack(side="left")
        tk.Label(head, text="Cookbook", font=(FONT, 11, "bold"), bg=DARK, fg=INK, padx=8).pack(side="left")
        for recipe in larder.cookbook():
            target = recipe["target"]
            opened = target == self.recipe
            title = tk.Label(card, text=target, bg=CHOSEN if opened else DARK, fg=INK if opened else SOFT,
                             font=(FONT, 10, "bold" if opened else "normal"), anchor="w", justify="left",
                             wraplength=TEXT, cursor="hand2", padx=6, pady=4)
            title.pack(fill="x")
            title.bind("<ButtonRelease-1>", lambda _, target=target: self.open_recipe(target))
            if not opened:
                continue
            body = tk.Frame(card, bg=DARK, padx=6)
            body.pack(fill="x", pady=(2, 8))
            for step in recipe.get("chain", ()):
                line = tk.Frame(body, bg=DARK)
                line.pack(fill="x", pady=(4, 0))
                tk.Label(line, text=str(step.get("block") or ""), bg=DARK, fg=SUBTLE, font=(FONT, 9),
                         anchor="w").pack(fill="x")
                choice = tk.Label(line, text=str(step.get("choice") or ""), bg=DARK, fg=INK, font=(FONT, 9),
                                  anchor="w", justify="left", wraplength=TEXT - 20)
                choice.pack(fill="x")
                if step.get("why"):
                    named(choice, str(step["why"]))
                if step.get("settings"):
                    tk.Label(line, text=str(step["settings"]), bg=DARK, fg=SOFT, font=(FONT, 9), anchor="w",
                             justify="left", wraplength=TEXT - 20).pack(fill="x")
            under = tk.Frame(body, bg=DARK)
            under.pack(fill="x", pady=(8, 0))
            cook = chip(under, "Cook it", lambda target=target: self.studio.ask(target))
            cook.words.configure(fg=ACCENT, font=(FONT, 9, "bold"))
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
