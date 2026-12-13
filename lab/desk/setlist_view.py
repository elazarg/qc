"""The set open (`lab.desk.setlists`), drawn in tile A's place while the setlist symbol is on: the songs in order,
the sound for the one picked on the tile beside it.

    view = SetlistView(desk, parent)     # the desk makes one; `view.frame` is gridded in A's place
    view.draw()                          # on every change of the studio's state while it is on show

A song's line: its place, a mark of where it is (ideas on their way, ideas to choose from, a sound chosen, saved
on the unit; named on hover), the song and the sound chosen for it. Clicked, its sound is on the tile; dragged up
or down, it moves in the set; the check mark makes the sound on show the song's; the cross takes the song out.
Other sets are chips beside the name, and the plus starts a new one. Under the songs, the line a song is added in,
and Save the set to QC.
"""

import tkinter as tk

from lab.desk.hints import named
from lab.desk.theme import DARK, DIM, FAULT, FONT, GLYPH, INK, LIVE, RULE, SIDE, SOFT, SUBTLE, TILE, icon_font, mix
from lab.tools.common import scrolled, wheel

MARKS = {"waiting": ("◌", SUBTLE, "Ideas on their way"), "ideas": ("○", INK, "Three ideas to choose from"),
         "chosen": ("●", SIDE["b"], "A sound chosen"), "saved": ("●", LIVE, "Saved on the Quad Cortex"),
         "failed": ("!", FAULT, "Asking for ideas failed: click to ask again")}
ADD = "Add a song"
DRAG = 6            # pixels a press must move to be a drag rather than a click


