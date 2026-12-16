"""Volatile local text chat and explicitly requested session OSK control."""
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import tkinter as tk

from .hdmi_ui import BG, PANEL, TEXT, MUTED, NAMES, CHAT_STATES, chat_width
from .chat_provider import DEFAULT_OPENAI_MODEL


def dialog_geometry(root_box, preferred):
    """Normal-window placement only; OSK placement belongs to the WM."""
    x,y,width,height=root_box
    w=min(preferred[0],max(1,width-16))
    h=min(preferred[1],max(1,height-48))
    return w,h,max(0,x+(width-w)//2),max(0,y+4)


def keyboard_environment():
    env = os.environ.copy()
    if not env.get('DBUS_SESSION_BUS_ADDRESS'):
        bus = Path(env.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))/'bus'
        if not bus.exists():
            raise RuntimeError('사용자 세션 버스를 찾지 못했습니다.')
        env['DBUS_SESSION_BUS_ADDRESS'] = 'unix:path='+str(bus)
    return env


def keyboard_command(visible):
    subprocess.run(['gdbus', 'call', '--session', '--dest', 'sm.puri.OSK0',
                    '--object-path', '/sm/puri/OSK0', '--method', 'sm.puri.OSK0.SetVisible',
                    'true' if visible else 'false'], env=keyboard_environment(), timeout=3, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


class SessionKeyboard:
    """Serialize explicit visibility changes for the shared desktop OSK."""

    def __init__(self):
        self.lock = threading.Lock()
        self.latest = None
        self.owner = None
        self.visible = False
        self.process = None

    def show(self, request):
        try:
            keyboard_command(True)
            return True
        except subprocess.CalledProcessError as exc:
            reason = exc.stderr or b''
            if not any(code in reason for code in (b'.ServiceUnknown', b'.NameHasNoOwner')):
                raise
        # Start the session binary only on explicit show, when no service
        # can be activated. Keep its handle separate from existing services.
        if request is not self.latest:
            return False
        if self.process is None or self.process.poll() is not None:
            binary = shutil.which('squeekboard')
            if not binary:
                raise RuntimeError('화면 키보드를 찾지 못했습니다.')
            self.process = subprocess.Popen([binary], env=keyboard_environment(),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
        subprocess.run(['gdbus', 'wait', '--session', '--timeout', '3', 'sm.puri.OSK0'],
                       env=keyboard_environment(), timeout=4, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if request is self.latest:
            keyboard_command(True)
            return True
        return False

    def request(self, owner, visible, results=None):
        request = self.latest = object()
        self.owner = owner

        def worker():
            with self.lock:
                if request is not self.latest:
                    return
                try:
                    if visible:
                        self.visible = self.show(request)
                    else:
                        keyboard_command(False)
                        self.visible = False
                    error = None
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    error = '화면 키보드 상태를 바꾸지 못했습니다. 다시 시도해 주세요.'
                if results is not None:
                    results.put((self.visible, error))
        threading.Thread(target=worker, daemon=True).start()

    def release(self, owner):
        if self.owner is owner:
            self.request(None, False)

    def shutdown(self):
        if self.latest is None:
            return
        self.latest = self.owner = None

        def cleanup():
            with self.lock:
                try:
                    if self.visible:
                        keyboard_command(False)
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    pass
                if self.process is not None and self.process.poll() is None:
                    self.process.terminate()
                    try:
                        self.process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        self.process.kill()
                        self.process.wait()
        # Finish the bounded hide even when the Tk loop has already exited.
        threading.Thread(target=cleanup, daemon=False).start()


class KeyboardDialog:
    def init_keyboard(self):
        self.keyboard_visible = False
        self.keyboard_busy = False
        self.keyboard_window_state = None
        if self.display.session_keyboard is None:
            self.display.session_keyboard = SessionKeyboard()
        self.keyboard_results = queue.Queue()

    def fit_to_root(self):
        if self.keyboard_window_state is not None:
            return  # Never counteract labwc's OSK exclusive-zone layout.
        root=self.display.root
        box=(root.winfo_rootx(),root.winfo_rooty(),root.winfo_width(),root.winfo_height())
        if not all(isinstance(n,int) for n in box) or box[2]<2 or box[3]<2:return
        if box==self.root_box:return
        self.root_box=box
        w,h,x,y=dialog_geometry(box,self.preferred_size)
        self.window.geometry(f'{w}x{h}+{x}+{y}')

    def begin_keyboard_layout(self):
        if self.keyboard_window_state is not None:return True
        try:
            geometry=self.window.geometry()
            zoomed=self.window.attributes('-zoomed') in (True,1,'1')
            self.window.attributes('-zoomed',True)
        except tk.TclError:
            self.notice.configure(text='이 창에서 화면 키보드 배치를 지원하지 않습니다.')
            return False
        self.keyboard_window_state=(geometry,zoomed)
        return True

    def restore_keyboard_layout(self):
        if self.keyboard_window_state is None:return
        geometry,zoomed=self.keyboard_window_state
        self.window.attributes('-zoomed',zoomed)
        if not zoomed:self.window.geometry(geometry)
        self.keyboard_window_state=None
        root=self.display.root
        self.root_box=(root.winfo_rootx(),root.winfo_rooty(),root.winfo_width(),root.winfo_height())

    def toggle_keyboard(self):
        if self.keyboard_busy: return
        self.input.focus_set()
        visible = not self.keyboard_visible
        if visible and not self.begin_keyboard_layout():return
        self.keyboard_busy = True
        self.display.session_keyboard.request(self, visible, self.keyboard_results)

    def poll_keyboard(self):
        try:
            self.keyboard_visible, error = self.keyboard_results.get_nowait()
            self.keyboard_busy = False
            if not self.keyboard_visible:self.restore_keyboard_layout()
            if error: self.notice.configure(text=error)
            else: self.notice.configure(text='화면 키보드 열림 · 다시 누르면 숨기기' if self.keyboard_visible else '화면 키보드 숨김')
        except queue.Empty: pass

    def stop_polling(self):
        self.display.session_keyboard.release(self)
        if getattr(self, 'focus_id', None) is not None:
            self.window.after_cancel(self.focus_id)
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.stop_polling()
        self.window.destroy()


class ChatDialog(KeyboardDialog):
    """A non-modal sibling of the character canvas inside the HDMI window."""

    def __init__(self, display):
        self.display, self.app = display, display.app
        self.closed = True
        self.after_id = None
        self.root_box = None
        self.signature = None
        self.character = self.app.state.character
        self.rows = ()
        self.last_ime_commit = None
        self.window = tk.Frame(display.root, bg=PANEL, highlightbackground='#405771',
                               highlightthickness=1, padx=8, pady=6)
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(1, weight=1)
        family = display.touch_ui.font[0] if display.touch_ui is not None else 'Noto Sans CJK KR'
        font = (family, 13)
        header = tk.Frame(self.window, bg=PANEL)
        header.grid(row=0, column=0, sticky='ew')
        self.heading = tk.Label(header, bg=PANEL, fg=TEXT, font=(family, 15, 'bold'), anchor='w')
        self.heading.pack(side='left', fill='x', expand=True)
        tk.Button(header, text='접기', command=self.close, font=font, bg='#304662',
                  fg=TEXT, bd=0, padx=8, pady=6).pack(side='right')
        history = tk.Frame(self.window, bg=BG)
        history.grid(row=1, column=0, sticky='nsew', pady=5)
        history.rowconfigure(0, weight=1)
        history.columnconfigure(0, weight=1)
        self.output = tk.Text(history, state='disabled', wrap='char', font=font, width=1, height=1,
                              bg=BG, fg=TEXT, bd=0, padx=8, pady=5, takefocus=False)
        self.output.grid(row=0, column=0, sticky='nsew')
        scroll = tk.Scrollbar(history, command=self.output.yview, width=22)
        scroll.grid(row=0, column=1, sticky='ns')
        self.output.configure(yscrollcommand=scroll.set)
        self.notice_family = family
        self.notice = tk.Label(self.window, bg=PANEL, fg=MUTED, font=(family, 11), anchor='w',
                               justify='left', wraplength=220)
        self.notice.grid(row=2, column=0, sticky='ew')
        self.input = tk.Text(self.window, height=2, width=1, wrap='char', font=font,
                             bg='#293f59', fg=TEXT, insertbackground=TEXT, bd=0, padx=8, pady=4)
        self.input.grid(row=3, column=0, sticky='ew', pady=5)
        self.actions = tk.Frame(self.window, bg=PANEL, height=44)
        self.actions.grid(row=4, column=0, sticky='ew')
        self.actions.grid_propagate(False)
        self.controls = []
        self.action_states = None
        self.action_columns = None
        self.add_action('키보드', self.toggle_keyboard, font)
        self.mic_button = None
        if self.app.config.get('voice', {}).get('enabled'):
            self.mic_button = self.add_action('마이크', self.start_voice, font)
        self.cancel_button = self.add_action('취소', self.cancel, font)
        self.send_button = self.add_action('전송', self.send, font, color='#356889')
        self.layout_actions()
        self.input.bind('<Return>', self.send)
        self.input.bind('<Shift-Return>', self.newline)
        self.input.bind('<KeyPress>', self.track_ime_commit)
        self.input.bind('<Map>', self.focus_on_map)
        self.restore_draft()
        self.open()

    def add_action(self, label, callback, font, *, color='#304662'):
        button = tk.Button(self.actions, text=label, command=callback, font=font, bg=color,
                           fg=TEXT, bd=0, activebackground='#456787', activeforeground=TEXT)
        self.controls.append(button)
        return button

    def layout_actions(self, panel_width=368):
        columns = 2 if self.mic_button is not None and panel_width < 244 else len(self.controls)
        if columns == self.action_columns:
            return
        self.action_columns = columns
        rows = (len(self.controls) + columns - 1) // columns
        self.actions.configure(height=44 * rows)
        for column in range(len(self.controls)):
            active = column < columns
            self.actions.columnconfigure(column, weight=int(active), uniform='actions' if active else '')
        self.actions.rowconfigure(0, weight=1)
        self.actions.rowconfigure(1, weight=int(rows > 1))
        for index, button in enumerate(self.controls):
            row, column = divmod(index, columns)
            button.grid(row=row, column=column, sticky='nsew', padx=1)

    def request_busy(self):
        return self.app.chat_status in CHAT_STATES or bool(self.app.thread and self.app.thread.is_alive())

    def voice_available(self):
        return (self.mic_button is not None and self.app.settings.values['dialogue']
                and not (self.app.menu or self.app.clean_until or self.app.sleeping))

    def refresh_actions(self):
        busy = self.request_busy()
        can_start = not busy and self.voice_available()
        can_cancel = self.app.chat_status in CHAT_STATES or (busy and self.app.chat_status == 'idle')
        states = (busy, can_start, can_cancel)
        if states != self.action_states:
            self.send_button.configure(state='disabled' if busy else 'normal')
            if self.mic_button is not None:
                self.mic_button.configure(state='normal' if can_start else 'disabled')
            self.cancel_button.configure(state='normal' if can_cancel else 'disabled')
            self.action_states = states

    def start_voice(self):
        if self.closed or self.sync_character() or self.request_busy() or not self.voice_available():
            return
        self.app.event('listen')
        self.refresh_actions()

    def open(self):
        if self.closed:
            self.closed = False
            self.app.chat_panel_open = True
            self.root_box = None
            self.focus_requested = True
            self.init_keyboard()
            self.poll()
        else:
            self.input.focus_force()

    def focus_on_map(self, event):
        if not self.closed and self.focus_requested:
            self.focus_requested = False
            self.input.focus_force()

    def track_ime_commit(self, event):
        # XIM delivers committed text as a synthetic keypress (keycode 0).
        # IBus then forwards the original Return: its X sequence precedes
        # the synthetic commit, whose timestamp is zero on Tk/X11.
        self.last_ime_commit = (event.serial, event.time) if event.keycode == 0 and event.char else None

    def composing(self, event):
        commit, self.last_ime_commit = self.last_ime_commit, None
        if event is None:
            return False
        return bool(self.input.tag_ranges('IMEmarkedtext')) or (
            commit is not None and (event.serial < commit[0] or (event.time and event.time == commit[1])))

    def newline(self, event):
        if not self.composing(event):
            self.input.insert('insert', '\n')
            self.input.see('insert')
        return 'break'

    def restore_draft(self):
        text = self.display.chat_drafts.get(self.character)
        if text:
            self.input.insert('1.0', text)

    def sync_character(self):
        character = self.app.state.character
        if self.character == character:
            return False
        self.display.chat_drafts[self.character] = self.input.get('1.0', 'end-1c')
        self.input.delete('1.0', 'end')
        self.character = character
        self.restore_draft()
        self.last_ime_commit = None
        return True

    def send(self, event=None):
        if self.sync_character() or self.composing(event) or self.request_busy():
            return 'break'
        text = self.input.get('1.0', 'end-1c').strip()
        if text and self.app.submit_text(text):
            self.input.delete('1.0', 'end')
        elif text:
            self.notice.configure(text=self.app.chat_error or '잠시 후 다시 보내 주세요.')
        return 'break'

    def cancel(self):
        if not self.sync_character():
            self.app.cancel()

    def provider_notice(self):
        if getattr(self.app, 'chat_provider', 'local') == 'openai':
            return 'OpenAI로 전송 · API 사용료 발생 가능'
        return '로컬 AI · 메시지를 입력하세요.'

    def fit_to_root(self):
        root = self.display.root
        width, height = root.winfo_width(), root.winfo_height()
        if not isinstance(width, int) or width <= 1 or (width, height) == self.root_box:
            return
        if self.root_box is not None and root.focus_get() is None and root.focus_lastfor() is self.input:
            # After a native resize X11 can revert to PointerRoot, leaving Tk
            # with no focus when the pointer is outside the smaller window.
            view = self.display.original_ascii or self.display.three_d
            if view is not None and view.can_restore_editor_focus():
                self.input.focus_force()
        self.root_box = (width, height)
        inset = chat_width(width)
        self.window.place(x=width-inset, y=4, width=max(1, inset-4), height=max(1, height-8))
        panel_width = inset - 4
        self.layout_actions(panel_width)
        short_panel = self.action_columns == 2 and height < 300
        self.input.configure(height=1 if short_panel else 2)
        self.notice.configure(wraplength=max(1, inset-28), height=2 if short_panel else 0,
                              font=(self.notice_family, 9 if short_panel else 11))

    def begin_keyboard_layout(self):
        # labwc applies its keyboard exclusive zone to maximized windows.
        # Resize the shared root so the scene and the composer follow it together.
        root = self.display.root
        if self.keyboard_window_state is None:
            try:
                fullscreen = root.tk.getboolean(root.attributes('-fullscreen'))
                zoomed = root.tk.getboolean(root.attributes('-zoomed'))
                self.keyboard_window_state = (root.geometry(), fullscreen, zoomed)
                if fullscreen:
                    root.attributes('-fullscreen', False)
                root.attributes('-zoomed', True)
            except tk.TclError:
                self.restore_keyboard_layout()
                self.notice.configure(text='이 창에서 화면 키보드 배치를 지원하지 않습니다.')
                return False
        return True

    def restore_keyboard_layout(self):
        if self.keyboard_window_state is None:
            return
        geometry, fullscreen, zoomed = self.keyboard_window_state
        self.keyboard_window_state = None
        root = self.display.root
        root.attributes('-zoomed', zoomed)
        if not zoomed:
            root.geometry(geometry)
        root.attributes('-fullscreen', fullscreen)

    def render_history(self, rows, reset):
        if not reset and rows == self.rows:
            return
        old = self.rows
        follow = reset or not old or self.output.yview()[1] >= 0.9999
        self.output.configure(state='normal')
        # A full memory drops its oldest turns. Keep the overlapping rows in
        # the widget, including wrapped lines under the reader's scroll anchor.
        overlap = 0 if reset else min(len(rows), len(old))
        while overlap and old[-overlap:] != rows[:overlap]:
            overlap -= 1
        self.output.mark_set('reading', '@0,0')
        self.output.mark_gravity('reading', 'right')
        if old and not overlap:
            self.output.delete('1.0', 'end')
        elif overlap < len(old):
            removed_lines = sum(text.count('\n') + 2 for text in old[:-overlap])
            self.output.delete('1.0', f'{removed_lines+1}.0')
        additional = rows[overlap:]
        if additional:
            self.output.insert('end-1c', ('\n\n' if overlap else '') + '\n\n'.join(additional))
        self.output.configure(state='disabled')
        if follow:
            self.output.see('end')
        else:
            self.output.yview('reading')
        self.rows = rows

    def poll(self):
        if self.closed:
            return
        self.fit_to_root()
        changed = self.sync_character()
        turns = self.app.memories[self.character].snapshot()
        status = self.app.chat_status
        signature = (self.character, turns, status, self.app.chat_prompt, self.app.chat_reply,
                     self.app.chat_error, getattr(self.app, 'chat_provider', 'local'))
        if signature != self.signature:
            name = NAMES[self.character]
            self.heading.configure(text=f'{name} · 대화')
            if status in ('thinking', 'transcribing') and self.app.chat_prompt:
                turns = (*turns, ('user', self.app.chat_prompt))
            elif status in ('ready', 'speaking') and self.app.chat_reply:
                if not turns or turns[-1] != ('assistant', self.app.chat_reply):
                    turns = (*turns, ('assistant', self.app.chat_reply))
            rows = tuple(f'{"나" if role == "user" else name}\n{text}' for role, text in turns)
            self.render_history(rows, changed or self.signature is None or self.signature[0] != self.character)
            notice = (self.app.chat_error if status == 'error' else
                      '요청을 취소했습니다.' if status == 'cancelled' else CHAT_STATES.get(status))
            self.notice.configure(text=notice or self.provider_notice())
            self.signature = signature
        self.refresh_actions()
        self.poll_keyboard()
        self.after_id = self.window.after(100, self.poll)

    def close(self):
        if self.closed:
            return
        self.display.chat_drafts[self.character] = self.input.get('1.0', 'end-1c')
        self.app.chat_panel_open = False
        self.closed = True
        if not self.display.closed:
            self.display.canvas.focus_set()
        self.stop_polling()
        self.restore_keyboard_layout()
        self.window.place_forget()


class AISettingsDialog(KeyboardDialog):
    """Credential form. Only configure_chat receives the masked entry value."""
    def __init__(self, display):
        self.display, self.app = display, display.app
        self.closed=False;self.after_id=None
        self.init_keyboard()
        self.provider=getattr(self.app,'chat_provider','local')
        self.window=tk.Toplevel(display.root)
        self.window.title('AI 설정')
        self.window.configure(bg=BG)
        self.window.transient(display.root)
        self.window.minsize(480,260)
        self.preferred_size=(760,430)
        self.root_box=None
        self.window.geometry('760x430')
        self.window.columnconfigure(0,weight=1)
        font=display.touch_ui.font if display.touch_ui is not None else ('Noto Sans CJK KR',16)
        self.heading=tk.Label(self.window,bg=BG,fg=TEXT,font=font,anchor='w')
        self.heading.grid(row=0,column=0,sticky='ew',padx=12,pady=4)
        providers=tk.Frame(self.window,bg=BG,height=52)
        providers.grid(row=1,column=0,sticky='ew',padx=12)
        providers.grid_propagate(False);providers.rowconfigure(0,weight=1)
        self.provider_buttons={}
        for column,(provider,label) in enumerate((('local','로컬 AI'),('openai','OpenAI'))):
            providers.columnconfigure(column,weight=1,uniform='provider')
            button=tk.Button(providers,text=label,font=font,bg=PANEL,fg=TEXT,
                             command=lambda p=provider:self.select_provider(p))
            button.grid(row=0,column=column,sticky='nsew',padx=2)
            self.provider_buttons[provider]=button
        form=tk.Frame(self.window,bg=BG)
        form.grid(row=2,column=0,sticky='ew',padx=12,pady=4)
        form.columnconfigure(1,weight=1)
        for row,label in enumerate(('모델','API 키')):
            tk.Label(form,text=label,bg=BG,fg=TEXT,font=font).grid(row=row,column=0,padx=(0,12))
            form.rowconfigure(row,minsize=44)
        self.model=tk.Entry(form,font=font,bg=PANEL,fg=TEXT,insertbackground=TEXT)
        self.model.grid(row=0,column=1,sticky='ew')
        self.key=tk.Entry(form,font=font,bg=PANEL,fg=TEXT,insertbackground=TEXT,show='•')
        self.key.grid(row=1,column=1,sticky='ew')
        self.model.insert(0,getattr(self.app,'chat_model','') or (DEFAULT_OPENAI_MODEL if self.provider=='openai' else 'local'))
        self.input=self.key
        self.model.bind('<FocusIn>',lambda e:setattr(self,'input',self.model))
        self.key.bind('<FocusIn>',lambda e:setattr(self,'input',self.key))
        actions=tk.Frame(self.window,bg=BG,height=60)
        actions.grid(row=3,column=0,sticky='ew',padx=12)
        actions.grid_propagate(False);actions.rowconfigure(0,weight=1)
        for column,(label,callback) in enumerate((('저장',self.save),('키 삭제',self.remove_key),
                                                 ('화면 키보드',self.toggle_keyboard),('닫기',self.close))):
            actions.columnconfigure(column,weight=1,uniform='actions')
            tk.Button(actions,text=label,command=callback,font=font,bg=PANEL,fg=TEXT,
                      wraplength=110).grid(row=0,column=column,sticky='nsew',padx=2)
        self.notice=tk.Label(self.window,bg=BG,fg=MUTED,font=(font[0],11),justify='left',anchor='w',wraplength=720,height=2)
        self.notice.grid(row=4,column=0,sticky='ew',padx=12,pady=4)
        self.window.bind('<Configure>',lambda e:self.notice.configure(wraplength=max(240,self.window.winfo_width()-24)))
        self.window.bind('<Escape>',lambda e:self.close())
        self.window.bind('<F11>',display.toggle_fullscreen)
        self.window.bind('<Control-q>',lambda e:display.close())
        self.window.protocol('WM_DELETE_WINDOW',self.close)
        self.focus_id=self.window.after_idle(self.model.focus_set)
        self.select_provider(self.provider,change_model=False)
        self.poll()

    def select_provider(self,provider,change_model=True):
        self.provider=provider
        for name,button in self.provider_buttons.items():button.configure(bg='#405b7b' if name==provider else PANEL)
        if change_model:
            self.model.delete(0,'end')
            self.model.insert(0,DEFAULT_OPENAI_MODEL if provider=='openai' else 'local')
        self.notice.configure(text='OpenAI 전송: 대화 외부 전송 · API 사용료 발생 가능\n제공자를 바꾸면 대화 기억이 초기화됩니다. 빈 키 유지 · 저장은 전송 안 함')

    def save(self):
        try:
            key=self.key.get().strip()
            result=self.app.configure_chat(self.provider,self.model.get().strip(),api_key=key or None)
            if result is False:raise ValueError('Rejected')
        except (ValueError,RuntimeError,OSError):
            self.notice.configure(text='설정을 저장하지 못했습니다. 모델·키를 확인하세요. 로컬 AI는 로컬 모델 실행이 먼저 필요합니다.')
            return
        self.key.delete(0,'end')
        self.notice.configure(text='저장했습니다. 요청은 대화창에서 전송할 때만 시작됩니다.')

    def remove_key(self):
        try:
            result=self.app.configure_chat(getattr(self.app,'chat_provider','local'),getattr(self.app,'chat_model','local'),remove_key=True)
            if result is False:raise ValueError('Rejected')
        except (ValueError,RuntimeError,OSError):
            self.notice.configure(text='키를 삭제하지 못했습니다. 저장소 상태를 확인하세요.')
            return
        self.key.delete(0,'end')
        self.notice.configure(text='API 키를 삭제했습니다.')

    def poll(self):
        if self.closed:return
        self.fit_to_root()
        self.poll_keyboard()
        self.heading.configure(text='AI 설정 · API 키 '+('등록됨' if getattr(self.app,'api_key_registered',False) else '미등록'))
        self.after_id=self.window.after(150,self.poll)
