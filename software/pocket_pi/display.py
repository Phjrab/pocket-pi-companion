"""Resizable desktop/HDMI frontend. Does not choose or modify the OS session."""
from dataclasses import dataclass
import time
from PIL import Image


@dataclass(frozen=True)
class Viewport:
    x: int
    y: int
    width: int
    height: int

    @classmethod
    def fit(cls, width, height):
        scale = min(max(1, width) / 320, max(1, height) / 240)
        w, h = max(1, int(320 * scale)), max(1, int(240 * scale))
        return cls((width-w)//2, (height-h)//2, w, h)

    def point(self, x, y, clamp=False):
        if not clamp and not (self.x <= x < self.x+self.width and self.y <= y < self.y+self.height):
            return None
        return (max(0, min(319, int((x-self.x)*320/self.width))),
                max(0, min(239, int((y-self.y)*240/self.height))))


class TkDisplay:
    def __init__(self, app, fullscreen=False, size=(640, 480), title='Pocket Pi Companion'):
        import tkinter as tk
        from PIL import ImageTk
        self.app = app
        self.root = tk.Tk()
        try:
            self.photo_factory = ImageTk.PhotoImage
            self.root.title(title)
            self.root.geometry(f'{size[0]}x{size[1]}')
            self.root.minsize(320, 240)
            self.root.attributes('-fullscreen', fullscreen)
            self.canvas = tk.Canvas(self.root, background='black', highlightthickness=0)
            self.canvas.pack(fill='both', expand=True)
            self.image_id = self.canvas.create_image(0, 0, anchor='nw')
            self.viewport = Viewport.fit(*size)
            self.dragging = False
            self.closed = False
            self.after_id = None
            self.error = None
            self.touch_ui = None
            self.chat_dialog = None
            self.ai_settings_dialog = None
            self.start = time.monotonic()
            for key, event in (('<space>', 'listen'), ('<Tab>', 'next'), ('m', 'menu'),
                               ('f', 'favorite'), ('c', 'clean')):
                self.root.bind(key, lambda e, name=event: self.shortcut(lambda: self.app.event(name), e))
            self.root.bind('<Escape>', self.escape)
            self.root.bind('<F11>', self.toggle_fullscreen)
            self.root.bind('<Control-q>', lambda e: self.close())
            self.root.bind('<Return>', lambda e: self.shortcut(self.text_request, e))
            self.root.bind('<Shift-Return>', lambda e: self.shortcut(self.animation_request, e))
            for key, event, value in (('t', 'tilt', 40), ('d', 'light', 2), ('l', 'light', 100)):
                self.root.bind(key, lambda e, name=event, val=value: self.shortcut(lambda: self.app.event(name, val), e))
            self.canvas.bind('<ButtonPress-1>', lambda e: self.pointer('pointer_down', e))
            self.canvas.bind('<B1-Motion>', lambda e: self.pointer('pointer_move', e))
            self.canvas.bind('<ButtonRelease-1>', lambda e: self.pointer('pointer_up', e))
            self.root.protocol('WM_DELETE_WINDOW', self.close)
            self.root.report_callback_exception = self.callback_error
            self.app.display_actions = {'windowed': self.windowed, 'quit_app': self.close}
            self.app.display_actions['ai_settings'] = self.open_ai_settings
            self.app.display_actions['local_chat'] = self.open_chat
        except BaseException:
            self.root.destroy()
            raise

    def callback_error(self, exc_type, value, traceback):
        self.error = value
        self.close()

    def shortcut(self, callback, event=None):
        # Toplevel bindings run after the focused widget's class binding.
        # Leave native activation, typing and focus traversal to that widget.
        focus = self.root.focus_get()
        widget = focus if focus is not None else getattr(event, 'widget', None)
        if widget is not None and widget.winfo_class() in (
                'Button', 'TButton', 'Entry', 'TEntry', 'Text', 'Spinbox',
                'TSpinbox', 'TCombobox', 'Scale', 'TScale', 'Listbox',
                'Checkbutton', 'TCheckbutton', 'Radiobutton', 'TRadiobutton'):
            return None
        callback()
        return 'break'

    def toggle_fullscreen(self, event=None):
        self.root.attributes('-fullscreen', not bool(self.root.attributes('-fullscreen')))
        return 'break'

    def escape(self, event=None):
        self.dragging = False
        self.app.event('cancel')
        self.root.attributes('-fullscreen', False)
        return 'break'

    def windowed(self):
        self.dragging = False
        self.root.attributes('-fullscreen', False)

    def pointer(self, name, event):
        if getattr(self, 'touch_ui', None) is not None and self.touch_ui.active and self.app.menu:
            return
        # Every press starts a new hit test, even if a previous release was
        # lost. Only an already accepted drag may extend into the margins.
        point = self.viewport.point(event.x, event.y,
                                    clamp=self.dragging and name != 'pointer_down')
        if name == 'pointer_down':
            self.dragging = point is not None
        elif not self.dragging:
            return
        if point is not None:
            self.app.event(name, point)
        if name == 'pointer_up':
            self.dragging = False

    def text_request(self, event=None):
        if getattr(self.app, 'text_chat_enabled', False):
            self.open_chat()
        else:
            self.animation_request()

    def open_chat(self):
        if not getattr(self.app, 'text_chat_enabled', False):
            self.open_ai_settings()
            return
        from .chat_ui import ChatDialog
        if self.chat_dialog is not None and not self.chat_dialog.closed:
            self.chat_dialog.window.lift()
            self.chat_dialog.input.focus_set()
            return
        self.chat_dialog = ChatDialog(self)

    def open_ai_settings(self):
        from .chat_ui import AISettingsDialog
        if self.ai_settings_dialog is not None and not self.ai_settings_dialog.closed:
            self.ai_settings_dialog.window.lift()
            return
        self.ai_settings_dialog = AISettingsDialog(self)

    def animation_request(self, event=None):
        from tkinter.simpledialog import askstring
        text = askstring('Local animation request (not AI)', '예: 청소해줘 / 닦아줘', parent=self.root)
        if text is not None and not self.closed:
            self.app.event('user_text', text)

    def update(self):
        if self.closed:
            return
        self.app.tick()
        if getattr(self.app, 'text_chat_enabled', False):
            self.app.display_actions['local_chat'] = self.open_chat
        large = self.touch_ui is not None and self.touch_ui.refresh(self.root.winfo_width(), self.root.winfo_height())
        size = self.touch_ui.scene_size if large else (self.canvas.winfo_width(), self.canvas.winfo_height())
        viewport = Viewport.fit(*size)
        self.viewport = viewport
        options = {'scene_only': True} if large else {}
        frame = self.app.frame(time.monotonic()-self.start, **options).resize(
            (viewport.width, viewport.height), Image.Resampling.LANCZOS if large else Image.Resampling.NEAREST)
        self.photo = self.photo_factory(frame, master=self.root)
        self.canvas.coords(self.image_id, viewport.x, viewport.y)
        self.canvas.itemconfigure(self.image_id, image=self.photo)
        self.after_id = self.root.after(50, self.update)

    def run(self):
        try:
            self.root.update_idletasks()
            from .hdmi_ui import TouchUI
            self.touch_ui = TouchUI(self)
            self.update()
            self.root.mainloop()
            if self.error is not None:
                raise self.error
        finally:
            self.close()

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            if getattr(self, 'chat_dialog', None) is not None:
                self.chat_dialog.close()
            if getattr(self, 'ai_settings_dialog', None) is not None:
                self.ai_settings_dialog.close()
            if self.after_id is not None:
                self.root.after_cancel(self.after_id)
            self.app.close()
        finally:
            self.root.destroy()