class SetlistView:
    def __init__(self, desk, parent):
        self.desk, self.studio = desk, desk.studio
        self.sets = self.studio.sets
        self.frame = tk.Frame(parent, bg=DARK, padx=16, pady=13, highlightthickness=2, highlightbackground=RULE)
        self.key = None
        self.row_keys = []
        self.last_chosen = None
        self.stacked = False
        self.rows = []
        self.pressed = None             # (index, y) where a press on a song's line began

        head = tk.Frame(self.frame, bg=DARK)
        head.pack(fill="x")
        tk.Label(head, text=GLYPH["setlist"], font=icon_font(14), bg=DARK, fg=SUBTLE).pack(side="left", padx=(0, 8))
        # The plus and the other sets first, so that a long name gives way to them in a narrow window.
        self.new = tk.Label(head, text="+", font=(FONT, 14, "bold"), bg=DARK, fg=SOFT, cursor="hand2", padx=6)
        self.new.pack(side="right")
        self.new.bind("<ButtonRelease-1>", lambda _: self.sets.new_set())
        named(self.new, "A new set")
        self.others = tk.Frame(head, bg=DARK)
        self.others.pack(side="right")
        self.name = tk.Entry(head, font=(FONT, 14, "bold"), bg=DARK, fg=INK, relief="flat", insertbackground=INK,
                             width=1, highlightthickness=0)
        self.name.pack(side="left", fill="x", expand=True)
        self.name.bind("<Return>", lambda _: self.renamed())

        bottom = tk.Frame(self.frame, bg=DARK)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        self.save = tk.Button(bottom, text="Save the set to QC", command=self.sets.save_set, relief="flat",
                              borderwidth=0, padx=12, pady=5, cursor="hand2", font=(FONT, 10, "bold"), bg=TILE,
                              fg=INK, activebackground=RULE, activeforeground=INK, highlightthickness=1,
                              highlightbackground=RULE, disabledforeground=DIM)
        self.save.pack(side="right")
        named(self.save, self.save_words)
        self.level = tk.Button(bottom, text="Match levels", command=self.sets.match_levels, relief="flat",
                               borderwidth=0, padx=12, pady=5, cursor="hand2", font=(FONT, 10, "bold"), bg=TILE,
                               fg=INK, activebackground=RULE, activeforeground=INK, highlightthickness=1,
                               highlightbackground=RULE, disabledforeground=DIM)
        self.level.pack(side="right", padx=(0, 6))
        named(self.level, self.level_words)
        bottom.bind("<Configure>", self.fit_actions)
        adding = tk.Frame(self.frame, bg=mix(TILE, DARK, .5), highlightthickness=1, highlightbackground=RULE)
        adding.pack(side="bottom", fill="x", pady=(8, 0))
        self.add_line = tk.Entry(adding, font=(FONT, 10), bg=adding["bg"], fg=INK, relief="flat",
                                 insertbackground=INK, highlightthickness=0)
        self.add_line.pack(fill="x", ipady=6, padx=10)
        self.add_line.bind("<Return>", lambda _: self.added())
        self.add_words = tk.Label(adding, text=ADD, bg=adding["bg"], fg=DIM, font=(FONT, 10), cursor="xterm")
        self.add_words.bind("<ButtonRelease-1>", lambda _: self.add_line.focus_set())
        self.add_line.bind("<KeyRelease>", lambda _: self.show_add_words(), add="+")
        self.show_add_words()

        self.view, self.holder = scrolled(self.frame)
        self.view.pack(fill="both", expand=True, pady=(10, 0))
        self.holder.columnconfigure(0, weight=1)
        wheel(self.view)
        self.view.bind("<Configure>", lambda _: self.view.after_idle(self.show_chosen), add="+")

    def show_chosen(self):
        """Keep the chosen song in reach when the window narrows or the player moves through the set."""
        i = self.sets.chosen
        if i is None or i >= len(self.rows) or self.pressed is not None:
            return
        row = self.rows[i]
        top, height = self.view.canvasy(0), self.view.winfo_height()
        y, h = row.winfo_y(), row.winfo_height()
        if y < top or y + h > top + height:
            self.view.yview_moveto(y / max(1, self.holder.winfo_height()))

    def fit_actions(self, event):
        stacked = event.width < self.save.winfo_reqwidth() + self.level.winfo_reqwidth() + 6
        if stacked == self.stacked:
            return
        self.stacked = stacked
        self.save.pack_configure(side="bottom" if stacked else "right", fill="x" if stacked else "none")
        self.level.pack_configure(side="bottom" if stacked else "right", fill="x" if stacked else "none",
                                  padx=0 if stacked else (0, 6), pady=(0, 3) if stacked else 0)

    # ---- drawing ----

    def draw(self):
        sets, studio = self.sets, self.studio
        found = sets.current()
        on_show = studio.sound(studio.state.side)
        if self.pressed is not None:
            return
        rows = [(item["request"], item.get("round"), item.get("sound"), sets.status(item, i), sets.is_ready(item),
                 studio.store.revisions.get(item.get("sound")), sets.chosen == i,
                 on_show and on_show.id if sets.chosen == i else None)
                for i, item in enumerate(found["items"])]
        busy = sets.saving is not None or "set levels" in studio.doing
        matched = sets.matched()
        key = (found["name"], tuple(sets.names()), rows, busy, matched, studio.phrase is not None)
        if key == self.key:
            return
        self.key = key
        if self.name.get() != found["name"] and self.frame.focus_get() is not self.name:
            self.name.delete(0, "end")
            self.name.insert(0, found["name"])
        for child in self.others.winfo_children():
            child.destroy()
        for other in sets.names():
            if other == found["name"]:
                continue
            chip = tk.Label(self.others, text=other, bg=DARK, fg=SUBTLE, font=(FONT, 9), cursor="hand2", padx=6)
            chip.pack(side="left")
            chip.bind("<ButtonRelease-1>", lambda _, other=other: sets.open_set(other))
        while len(self.rows) > len(rows):
            self.rows.pop().destroy()
        for index, key in enumerate(rows):
            if index < len(self.rows):
                if self.row_keys[index] == key:
                    continue
                self.rows[index].destroy()
            row = self.line(index, found["items"][index], on_show)
            self.rows[index:index + 1] = [row]
            wheel(self.view, row)
        if sets.chosen != self.last_chosen:
            self.last_chosen = sets.chosen
            self.view.after_idle(self.show_chosen)
        self.row_keys = rows
        count = sum(bool(item.get("sound")) for item in found["items"])
        self.save.configure(state="normal" if count and not busy else "disabled")
        can_match = count >= 2 and studio.phrase is not None and not matched and not busy
        self.level.configure(state="normal" if can_match else "disabled")

    def line(self, index, item, on_show):
        sets = self.sets
        chosen = sets.chosen == index
        bg = mix(SIDE["b"], DARK, .14) if chosen else DARK
        row = tk.Frame(self.holder, bg=bg, cursor="hand2", padx=6, pady=5)
        row.grid(row=index, column=0, sticky="ew", pady=(0, 2))
        status = sets.status(item, index)
        number = tk.Label(row, text=str(index + 1), bg=bg, fg=SUBTLE, font=(FONT, 9), width=2, anchor="e")
        number.pack(side="left", anchor="n")
        glyph, color, said = MARKS[status]
        if status in ("chosen", "saved"):
            # Full once the sound is in the unit's cache (switching to it is a recall), dimmed until then.
            if sets.is_ready(item):
                said += "; ready on the unit, a recall away"
            else:
                color, said = mix(color, bg, .55), said + "; readied on the unit while the guitar rests"
        mark = tk.Label(row, text=glyph, bg=bg, fg=color, font=(FONT, 10), width=2)
        mark.pack(side="left", anchor="n")
        named(mark, said)
        words = tk.Frame(row, bg=bg)
        title = tk.Label(words, text=item["request"], bg=bg, fg=INK, font=(FONT, 10, "bold" if chosen else "normal"),
                         anchor="w", justify="left", wraplength=260)
        title.pack(fill="x")
        parts = [row, number, mark, words, title]
        sound = sets.sound_name(item)
        if sound:
            # The sound, and its parts as the footswitches will hold them.
            under = tk.Label(words, text=sound, bg=bg,
                             fg=SUBTLE, font=(FONT, 9), anchor="w", justify="left", wraplength=260)
            under.pack(fill="x")
            scenes = sets.parts(item)
            if scenes:
                named(under, " · ".join(scenes))
            parts.append(under)
        cross = tk.Label(row, text=GLYPH["not this"], bg=bg, fg=DIM, font=icon_font(10), cursor="hand2", padx=4)
        cross.pack(side="right", anchor="n")
        cross.bind("<ButtonRelease-1>", lambda _: sets.remove(index))
        named(cross, "Take it out of the set")
        if chosen and on_show is not None:
            used = item.get("sound") == on_show.id
            check = tk.Label(row, text=GLYPH["use"], bg=bg, fg=SIDE["b"] if used else SOFT, font=icon_font(11),
                             cursor="hand2", padx=4)
            check.pack(side="right", anchor="n")
            check.bind("<ButtonRelease-1>", lambda _: sets.use(index))
            named(check, "The sound for this song" if used else "Make the sound on show this song's")
        words.pack(side="left", fill="x", expand=True)

        def fit(event):
            title.configure(wraplength=max(1, event.width - 4))
            if sound:
                under.configure(wraplength=max(1, event.width - 4))

        words.bind("<Configure>", fit)
        for part in parts:
            part.bind("<ButtonPress-1>", lambda event, index=index: self.press(index, event))
            part.bind("<ButtonRelease-1>", lambda event, index=index: self.release(index, event))
        return row

    def level_words(self):
        found = self.sets.current()
        if self.sets.saving is not None:
            return "Saving the set…"
        if self.studio.phrase is None:
            return "Record or choose a phrase first"
        if "set levels" in self.studio.doing:
            return "Measuring the songs' levels…"
        if self.sets.matched():
            return f"The songs play at {found['levels']['lufs']:.0f} LUFS, matched"
        if sum(bool(item.get("sound")) for item in found["items"]) < 2:
            return "Choose sounds for two songs or more first"
        return ("Every song as loud as the others: each measured silently through the unit, then its own level "
                "set, the tone left alone")

    def save_words(self):
        if "set levels" in self.studio.doing:
            return "Measuring the songs’ levels…"
        if self.sets.saving is not None:
            return "Saving the set…"
        if not any(item.get("sound") for item in self.sets.current()["items"]):
            return "Choose a sound for a song first (✓ on its line)"
        return "Each song's sound to the Tone Lab setlist, in this order, numbered"

    # ---- what is done here ----

    def press(self, index, event):
        self.pressed = (index, event.y_root)

    def release(self, index, event):
        pressed, self.pressed = self.pressed, None
        if pressed is None or pressed[0] != index:
            return
        moved = event.y_root - pressed[1]
        if abs(moved) < DRAG or not self.rows:
            self.sets.pick(index)
            return
        # Dragged: the song goes where it was let go, among the lines.
        tops = [row.winfo_rooty() + row.winfo_height() / 2 for row in self.rows]
        to = sum(1 for top in tops if top < event.y_root)
        self.sets.move(index, to if to <= index else to - 1)

    def renamed(self):
        if not self.sets.rename(self.name.get()):
            self.name.delete(0, "end")
            self.name.insert(0, self.sets.current()["name"])

    def added(self):
        text = self.add_line.get()
        self.add_line.delete(0, "end")
        self.sets.add(text)
        self.show_add_words()

    def show_add_words(self):
        empty = not self.add_line.get()
        if empty and not self.add_words.winfo_manager():
            self.add_words.place(x=11, rely=.5, anchor="w")
        elif not empty and self.add_words.winfo_manager():
            self.add_words.place_forget()
