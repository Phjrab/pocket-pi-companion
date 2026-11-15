"""Native touch controls surrounding the original artwork; no hardware setup."""
import time
import tkinter as tk
from tkinter import font as tkfont

BG = '#101b2c'
PANEL = '#192a40'
TEXT = '#edf3fa'
MUTED = '#acbed4'
NAMES = {'usagi': '우사기', 'chiikawa': '치이카와', 'speaki': '스피키', 'hachiware': '하치와레', 'kurimanju': '쿠리만쥬'}
ACCENTS = {'usagi': '#f8ce62', 'chiikawa': '#efadc6', 'speaki': '#b4a0df', 'hachiware': '#96c7ed', 'kurimanju': '#a87557'}
LABELS = {'visual_mode': '캐릭터 표시', 'character': '캐릭터 변경', 'volume': '음량', 'brightness': '모니터 밝기',
          'animation': '애니메이션', 'dialogue': '대화', 'pixel': '픽셀 표현',
          'reaction': '반응 강도', 'emotion_demo': '표정 미리보기',
          'sleep_seconds': '자동 휴식', 'favorite_select': '즐겨찾기 선택',
          'favorite_play': '즐겨찾기 재생', 'screen_clean': '화면 닦기 · 15초',
          'clear_memory': '현재 대화 기억 지우기', 'windowed': '창 모드', 'quit_app': '앱 종료',
          'local_chat': 'AI 대화', 'ai_settings': 'AI 설정 · API 키'}


def layout(width, height):
    """Root coordinates, in pixels. Canvas pointer events remain canvas-local."""
    if width < 960 or height < 720:
        return None
    return {'header': (24, 16, width-48, 64),
            'scene': (24, 100, width-372, height-220),
            'caption': (24, height-104, width-372, 80),
            'panel': (width-324, 100, 300, height-124)}


