"""Volatile local text chat and explicitly requested session OSK control."""
import os
from pathlib import Path
import queue
import subprocess
import threading
import tkinter as tk

from .hdmi_ui import BG, PANEL, TEXT, MUTED, NAMES
from .chat_provider import DEFAULT_OPENAI_MODEL


def dialog_geometry(root_box, preferred):
    """Normal-window placement only; OSK placement belongs to the WM."""
    x,y,width,height=root_box
    w=min(preferred[0],max(1,width-16))
    h=min(preferred[1],max(1,height-48))
    return w,h,max(0,x+(width-w)//2),max(0,y+4)


def provider_label(app):
    return 'OpenAI' if getattr(app, 'chat_provider', 'local') == 'openai' else '로컬 AI'


def keyboard_command(visible):
    env = os.environ.copy()
    if not env.get('DBUS_SESSION_BUS_ADDRESS'):
        bus = Path(env.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))/'bus'
        if not bus.exists():
            raise RuntimeError('사용자 세션 버스를 찾지 못했습니다.')
        env['DBUS_SESSION_BUS_ADDRESS'] = 'unix:path='+str(bus)
    subprocess.run(['gdbus', 'call', '--session', '--dest', 'sm.puri.OSK0',
                    '--object-path', '/sm/puri/OSK0', '--method', 'sm.puri.OSK0.SetVisible',
                    'true' if visible else 'false'], env=env, timeout=3, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class ChatDialog:
    def __init__(self, display):
        self.display, self.app = display, display.app
        self.closed = False
        self.after_id = None
        self.signature = None
        self.keyboard_visible = False
        self.keyboard_opened = False
        self.keyboard_busy = False
        self.keyboard_window_state = None
        self.keyboard_closed = threading.Event()
        self.keyboard_results = queue.Queue()
        self.window = tk.Toplevel(display.root)
        self.window.title('AI 대화 · 텍스트')
        self.window.configure(bg=BG)
        self.window.transient(display.root)
        self.window.minsize(480, 260)
        width = min(820, display.root.winfo_screenwidth()-48)
        height = min(640, display.root.winfo_screenheight()-100)
        self.preferred_size=(width,height)
        self.root_box=None
        self.window.geometry(f'{width}x{height}')
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(1, weight=1, minsize=40)
        font = display.touch_ui.font if display.touch_ui is not None else ('Noto Sans CJK KR', 16)
        self.heading = tk.Label(self.window, bg=BG, fg=TEXT, font=font, anchor='w')
        self.heading.grid(row=0, column=0, sticky='ew', padx=12, pady=4)
        history = tk.Frame(self.window, bg=PANEL)
        history.grid(row=1, column=0, sticky='nsew', padx=12)
        history.rowconfigure(0, weight=1); history.columnconfigure(0, weight=1)
        self.output = tk.Text(history, state='disabled', wrap='word', font=font,
                              bg=PANEL, fg=TEXT, bd=0, padx=12, pady=8, height=4)
        self.output.grid(row=0, column=0, sticky='nsew')
        scroll = tk.Scrollbar(history, command=self.output.yview, width=48)
        scroll.grid(row=0, column=1, sticky='ns')
        self.output.configure(yscrollcommand=scroll.set)
        self.input = tk.Text(self.window, height=2, wrap='word', font=font,
                             bg='#293f59', fg=TEXT, insertbackground=TEXT, bd=0, padx=8, pady=4)
        self.input.grid(row=2, column=0, sticky='ew', padx=12, pady=6)
        actions = tk.Frame(self.window, bg=BG, height=60)
        actions.grid(row=3, column=0, sticky='ew', padx=12)
        actions.grid_propagate(False)
        for column in range(4): actions.columnconfigure(column, weight=1, uniform='actions')
        actions.rowconfigure(0, weight=1)
        self.send_button = None
        for column, (label, callback) in enumerate((('전송', self.send), ('요청 취소', self.cancel),
                                                   ('화면 키보드', self.toggle_keyboard), ('닫기', self.close))):
            button = tk.Button(actions, text=label, command=callback, font=font,
                               bg='#2b405b', fg=TEXT, bd=0, wraplength=150)
            button.grid(row=0, column=column, sticky='nsew', padx=2)
            if column == 0: self.send_button = button
        self.notice = tk.Label(self.window, text=self.provider_notice(),
                               bg=BG, fg=MUTED, font=(font[0], 11), anchor='w')
        self.notice.grid(row=4, column=0, sticky='ew', padx=12, pady=4)
        self.input.bind('<Return>', self.send)
        self.input.bind('<Shift-Return>', lambda e: None)
        self.window.bind('<Escape>', lambda e: self.close())
        self.window.bind('<F11>', display.toggle_fullscreen)
        self.window.bind('<Control-q>', lambda e: display.close())
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.focus_id = self.window.after_idle(self.input.focus_set)
        self.poll()

    def send(self, event=None):
        text = self.input.get('1.0', 'end-1c').strip()
        if text and self.app.submit_text(text):
            self.input.delete('1.0', 'end')
            self.notice.configure(text=provider_label(self.app)+' 응답을 기다리는 중 · 취소 가능')
        elif text:
            self.notice.configure(text='현재 요청을 보낼 수 없습니다. 진행 중 요청을 취소하거나 잠시 기다려 주세요.')
        return 'break'

    def cancel(self):
        self.app.event('cancel')

    def provider_notice(self):
        if getattr(self.app, 'chat_provider', 'local') == 'openai':
            return 'OpenAI로 대화가 전송되며 API 사용료가 발생할 수 있습니다.'
        return '로컬 텍스트 대화 · 마이크 사용 안 함'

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
        previous=self.keyboard_visible
        if visible and not self.begin_keyboard_layout():return
        self.keyboard_busy = True
        def worker():
            try:
                keyboard_command(visible)
                self.keyboard_opened = visible
                self.keyboard_results.put((visible, None))
                if visible and self.keyboard_closed.is_set(): keyboard_command(False)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                self.keyboard_results.put((previous, '화면 키보드 상태를 바꾸지 못했습니다. 다시 시도해 주세요.'))
        threading.Thread(target=worker, daemon=True).start()

    def poll_keyboard(self):
        try:
            self.keyboard_visible, error = self.keyboard_results.get_nowait()
            self.keyboard_busy = False
            if not self.keyboard_visible:self.restore_keyboard_layout()
            if error: self.notice.configure(text=error)
            else: self.notice.configure(text='화면 키보드 열림 · 다시 누르면 숨기기' if self.keyboard_visible else '화면 키보드 숨김')
        except queue.Empty: pass

    def poll(self):
        if self.closed: return
        self.fit_to_root()
        self.poll_keyboard()
        character = self.app.state.character
        turns = self.app.memories[character].snapshot()
        status = self.app.chat_status
        signature = (character, turns, status, self.app.chat_prompt, self.app.chat_reply, self.app.chat_error,
                     getattr(self.app, 'chat_provider', 'local'), getattr(self.app, 'chat_model', ''))
        if signature != self.signature:
            self.heading.configure(text=f'{NAMES[character]} · {provider_label(self.app)} · {getattr(self.app, "chat_model", "")}')
            self.notice.configure(text=self.provider_notice())
            lines = [f'{"나" if role == "user" else NAMES[character]}\n{text}' for role, text in turns]
            if status == 'thinking': lines.append(f'나\n{self.app.chat_prompt}\n\n응답을 작성하는 중…')
            elif status == 'error': lines.append('요청 실패\n'+self.app.chat_error)
            elif status == 'cancelled': lines.append('요청을 취소했습니다.')
            elif status == 'ready' and self.app.chat_reply and not any(role=='assistant' and text==self.app.chat_reply for role,text in turns):
                lines.append(NAMES[character]+'\n'+self.app.chat_reply)
            self.output.configure(state='normal')
            self.output.delete('1.0','end')
            self.output.insert('1.0', '\n\n'.join(lines) or '대화를 입력해 주세요. 최근 4턴은 앱 실행 중에만 기억합니다.')
            self.output.configure(state='disabled')
            self.output.see('end')
            self.send_button.configure(state='disabled' if status=='thinking' else 'normal')
            self.signature = signature
        self.after_id = self.window.after(100, self.poll)

    def close(self, cancel_request=True):
        if self.closed: return
        self.closed = True
        self.keyboard_closed.set()
        self.window.after_cancel(self.focus_id)
        if self.after_id is not None: self.window.after_cancel(self.after_id)
        if cancel_request and self.app.chat_status == 'thinking': self.cancel()
        if self.keyboard_visible or self.keyboard_opened:
            def hide():
                try: keyboard_command(False)
                except (OSError, RuntimeError, subprocess.SubprocessError): pass
            threading.Thread(target=hide, daemon=True).start()
        self.window.destroy()


class AISettingsDialog(ChatDialog):
    """Credential form. Only configure_chat receives the masked entry value."""
    def __init__(self, display):
        self.display, self.app = display, display.app
        self.closed=False;self.after_id=None
        self.keyboard_visible=False;self.keyboard_opened=False;self.keyboard_busy=False
        self.keyboard_window_state=None
        self.keyboard_closed=threading.Event();self.keyboard_results=queue.Queue()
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

    def close(self):
        super().close(cancel_request=False)
