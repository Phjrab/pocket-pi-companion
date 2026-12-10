"""Resizable desktop/HDMI frontend. Does not choose or modify the OS session."""
from dataclasses import dataclass
import time
from PIL import Image
from .motions import EMOTION_LABELS, SPRITE_EMOTIONS

REFERENCE_FALLBACK = '기본 표시로 돌아갔어요.'
REFERENCE_LOADING = '원본 ASCII를 준비하고 있어요…'
REFERENCE_PAUSED = '원본 ASCII를 잠시 멈췄어요.'
REFERENCE_CHARACTERS = ('chiikawa', 'hachiware', 'usagi')
QUICK_ACTIONS = {'즐겨찾기': 'favorite', '화면 닦기': 'clean', '설정': 'menu'}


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
    def __init__(self, app, fullscreen=False, size=(640, 480), title='Pocket Pi Companion',
                 three_d_assets=None, original_ascii_assets=None):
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
            self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
            self.compact_inset = 0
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
            self.chat_drafts = {}
            self.session_keyboard = None
            self.app.chat_panel_open = False
            self.ai_settings_dialog = None
            self.animation_dialog_open = False
            self.three_d_assets = three_d_assets
            self.three_d = None
            self.original_ascii_assets = original_ascii_assets
            self.original_ascii = None
            self.reference_character = None
            self.reference_presenting = False
            self.failed_reference_character = None
            self.retiring_browser = None
            self.browser_state = None
            self.browser_generation = 0
            self.mapped_toplevels = set()
            self.visual_notice = ''
            self.start = time.monotonic()
            self.hidden_since = None
            for key, event in (('<space>', 'listen'), ('<Tab>', 'next'), ('m', 'menu'),
                               ('f', 'favorite'), ('c', 'clean')):
                self.root.bind(key, lambda e, name=event: self.shortcut(lambda: self.dispatch_app_event(name), e))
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
            self.root.bind_all('<Map>', self.toplevel_mapped, add='+')
            self.root.bind_all('<Unmap>', self.toplevel_unmapped, add='+')
            self.root.bind_all('<Destroy>', self.toplevel_unmapped, add='+')
            self.root.report_callback_exception = self.callback_error
            self.app.display_actions = {'windowed': self.windowed, 'quit_app': self.close}
            self.app.display_actions['ai_settings'] = self.open_ai_settings
            self.app.display_actions['local_chat'] = self.open_chat
            self.app.display_actions['visual_mode'] = self.toggle_visual_mode
            self.app.prefer_original_ascii = True
        except BaseException:
            self.root.destroy()
            raise

    def callback_error(self, exc_type, value, traceback):
        self.error = value
        self.close()

    def shortcut(self, callback, event=None):
        # Toplevel bindings run after the focused widget's class binding.
        # Leave native activation, typing and focus traversal to that widget.
        interactive = (
                'Button', 'TButton', 'Entry', 'TEntry', 'Text', 'Spinbox',
                'TSpinbox', 'TCombobox', 'Scale', 'TScale', 'Listbox',
                'Checkbutton', 'TCheckbutton', 'Radiobutton', 'TRadiobutton')
        for widget in (getattr(event, 'widget', None), self.root.focus_get()):
            if hasattr(widget, 'winfo_class') and widget.winfo_class() in interactive:
                return None
        callback()
        return 'break'

    def toggle_fullscreen(self, event=None):
        self.root.attributes('-fullscreen', not bool(self.root.attributes('-fullscreen')))
        return 'break'

    def escape(self, event=None):
        dialog = getattr(self, 'chat_dialog', None)
        if dialog is not None and not dialog.closed and event is not None:
            widget = event.widget
            while widget is not None:
                if widget is dialog.window:
                    dialog.close()
                    return 'break'
                widget = widget.master
        if self.native_sheet_open():
            self.touch_ui.dismiss()
            return 'break'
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

    def dispatch_app_event(self, name, value=None):
        if value is None:
            self.app.event(name)
        else:
            self.app.event(name, value)
        self.retire_outdated_reference()
        if self.browser_occluded() or self.app.clean_until:
            self.pause_browser_display()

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
        if self.ai_settings_dialog is not None and not self.ai_settings_dialog.closed:
            self.ai_settings_dialog.window.lift()
            self.ai_settings_dialog.input.focus_set()
            return
        if self.touch_ui is not None:
            self.touch_ui.dismiss()
        self.app.menu = False
        if self.chat_dialog is None:
            self.chat_dialog = ChatDialog(self)
        else:
            self.chat_dialog.open()

    def open_ai_settings(self):
        from .chat_ui import AISettingsDialog
        if self.chat_dialog is not None and not self.chat_dialog.closed:
            self.chat_dialog.close()
        self.pause_browser_display()
        if self.ai_settings_dialog is not None and not self.ai_settings_dialog.closed:
            self.ai_settings_dialog.window.lift()
            return
        self.ai_settings_dialog = AISettingsDialog(self)

    def animation_request(self, event=None):
        """Keep the existing keyboard shortcut for general app actions."""
        from tkinter.simpledialog import askstring
        self.animation_dialog_open = True
        try:
            self.pause_browser_display()
            text = askstring('빠른 조작', ', '.join(QUICK_ACTIONS) + ' 중 하나를 입력하세요.', parent=self.root)
        finally:
            self.animation_dialog_open = False
        if self.closed or text is None:
            return
        action = QUICK_ACTIONS.get(' '.join(text.split()))
        if action is not None:
            self.dispatch_app_event(action)

    def toggle_visual_mode(self):
        mode = self.app.settings.values.get('visual_mode', '2d')
        self.app.settings.update(visual_mode={'2d':'ascii', 'ascii':'3d', '3d':'2d'}[mode])
        self.browser_generation = getattr(self, 'browser_generation', 0) + 1
        self.visual_notice = ''
        if self.reference_target():
            self.clear_character_image()
        self.dragging = False
        self.app.gestures.clear()
        if self.app.settings.values['visual_mode'] != '3d':
            self.stop_three_d()
        if self.app.settings.values['visual_mode'] != 'ascii':
            self.stop_reference()
            self.failed_reference_character = None

    def stop_three_d(self):
        self.stop_browser('three_d', '3D')

    def stop_reference(self):
        self.set_reference_presenting(False)
        self.reference_character = None
        self.stop_browser('original_ascii', '원본 ASCII')

    def retire_outdated_reference(self):
        character = getattr(self, 'reference_character', None)
        if character is not None and (not self.reference_target() or character != self.app.state.character):
            self.stop_reference()

    def stop_browser(self, attribute, label):
        view = getattr(self, attribute, None)
        if view is not None:
            setattr(self, attribute, None)
            state = getattr(self, 'browser_state', None)
            if state is not None and state[0] is view:
                self.browser_state = None
            self.retiring_browser = view
            try:
                view.close()
            except Exception as exc:
                self.visual_notice = f'{label} 창 종료를 확인하지 못했습니다. ' + str(exc)[:140]

    def browser_slot_available(self):
        view = getattr(self, 'retiring_browser', None)
        if view is None:
            return True
        # close() hides the view immediately, but Chromium can still be exiting.
        if getattr(view, 'shutdown_complete', False) is not True:
            return False
        self.retiring_browser = None
        return True

    def browser_occluded(self):
        if ((self.app.menu and not (self.touch_ui is not None and self.touch_ui.active))
                or getattr(self, 'animation_dialog_open', False)
                or getattr(self, 'mapped_toplevels', None)):
            return True
        settings = getattr(self, 'ai_settings_dialog', None)
        return settings is not None and not settings.closed

    def toplevel_mapped(self, event):
        widget = event.widget
        if (not self.closed and widget is not self.root and hasattr(widget, 'winfo_toplevel')
                and widget.winfo_toplevel() is widget):
            self.mapped_toplevels.add(widget)
            self.pause_browser_display()

    def toplevel_unmapped(self, event):
        self.mapped_toplevels.discard(event.widget)

    def poll_browser(self, view, snapshot, size):
        self.browser_state = (view, snapshot, size)
        view.poll(snapshot, *size)

    def pause_browser_display(self):
        if self.reference_target():
            self.clear_character_image()
        state = getattr(self, 'browser_state', None)
        if state is None or not state[1]['active']:
            return
        self.set_reference_presenting(False)
        self.app.gestures.clear()
        self.app.ignore_pointer = False
        self.dragging = False
        view, snapshot, size = state
        try:
            self.poll_browser(view, {**snapshot, 'active': False}, size)
        except Exception:
            if view is getattr(self, 'original_ascii', None):
                self.reference_failed(self.reference_character, '원본 ASCII 창을 숨기지 못했어요.')
            elif view is getattr(self, 'three_d', None):
                self.stop_three_d()
                self.app.settings.update(visual_mode='2d')
                self.visual_notice = '3D 창을 숨기지 못해 2D로 돌아왔어요.'

    def create_browser(self, attribute, factory, assets, handler, **options):
        # An old host can deliver a queued callback while its cleanup runs.
        # Bind each callback to the instance that owns the current surface.
        view = None

        def dispatch(*event):
            if view is not None and getattr(self, attribute, None) is view:
                handler(*event)

        view = factory(self.canvas, assets, dispatch, **options)
        setattr(self, attribute, view)
        view.start()

    def reference_target(self):
        return (self.app.settings.values.get('visual_mode') == 'ascii'
                and self.app.state.character in REFERENCE_CHARACTERS)

    def reference_loop_ready(self):
        view = getattr(self, 'original_ascii', None)
        return (self.reference_target() and view is not None and self.reference_character == self.app.state.character
                and view.ready and not view.error)

    def set_reference_presenting(self, visible):
        self.reference_presenting = visible
        self.app.original_ascii_character = self.app.state.character if visible else None

    def three_d_event(self, name, value=None):
        if self.closed or self.app.settings.values.get('visual_mode') != '3d':
            return
        self.browser_event(name, value)

    def reference_event(self, name, value=None):
        if self.closed or not self.reference_loop_ready():
            return
        self.browser_event(name, value)

    def browser_event(self, name, value=None):
        # Called by the visible view's poll on the Tk thread.
        if self.closed or self.browser_occluded() or self.app.clean_until:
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
            self.defer_browser_request(self.text_request)
        elif name == 'animation_request':
            self.defer_browser_request(self.animation_request)
        elif name in ('tilt_demo', 'dark_demo', 'light_demo'):
            event, value = {'tilt_demo':('tilt',40), 'dark_demo':('light',2), 'light_demo':('light',100)}[name]
            self.app.event(event, value)
        elif name in ('next', 'menu', 'favorite', 'listen', 'clean'):
            self.dispatch_app_event(name)
        elif name in ('pointer_down', 'pointer_move', 'pointer_up') and not self.native_sheet_open():
            self.app.event(name, value)

    def defer_browser_request(self, callback):
        mode = self.app.settings.values.get('visual_mode')
        character = self.app.state.character
        generation = (getattr(self, 'browser_generation', 0), self.app.generation)

        def request():
            if (not self.closed and not self.browser_occluded() and not self.app.clean_until
                    and mode == self.app.settings.values.get('visual_mode')
                    and character == self.app.state.character
                    and generation == (getattr(self, 'browser_generation', 0), self.app.generation)):
                callback()

        # Let the current poll finish before a native dialog starts a Tk loop.
        self.root.after_idle(request)

    def update_three_d(self, size, large):
        if self.app.settings.values.get('visual_mode', '2d') != '3d':
            self.stop_three_d()
            return False
        self.stop_reference()
        try:
            if self.three_d is None:
                if not self.browser_slot_available() or self.browser_occluded():
                    return False
                if not self.three_d_assets:
                    raise RuntimeError('3D 자산 경로가 설정되지 않았습니다.')
                from .three_d import ThreeDView
                self.create_browser('three_d', ThreeDView, self.three_d_assets, self.three_d_event)
            cleaning = bool(self.app.clean_until)
            # The embedded X11 view is hidden while Tk overlays a control sheet.
            active = not (cleaning or self.browser_occluded())
            selected = getattr(self.app.state, 'selected_motion', None)
            action = selected if selected in ('wave', 'hop') else None
            self.poll_browser(self.three_d, {
                'character': self.app.state.character,
                'mood': self.character_mood(),
                'theme': self.app.settings.values['theme'],
                'action': action,
                'action_id': self.app.state.emotion_start if action is not None else None,
                'sleeping': self.app.sleeping,
                'animation': self.app.settings.values['animation'],
                'active': active,
                'cleaning': cleaning,
            }, size)
            if self.closed:
                return False
            if self.three_d.error:
                raise RuntimeError(self.three_d.error)
            self.visual_notice = '' if self.three_d.ready else '3D 캐릭터를 준비하고 있어요…'
            return bool(self.three_d.ready and active and not self.browser_occluded() and not self.app.clean_until)
        except Exception as exc:
            self.stop_three_d()
            self.app.settings.update(visual_mode='2d')
            self.visual_notice = '3D를 시작하지 못해 2D로 돌아왔어요. ' + str(exc)[:140]
            return False

    def character_mood(self):
        state = self.app.state
        mood = state.mood.value
        if self.app.sleeping:
            return 'sleep'
        if mood in ('listen', 'think', 'speak', 'error'):
            return mood
        if state.intensity > 0 and not state.selected_motion:
            if state.emotion == 'reply' and state.message != self.app.chat_reply:
                return 'touch'  # The reply pose lasts only while that reply is shown.
            if state.emotion in EMOTION_LABELS or state.emotion in ('listen', 'reply'):
                return state.emotion
            return SPRITE_EMOTIONS.get(state.emotion, mood)
        return mood

    def reference_mood(self):
        mood = self.character_mood()
        return 'surprise' if mood == 'tilt' else mood

    def update_reference(self, size, large):
        character = self.app.state.character
        self.retire_outdated_reference()
        if not self.reference_target():
            self.stop_reference()
            self.clear_reference_failure()
            return False
        if self.failed_reference_character == character:
            return False
        self.clear_reference_failure()
        blocked = bool(self.app.clean_until or self.browser_occluded())
        self.visual_notice = REFERENCE_PAUSED if blocked else REFERENCE_LOADING
        self.clear_character_image()
        selected = self.app.state.selected_motion
        action = selected if selected is not None and selected in self.app.available_motions(character) else None
        cleaning = bool(self.app.clean_until)
        active = not blocked
        try:
            if self.original_ascii is None:
                if not active or not self.browser_slot_available():
                    return False
                if not self.original_ascii_assets:
                    self.reference_failed(character, '원본 ASCII 자산 경로가 설정되지 않았어요.')
                    return False
                from .reference_view import ReferenceView
                self.reference_character = character
                self.create_browser('original_ascii', ReferenceView, self.original_ascii_assets,
                                    self.reference_event, character=character)
            self.poll_browser(self.original_ascii, {
                'character': character,
                'presentation': 'companion',
                'mood': self.reference_mood(),
                'theme': self.app.settings.values['theme'],
                'sleeping': self.app.sleeping,
                'action': action,
                'action_id': self.app.state.emotion_start if action is not None else None,
                'animation': self.app.settings.values['animation'],
                'active': active,
                'cleaning': cleaning,
            }, size)
            if self.closed:
                return False
            if self.original_ascii is None or not self.reference_target() or character != self.app.state.character:
                self.retire_outdated_reference()
                return False
            if self.original_ascii.error:
                raise RuntimeError(self.original_ascii.error)
            self.set_reference_presenting(bool(active and self.original_ascii.ready and not self.browser_occluded()
                                               and not self.app.clean_until))
            if self.reference_presenting:
                self.visual_notice = ''
            return self.reference_presenting
        except Exception as exc:
            self.reference_failed(character, self.reference_failure_reason(exc))
            return False

    def clear_character_image(self):
        if getattr(self, 'photo', None) is not None:
            self.canvas.itemconfigure(self.image_id, image='')
            self.photo = None

    def reference_failed(self, character, reason):
        self.stop_reference()
        self.failed_reference_character = character
        self.visual_notice = f'{reason} {REFERENCE_FALLBACK}'

    @staticmethod
    def reference_failure_reason(error):
        detail = str(error).lower()
        if isinstance(error, FileNotFoundError) or 'no such file' in detail:
            return '원본 ASCII 파일을 찾지 못했어요.'
        if 'timed out' in detail:
            return '원본 ASCII 첫 화면이 제한 시간 안에 준비되지 않았어요.'
        if 'chromium' in detail or 'x11' in detail:
            return '원본 ASCII 브라우저 창을 열거나 유지하지 못했어요.'
        if isinstance(error, ValueError) or any(word in detail for word in ('source', 'creator zip', 'reference path', 'asset')):
            return '원본 ASCII 자산을 확인하지 못했어요.'
        return '원본 ASCII 재생을 시작하지 못했어요.'

    def clear_reference_failure(self):
        self.failed_reference_character = None
        if self.visual_notice in (REFERENCE_LOADING, REFERENCE_PAUSED) or self.visual_notice.endswith(REFERENCE_FALLBACK):
            self.visual_notice = ''

    def update(self):
        if self.closed:
            return
        self.app.tick()
        if self.root.state() in ('iconic', 'withdrawn'):
            if self.hidden_since is None:
                self.hidden_since = time.monotonic()
                self.pause_browser_display()
            self.after_id = self.root.after(100, self.update)
            return
        if self.hidden_since is not None:
            self.start += time.monotonic() - self.hidden_since
            self.hidden_since = None
        if self.browser_occluded() or self.app.clean_until:
            self.pause_browser_display()
        if getattr(self.app, 'text_chat_enabled', False):
            self.app.display_actions['local_chat'] = self.open_chat
        large = self.touch_ui is not None and self.touch_ui.refresh(self.root.winfo_width(), self.root.winfo_height())
        if self.touch_ui is None:
            from .hdmi_ui import chat_width
            inset = chat_width(self.root.winfo_width()) if self.app.chat_panel_open else 0
            if inset != self.compact_inset:
                self.canvas.place_configure(width=-inset)
                self.compact_inset = inset
        size = self.touch_ui.scene_size if large else (self.canvas.winfo_width(), self.canvas.winfo_height())
        viewport = Viewport.fit(*size)
        self.viewport = viewport
        three_d_visible = self.update_three_d(size, large)
        reference_visible = not self.closed and self.update_reference(size, large)
        if self.closed:
            return
        neutral = self.reference_target() and (self.failed_reference_character != self.app.state.character
                                               or self.browser_occluded() or self.app.clean_until)
        compact_overlay = not large and (self.app.menu or self.app.clean_until)
        if not (three_d_visible or reference_visible) and (not neutral or compact_overlay):
            options = {'scene_only': True} if large else {}
            if large or self.app.settings.values.get('visual_mode') == 'ascii':
                options['output_size'] = (viewport.width, viewport.height)
            if neutral:
                options['neutral_scene'] = True
            frame = self.app.frame(time.monotonic()-self.start, **options).resize(
                (viewport.width, viewport.height), Image.Resampling.LANCZOS if large else Image.Resampling.NEAREST)
            self.photo = self.photo_factory(frame, master=self.root)
            self.canvas.coords(self.image_id, viewport.x, viewport.y)
            self.canvas.itemconfigure(self.image_id, image=self.photo)
        if self.visual_notice and not large and not compact_overlay:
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
        self.app.control_panel_open = False
        try:
            self.stop_three_d()
            self.stop_reference()
            if getattr(self, 'chat_dialog', None) is not None:
                self.chat_dialog.close()
            if getattr(self, 'ai_settings_dialog', None) is not None:
                self.ai_settings_dialog.close()
            if getattr(self, 'session_keyboard', None) is not None:
                self.session_keyboard.shutdown()
            if self.after_id is not None:
                self.root.after_cancel(self.after_id)
            self.app.close()
        finally:
            self.root.destroy()