class TouchUI:
    def __init__(self, display):
        self.display = display
        self.app = display.app
        root = display.root
        root.configure(bg=BG)
        families = tkfont.families(root)
        family = next((f for f in ('Noto Sans CJK KR', 'Noto Sans CJK JP', 'Apple SD Gothic Neo',
                                   'Malgun Gothic') if f in families), 'TkDefaultFont')
        self.font = (family, 16)
        self.small = (family, 12)
        self.title_font = (family, 22, 'bold')
        self.header = tk.Frame(root, bg=BG)
        self.title = tk.Label(self.header, bg=BG, fg=TEXT, font=self.title_font, anchor='w')
        self.title.pack(side='left', fill='both', expand=True)
        self.button(self.header, '앱 종료', display.close).pack(side='right', padx=(8, 0))
        self.button(self.header, '전체화면 전환', display.toggle_fullscreen).pack(side='right')
        self.panel = tk.Frame(root, bg=PANEL, padx=16, pady=12)
        self.caption = tk.Label(root, bg=PANEL, fg=TEXT, font=self.font, justify='left', anchor='w', padx=18)
        self.signature = None
        self.settings_page = 0
        self.active = False
        self.geometry = None
        self.values = {}

    def button(self, parent, text, command):
        # Pixel minimum is enforced by each container, independent of font DPI.
        holder = tk.Frame(parent, bg=PANEL, height=56)
        holder.pack_propagate(False)
        button = tk.Button(holder, text=text, command=command, font=self.font,
                           bg='#2b405b', fg=TEXT, activebackground='#405b7b',
                           activeforeground=TEXT, bd=0, highlightthickness=0, takefocus=True)
        button.configure(wraplength=244)
        button.pack(fill='both', expand=True)
        holder.control = button
        holder.configure(width=170)
        return holder

    def row(self, text, command):
        holder = self.button(self.panel, text, command)
        holder.pack(fill='x', pady=4)
        return holder.control

    def invoke(self, event):
        self.app.event(event)

    def choose(self, character):
        if self.app.clean_until:
            return
        if self.app.sleeping:
            self.app.event('cancel')
        self.app.last_input = time.monotonic()
        self.app.settings.update(character=character)
        self.app.apply_settings()

    def setting(self, key):
        self.app.selected = self.app.menu_keys.index(key)
        self.app.event('listen')
        self.signature = None

    def next_page(self):
        self.settings_page = (self.settings_page+1) % ((len(self.app.menu_keys)+5)//6)
        self.app.selected = self.settings_page*6
        self.signature = None

    def configure_changed(self, key, widget, **options):
        previous = self.values.setdefault(key, {})
        changes = {name: value for name, value in options.items()
                   if name not in previous or previous[name] != value}
        if changes:
            widget.configure(**changes)
            previous.update(changes)

    def rebuild(self):
        # Button widgets are destroyed below, so their cached options no longer apply.
        self.values = {key: value for key, value in self.values.items()
                       if not key.startswith('button:')}
        for widget in self.panel.winfo_children():
            widget.destroy()
        self.buttons = {}
        if self.app.menu:
            pages = (len(self.app.menu_keys)+5)//6
            tk.Label(self.panel, text=f'설정  {self.settings_page+1} / {pages}', bg=PANEL,
                     fg=TEXT, font=self.font).pack(anchor='w', pady=(0, 8))
            start = self.settings_page*6
            for key in self.app.menu_keys[start:start+6]:
                self.buttons[key] = self.row('', lambda k=key: self.setting(k))
            self.row('다음 설정  →', self.next_page)
            self.row('설정 닫기', lambda: self.invoke('cancel'))
        else:
            tk.Label(self.panel, text='함께할 캐릭터', bg=PANEL, fg=MUTED,
                     font=self.small).pack(anchor='w')
            characters = tk.Frame(self.panel, bg=PANEL)
            characters.pack(fill='x')
            for column in range(2):
                characters.columnconfigure(column, weight=1, uniform='characters')
            for index, (character, name) in enumerate(NAMES.items()):
                holder = self.button(characters, name, lambda c=character: self.choose(c))
                holder.grid(row=index//2, column=index%2, sticky='ew', padx=2, pady=4)
                self.buttons[character] = holder.control
            self.row('즐겨찾기 재생', lambda: self.invoke('favorite'))
            voice = bool(self.app.config.get('voice', {}).get('enabled'))
            chat = bool(getattr(self.app, 'text_chat_enabled', False))
            if chat:
                self.row('OpenAI 대화' if getattr(self.app,'chat_provider','local')=='openai' else '로컬 AI 대화', self.display.open_chat)
            else:
                self.row('음성 대화 시작' if voice else '음성 데모 · 모의 대화', lambda: self.invoke('listen'))
            self.row('취소 / 깨우기', lambda: self.invoke('cancel'))
            self.row('설정 열기', lambda: self.invoke('menu'))
            configured = bool(self.app.config.get('peripherals'))
            tk.Label(self.panel, text=('주변장치 상태는 시작 로그에서 확인' if configured else '센서 사용 안 함') +
                     (('\nOpenAI 텍스트 · API 사용료 발생 가능' if getattr(self.app,'chat_provider','local')=='openai' else '\n로컬 텍스트 · 마이크 미사용') if chat else
                      '\n로컬 음성 백엔드 설정됨' if voice else '\n데모 모드 · 마이크 / AI 미사용'),
                     bg=PANEL, fg=MUTED, font=self.small, justify='left', wraplength=264).pack(anchor='w', pady=12)

    def refresh(self, width, height):
        geometry = layout(width, height)
        active = geometry is not None
        self.app.native_scene = active
        if active != self.active:
            self.app.gestures.clear()
            self.app.menu_pointer = None
            self.display.dragging = False
            if active:
                self.display.canvas.pack_forget()
                self.display.canvas.configure(background=BG)
            else:
                self.display.canvas.place_forget()
                self.display.canvas.configure(background='black')
                self.display.canvas.pack(fill='both', expand=True)
            if not active:
                for widget in (self.header, self.panel, self.caption):
                    widget.place_forget()
            self.active = active
            self.geometry = None
        if not active:
            return False
        if geometry != self.geometry:
            for name, widget in (('header', self.header), ('panel', self.panel),
                                 ('caption', self.caption), ('scene', self.display.canvas)):
                x, y, w, h = geometry[name]
                widget.place(x=x, y=y, width=w, height=h)
            self.geometry = geometry
        self.scene_size = geometry['scene'][2:]
        if self.app.menu:
            self.settings_page = self.app.selected//6
        signature = (self.app.menu, self.settings_page, bool(getattr(self.app, 'text_chat_enabled', False)),getattr(self.app,'chat_provider','local'),tuple(self.app.menu_keys))
        if signature != self.signature:
            self.rebuild()
            self.signature = signature
        character = self.app.state.character
        accent = ACCENTS[character]
        moods = {'idle': '편안히 쉬는 중', 'listen': '듣는 중', 'think': '생각 중',
                 'speak': '이야기 중', 'touch': '반가워요', 'tilt': '기울임 반응', 'dark': '어두운 곳', 'error': '확인 필요'}
        status = '휴식 중 · 눌러서 깨우기' if self.app.sleeping else moods[self.app.state.mood.value]
        self.configure_changed('title', self.title, text=f'{NAMES[character]}  /  {status}', fg=accent)
        message = self.app.state.message if self.app.state.mood.value in ('listen', 'think', 'speak', 'error') else '톡톡 누르거나 부드럽게 쓸어 주세요.'
        if self.app.clean_until:
            message = f'화면 닦기 · {max(0, int(self.app.clean_until-time.monotonic())+1)}초 남음 · 취소 버튼으로 끝내기'
        elif getattr(self.app.renderer, 'missing_asset', False):
            message = '캐릭터 파일이 누락되었습니다. 원본 자산 경로를 확인해 주세요.'
        notice = getattr(self.display, 'visual_notice', '')
        if isinstance(notice, str) and notice:
            message = notice
        self.configure_changed('caption', self.caption, text=message, wraplength=geometry['caption'][2]-36)
        if self.app.menu:
            for key, button in self.buttons.items():
                value = self.app.settings.values.get(key, '')
                if type(value) is bool: value = '켜짐' if value else '꺼짐'
                if key == 'character': value = NAMES[character]
                if key == 'visual_mode': value = value.upper()
                if key == 'favorite_select':
                    value = self.app.settings.values[self.app.favorite_key].get(character, '없음')
                    if self.app.settings.values.get('visual_mode') == '3d':
                        value = {'wave':'손 흔들기', 'hop':'점프'}.get(value, value)
                if key == 'brightness': value = '모니터에서 조절'
                self.configure_changed('button:'+key, button, text=f'{LABELS[key]}   {value}',
                                 bg='#405b7b' if self.app.menu_keys[self.app.selected]==key else '#2b405b')
        else:
            for key, button in self.buttons.items():
                self.configure_changed('button:'+key, button, bg=accent if key == character else '#2b405b',
                                 fg=BG if key == character else TEXT)
        return True

