from gi.repository import Gdk, Gtk


class OnScreenKeyboard:
    letters = ("1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm@._")
    symbols = ("1234567890", "@.+-_!?/\\:", ",;#&=$%*()", "[]{}<>|'\"~")
    commands = (
        ("Shift", "shift"), ("Symbols", "symbols"), ("Space", "space"),
        (".com", ".com"), ("Backspace", "BackSpace"), ("Done", "done"),
    )

    def __init__(self, input_device, close):
        self.input = input_device
        self.close = close
        self.win = Gtk.Window(type=Gtk.WindowType.POPUP, title="Living Room Keyboard")
        self.win.set_accept_focus(False)
        self.win.set_focus_on_map(False)
        self.win.set_type_hint(Gdk.WindowTypeHint.POPUP_MENU)
        self.win.set_name("tv-keyboard")
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.panel.set_border_width(16)
        self.win.add(self.panel)
        header = Gtk.Box(spacing=14)
        title = Gtk.Label(label="Keyboard", xalign=0)
        title.set_name("keyboard-title")
        help_text = Gtk.Label(label="Move with the stick or arrows  ·  ✕ or OK to type  ·  Circle or Back to close", xalign=1)
        help_text.set_name("keyboard-help")
        header.pack_start(title, False, False, 0)
        header.pack_end(help_text, False, False, 0)
        self.panel.pack_start(header, False, False, 0)
        self.grid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        self.panel.pack_start(self.grid, False, False, 0)
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.win.get_screen(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.row = self.column = 0
        self.shift = self.symbol_page = False
        self.buttons = []

    def show(self, rect):
        self.shift = self.symbol_page = False
        self.row = self.column = 0
        width = min(1760, int(rect.width * .84))
        font = max(16, width // 51)
        height = max(31, width // 26)
        self.css.load_from_data(f"""
            #tv-keyboard {{background:#17201d; border:2px solid #54644e;}}
            #tv-keyboard label {{color:#f6f6ef; font-family:Inter,sans-serif;}}
            #tv-keyboard #keyboard-title {{font-size:{font}px;font-weight:700;}}
            #tv-keyboard #keyboard-help {{font-size:{max(13,font * 2 // 3)}px;color:#cedccf;}}
            #tv-keyboard button {{
                background:#28342f; border:1px solid #526056; border-radius:9px;
                box-shadow:none; text-shadow:none; min-height:{height}px;
                padding:0 4px; font-size:{font}px; font-weight:600;
            }}
            #tv-keyboard button.selected {{background:#dff2a5;border-color:#f3ffca;}}
            #tv-keyboard button.selected label {{color:#17201d;}}
        """.encode())
        self.win.set_size_request(width, -1)
        self.build()
        self.panel.show_all()
        _, natural = self.panel.get_preferred_height()
        self.win.move(rect.x + (rect.width - width)//2,
                      rect.y + rect.height - natural - max(24, rect.height//30))
        self.win.show()

    def build(self):
        for child in self.grid.get_children():
            child.destroy()
        page = self.symbols if self.symbol_page else self.letters
        rows = [tuple((c.upper() if self.shift else c, c.upper() if self.shift else c) for c in chars)
                for chars in page]
        commands = tuple(("ABC" if action == "symbols" and self.symbol_page else label, action)
                         for label, action in self.commands)
        self.buttons = []
        for keys in (*rows, commands):
            row_widget = Gtk.Box(homogeneous=True, spacing=7)
            self.grid.pack_start(row_widget, False, False, 0)
            buttons = []
            for label, action in keys:
                button = Gtk.Button(label=label)
                button.set_can_focus(False)
                button.connect("clicked", self.clicked, action)
                row_widget.pack_start(button, True, True, 0)
                buttons.append((button, action))
            self.buttons.append(buttons)
        self.highlight()
        self.grid.show_all()

    def highlight(self):
        for index, row in enumerate(self.buttons):
            for column, (button, _) in enumerate(row):
                context = button.get_style_context()
                if (index, column) == (self.row, self.column):
                    context.add_class("selected")
                else:
                    context.remove_class("selected")

    def control(self, action):
        if action in ("back", "keyboard"):
            self.close()
        elif action == "select":
            self.enter(self.buttons[self.row][self.column][1])
        elif action in ("left", "right"):
            offset = -1 if action == "left" else 1
            self.column = max(0, min(len(self.buttons[self.row])-1, self.column + offset))
            self.highlight()
        elif action in ("up", "down"):
            old = self.row
            self.row = max(0, min(len(self.buttons)-1, old + (-1 if action == "up" else 1)))
            fraction = (self.column + .5) / len(self.buttons[old])
            self.column = int(fraction * len(self.buttons[self.row]))
            self.highlight()

    def clicked(self, _, action):
        if self.win.get_visible():
            self.enter(action)

    def enter(self, action):
        if action == "done":
            self.close()
        elif action == "shift":
            self.shift = not self.shift
            self.build()
        elif action == "symbols":
            self.symbol_page = not self.symbol_page
            self.shift = False
            self.build()
        elif action in ("space", "BackSpace"):
            self.input.key(action)
        else:
            caps_lock = Gdk.Keymap.get_for_display(self.win.get_display()).get_caps_lock_state()
            for char in action:
                self.input.character(char, caps_lock=caps_lock)
            if self.shift:
                self.shift = False
                self.build()
