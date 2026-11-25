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
    def __init__(self, app, fullscreen=False, size=(640, 480), title='Pocket Pi Companion', three_d_assets=None):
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
            self.notice_background = self.canvas.create_rectangle(0, 0, 1, 1, fill='#192a40', outline='', state='hidden')
            self.notice_id = self.canvas.create_text(12, 12, anchor='nw', fill='white', text='', width=300)
            self.viewport = Viewport.fit(*size)
            self.dragging = False
            self.closed = False
            self.after_id = None
            self.error = None
            self.touch_ui = None
            self.chat_dialog = None
            self.ai_settings_dialog = None
            self.three_d_assets = three_d_assets
            self.three_d = None
            self.visual_notice = ''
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
            self.app.display_actions['visual_mode'] = self.toggle_visual_mode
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
        ui = getattr(self, 'touch_ui', None)
        if ui is not None:
            ui.dismiss()
        self.root.attributes('-fullscreen', False)
        return 'break'

    def windowed(self):
        self.dragging = False
        self.root.attributes('-fullscreen', False)

    def native_sheet_open(self):
        ui = getattr(self, 'touch_ui', None)
        return ui is not None and ui.active and ui.current_sheet() is not None

    def pointer(self, name, event):
        if self.native_sheet_open():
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

    def toggle_visual_mode(self):
        mode = self.app.settings.values.get('visual_mode', '2d')
        self.app.settings.update(visual_mode={'2d':'ascii', 'ascii':'3d', '3d':'2d'}[mode])
        self.visual_notice = ''
        self.dragging = False
        self.app.gestures.clear()
        if self.app.settings.values['visual_mode'] != '3d':
            self.stop_three_d()

    def stop_three_d(self):
        view = getattr(self, 'three_d', None)
        self.three_d = None
        if view is not None:
            try:
                view.close()
            except Exception as exc:
                self.visual_notice = '3D 창 종료를 확인하지 못했습니다. ' + str(exc)[:140]

    def three_d_event(self, name, value=None):
        # Called by the view's poll on the Tk thread, never an HTTP handler.
        if self.closed or self.app.settings.values.get('visual_mode') != '3d':
            return
        if name == 'cancel':
            self.app.event('cancel')
        elif name == 'escape':
            self.escape()
        elif name == 'fullscreen':
            self.toggle_fullscreen()
        elif name == 'quit_app':
            self.close()
        elif name == 'chat':
            self.text_request()
        elif name == 'animation_request':
            self.animation_request()
        elif name in ('tilt_demo', 'dark_demo', 'light_demo'):
            event, value = {'tilt_demo':('tilt',40), 'dark_demo':('light',2), 'light_demo':('light',100)}[name]
            self.app.event(event, value)
        elif name in ('next', 'menu', 'favorite', 'listen', 'clean'):
            self.app.event(name)
        elif name in ('pointer_down', 'pointer_move', 'pointer_up'):
            if self.app.menu or self.app.clean_until or self.native_sheet_open():
                return
            self.app.event(name, value)

    def update_three_d(self, size, large):
        if self.app.settings.values.get('visual_mode', '2d') != '3d':
            self.stop_three_d()
            return False
        try:
            if self.three_d is None:
                if not self.three_d_assets:
                    raise RuntimeError('3D 자산 경로가 설정되지 않았습니다.')
                from .three_d import ThreeDView
                self.three_d = ThreeDView(self.canvas, self.three_d_assets, self.three_d_event)
                self.three_d.start()
            cleaning = bool(self.app.clean_until or self.app.state.emotion == 'cleaning')
            # The embedded X11 view is hidden while Tk overlays a control sheet.
            active = not (cleaning or self.app.menu or self.native_sheet_open())
            selected = getattr(self.app.state, 'selected_motion', None)
            action = selected if selected in ('wave', 'hop') else None
            self.three_d.poll({
                'character': self.app.state.character,
                'mood': self.app.state.mood.value,
                'action': action,
                'action_id': self.app.state.emotion_start if action is not None else None,
                'sleeping': self.app.sleeping,
                'animation': self.app.settings.values['animation'],
                'active': active,
                'cleaning': cleaning,
            }, *size)
            if self.closed:
                return False
            if self.three_d.error:
                raise RuntimeError(self.three_d.error)
            self.visual_notice = '' if self.three_d.ready else '3D 캐릭터를 준비하고 있어요…'
            return bool(self.three_d.ready and active)
        except Exception as exc:
            self.stop_three_d()
            self.app.settings.update(visual_mode='2d')
            self.visual_notice = '3D를 시작하지 못해 2D로 돌아왔어요. ' + str(exc)[:140]
            return False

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
        three_d_visible = self.update_three_d(size, large)
        if self.closed:
            return
        if not three_d_visible:
            options = {'scene_only': True} if large else {}
            if large or self.app.settings.values.get('visual_mode') == 'ascii':
                options['output_size'] = (viewport.width, viewport.height)
            frame = self.app.frame(time.monotonic()-self.start, **options).resize(
                (viewport.width, viewport.height), Image.Resampling.LANCZOS if large else Image.Resampling.NEAREST)
            self.photo = self.photo_factory(frame, master=self.root)
            self.canvas.coords(self.image_id, viewport.x, viewport.y)
            self.canvas.itemconfigure(self.image_id, image=self.photo)
        if self.visual_notice and not large:
            self.canvas.coords(self.notice_background, 0, 0, size[0], 70)
            self.canvas.itemconfigure(self.notice_background, state='normal')
            self.canvas.itemconfigure(self.notice_id, text=self.visual_notice, width=max(100, size[0]-24))
        else:
            self.canvas.itemconfigure(self.notice_background, state='hidden')
            self.canvas.itemconfigure(self.notice_id, text='')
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
            self.stop_three_d()
            if getattr(self, 'chat_dialog', None) is not None:
                self.chat_dialog.close()
            if getattr(self, 'ai_settings_dialog', None) is not None:
                self.ai_settings_dialog.close()
            if self.after_id is not None:
                self.root.after_cancel(self.after_id)
            self.app.close()
        finally:
            self.root.destroy()
