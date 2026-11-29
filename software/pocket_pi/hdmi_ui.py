"""Native touch controls surrounding the original artwork; no hardware setup."""
import math
import time
import tkinter as tk
from tkinter import font as tkfont

from .motions import EMOTION_LABELS
from .themes import THEME_LABELS

BG = '#101b2c'
PANEL = '#192a40'
TEXT = '#edf3fa'
MUTED = '#acbed4'
NAMES = {'chiikawa': '치이카와', 'hachiware': '하치와레', 'usagi': '우사기'}
ACCENTS = {'chiikawa': '#efadc6', 'hachiware': '#96c7ed', 'usagi': '#f8ce62'}
LABELS = {'visual_mode': '캐릭터 표시', 'character': '캐릭터 변경', 'volume': '음량', 'brightness': '모니터 밝기',
          'animation': '애니메이션', 'dialogue': '대화', 'pixel': '픽셀 표현',
          'reaction': '반응 강도', 'emotion_demo': '표정 미리보기',
          'sleep_seconds': '자동 휴식', 'favorite_select': '즐겨찾기 선택',
          'favorite_play': '즐겨찾기 재생', 'screen_clean': '화면 닦기 · 15초',
          'clear_memory': '현재 대화 기억 지우기', 'windowed': '창 모드', 'quit_app': '앱 종료',
          'local_chat': 'AI 대화', 'ai_settings': 'AI 설정 · API 키'}
MOTION_CONTROLS = ('favorite_play', 'favorite_select', 'emotion_demo')


def chat_width(width):
    return min(368, max(250, width // 3), width // 2)


CHAT_STATES = {'listening': '듣는 중', 'transcribing': '음성을 글로 옮기는 중',
               'thinking': '생각 중', 'speaking': '말하는 중'}


def layout(width, height, panel_open=False, keep_sheet=False):
    """Root coordinates, in pixels. Canvas pointer events remain canvas-local."""
    if (width < 640 or height < 540) and not keep_sheet:
        return None
    margin = 24 if width >= 960 else 16
    inset = chat_width(width)
    drawer_box = (width-inset, 4, inset-4, height-8)
    if panel_open:
        width -= inset
    body = width - margin * 2
    if keep_sheet and (body < 360 or height < 440):
        body = width - 8
        bar = 84 if body < 360 else 44
        return {'header': (4, 2, body, 32), 'scene': (4, 36, body, height-bar-66),
                'caption': (4, height-bar-28, body, 24),
                'panel': (4, height-bar-2, body, bar), 'drawer': drawer_box}
    return {'header': (margin, 12, body, 64),
            'scene': (margin, 78, body, height-204),
            'caption': (margin, height-120, body, 34),
            'panel': (margin, height-80, body, 64),
            'drawer': drawer_box}


def dialogue_status(app):
    mood = app.state.mood.value
    if app.sleeping:
        return '휴식 중'
    if app.clean_until:
        return '화면 닦기'
    if app.chat_status in CHAT_STATES:
        return CHAT_STATES[app.chat_status]
    if not app.config.get('voice', {}).get('enabled') and mood in ('listen', 'think', 'speak'):
        return {'listen': '음성 데모 · 듣기', 'think': '음성 데모 · 생각', 'speak': '음성 데모 · 말하기'}[mood]
    if mood == 'idle' and app.state.emotion != 'neutral':
        return '반응 중'
    return {'idle': '준비', 'listen': '듣는 중', 'think': '생각 중', 'speak': '말하는 중',
            'touch': '반응 중', 'tilt': '기울임 반응', 'dark': '어두운 곳', 'error': '연결 확인'}[mood]


class TouchUI:
    def __init__(self, display):
        self.display = display
        self.app = display.app
        root = display.root
        root.configure(bg=BG)
        self.aqua = root.tk.call('tk', 'windowingsystem') == 'aqua'
        families = tkfont.families(root)
        family = next((f for f in ('Noto Sans CJK KR', 'Noto Sans CJK JP', 'Apple SD Gothic Neo',
                                   'Malgun Gothic') if f in families), 'TkDefaultFont')
        self.font = (family, 16)
        self.small = (family, 12)
        self.title_font = (family, 22, 'bold')
        self.header = tk.Frame(root, bg=BG)
        self.title = tk.Label(self.header, bg=BG, fg=TEXT, font=self.title_font, anchor='w')
        self.title.pack(side='left', fill='both', expand=True)
        self.context = self.button(self.header, '취소', lambda: self.invoke('cancel'), width=112)
        self.context_visible = False
        self.compact_menu_bar = tk.Frame(root, bg=BG, height=56)
        self.compact_menu_bar.pack_propagate(False)
        self.button(self.compact_menu_bar, '설정', self.open_settings, width=112).pack(side='right', fill='y')
        self.compact_menu_visible = False
        self.panel = tk.Frame(root, bg=BG)
        self.panel.rowconfigure(0, weight=1)
        self.primary = {}
        self.primary_columns = 4
        for index, (key, label, action) in enumerate((
                ('chat', '대화', self.conversation), ('reactions', '반응', lambda: self.show('reactions')),
                ('characters', '캐릭터', lambda: self.show('characters')), ('settings', '설정', self.open_settings))):
            self.panel.columnconfigure(index, weight=1, uniform='primary')
            holder = self.button(self.panel, label, action)
            holder.grid(row=0, column=index, sticky='nsew', padx=4)
            self.primary[key] = holder.control
        self.drawer = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground='#405771')
        heading = tk.Frame(self.drawer, bg=PANEL)
        heading.pack(side='top', fill='x', padx=4, pady=4)
        self.fold_button = tk.Button(heading, text='접기', font=self.small, command=self.dismiss,
                                     bg='#304662', fg=BG if self.aqua else TEXT, bd=0, padx=8, pady=7)
        self.fold_button.pack(side='right')
        self.sheet_title = tk.Label(heading, bg=PANEL, fg=TEXT, font=self.small, anchor='w')
        self.sheet_title.pack(side='left', fill='x', expand=True)
        self.drawer_canvas = tk.Canvas(self.drawer, bg=PANEL, bd=0, highlightthickness=0)
        scrollbar = tk.Scrollbar(self.drawer, command=self.drawer_canvas.yview, width=20)
        scrollbar.pack(side='right', fill='y')
        self.drawer_canvas.configure(yscrollcommand=scrollbar.set)
        self.drawer_canvas.pack(fill='both', expand=True)
        self.drawer_canvas.bind_class('ControlPanelScroll', '<Button-4>', lambda e: self.scroll(-1))
        self.drawer_canvas.bind_class('ControlPanelScroll', '<Button-5>', lambda e: self.scroll(1))
        self.drawer_canvas.bind_class('ControlPanelScroll', '<MouseWheel>', lambda e: self.scroll(-1 if e.delta > 0 else 1))
        self.content = tk.Frame(self.drawer_canvas, bg=PANEL, padx=4, pady=4)
        self.content_id = self.drawer_canvas.create_window(0, 0, window=self.content, anchor='nw')
        self.drawer_canvas.bind('<Configure>', lambda e: self.drawer_canvas.itemconfigure(self.content_id, width=e.width))
        self.content.bind('<Configure>', lambda e: self.drawer_canvas.configure(scrollregion=self.drawer_canvas.bbox('all')))
        self.drawer_columns = 2
        self.drawer_wrap = 110
        self.sheet = None
        self.app.control_panel_open = False
        self.buttons = {}
        self.caption = tk.Label(root, bg=PANEL, fg=TEXT, font=(family, 14), justify='left', anchor='w', padx=18)
        self.signature = None
        self.settings_page = 0
        self.active = False
        self.geometry = None
        self.drawer_box = None
        self.compact_scene = None
        self.controls_used = False
        self.values = {}

    def button(self, parent, text, command, width=170):
        # Pixel minimum is enforced by each container, independent of font DPI.
        holder = tk.Frame(parent, bg=PANEL, height=56)
        holder.pack_propagate(False)
        button = tk.Button(holder, text=text, command=command, font=self.font,
                           bg='#2b405b', fg=BG if self.aqua else TEXT, activebackground='#405b7b',
                           activeforeground=TEXT, bd=0, highlightthickness=0, takefocus=True)
        button.configure(wraplength=174)
        button.pack(fill='both', expand=True)
        holder.control = button
        holder.configure(width=width)
        return holder

    def scroll(self, units):
        self.drawer_canvas.yview_scroll(units, 'units')
        return 'break'

    def row(self, index, text, command):
        holder = self.button(self.content, text, command)
        holder.control.configure(font=self.small, wraplength=self.drawer_wrap)
        holder.grid(row=1+index//self.drawer_columns, column=index%self.drawer_columns, sticky='ew', padx=4, pady=3)
        return holder.control

    def arrange_primary(self, columns):
        if columns != self.primary_columns:
            for index, button in enumerate(self.primary.values()):
                used = index < columns
                self.panel.columnconfigure(index, weight=int(used), uniform='primary' if used else '')
                row, column = divmod(index, columns)
                button.master.grid_configure(row=row, column=column)
                button.configure(font=self.small if columns == 2 else self.font)
            self.panel.rowconfigure(1, weight=int(columns == 2))
            self.primary_columns = columns

    def place_compact_scene(self, width, height):
        inset = chat_width(width) if getattr(self.app, 'chat_panel_open', False) else 0
        navigation = self.controls_used and not (inset or self.app.menu or self.app.clean_until)
        visible = self.display.reference_target() is True and not self.app.menu and not navigation
        top = 56 if visible or navigation else 0
        box = (width - inset, height, top, navigation)
        if box != self.compact_scene:
            # Chromium is an X11 child of this canvas. Switching between pack
            # and place would unmap the native subtree and disturb input focus.
            self.display.canvas.place(x=0, y=top, relwidth=0, relheight=0,
                                      width=width-inset, height=max(1, height-top))
            if visible:
                self.compact_menu_bar.place(x=0, y=0, width=width-inset, height=top)
            elif self.compact_menu_visible:
                self.compact_menu_bar.place_forget()
            if navigation:
                self.arrange_primary(4)
                self.panel.place(x=0, y=0, width=width, height=top)
            else:
                self.panel.place_forget()
            self.compact_menu_visible = visible
            self.compact_scene = box

    def dismiss(self):
        if self.app.control_panel_open:
            self.app.last_input = time.monotonic()
        self.app.control_panel_open = False
        self.sheet = None
        self.app.menu = False
        self.app.gestures.clear()
        self.app.menu_pointer = None
        self.display.dragging = False

    def show(self, sheet):
        if not self.app.clean_until:
            self.dismiss()
            if self.app.chat_panel_open:
                self.display.chat_dialog.close()
            self.sheet = sheet
            self.app.control_panel_open = True
            self.app.last_input = time.monotonic()

    def open_settings(self):
        if self.app.clean_until:
            return
        if self.app.sleeping:
            self.invoke('menu')  # Wake before entering the settings menu.
        if self.active or self.sheet or self.controls_used:
            self.show('settings')
        self.app.menu = True

    def conversation(self):
        if self.app.clean_until:
            return
        self.dismiss()
        if self.app.sleeping:
            self.invoke('cancel')
        if not self.app.settings.values['dialogue']:
            self.show('conversation')
        elif self.app.text_chat_enabled:
            self.display.open_chat()
        elif self.app.config.get('voice', {}).get('enabled'):
            self.invoke('listen')
        else:
            self.show('conversation')

    def run_reaction(self, key):
        if self.app.clean_until:
            return
        if self.app.sleeping:
            self.invoke('menu')
        self.app.last_input = time.monotonic()
        if key == 'favorite_play':
            self.invoke('favorite')
        else:
            self.setting(key)

    def current_sheet(self):
        if self.app.clean_until:
            return None
        if self.app.menu:
            return 'settings'
        return None if self.sheet == 'settings' else self.sheet

    def connection_summary(self):
        if self.app.text_chat_enabled:
            provider = 'OpenAI' if self.app.chat_provider == 'openai' else '로컬 AI'
            state = {'ready': '응답 받음', 'thinking': '응답 대기', 'error': '확인 필요'}.get(
                self.app.chat_status, '사용 설정됨')
            chat = f'텍스트 대화 · {provider} · {state}'
        else:
            chat = '텍스트 대화 · 설정 필요'
        voice = ('음성 대화 · 장치 설정됨, 실연결 확인 필요'
                 if self.app.config.get('voice', {}).get('enabled')
                 else '마이크·스피커 · 음성 대화에 사용 안 함')
        status = getattr(self.app.hw, 'status', {})
        sensors = [status.get(key) for key in ('adxl345', 'bh1750') if status.get(key) not in (None, 'disabled')]
        sensor = (f'센서 · 준비 {sensors.count("ready")}개 / 확인 필요 {sum(s != "ready" for s in sensors)}개'
                  if sensors else '센서 · 사용 안 함')
        return '\n'.join((chat, voice, sensor))

    def invoke(self, event):
        self.app.event(event)
        self.display.retire_outdated_reference()

    def choose(self, character):
        if self.app.clean_until or character not in NAMES:
            return
        if self.app.sleeping:
            self.app.event('menu')
        self.app.last_input = time.monotonic()
        if self.app.state.character != character:
            self.app.settings.update(character=character)
            self.app.apply_settings()
            self.display.retire_outdated_reference()

    def setting(self, key):
        if key == 'windowed':
            self.display.toggle_fullscreen()
            return
        keep_settings = self.app.menu and key in ('favorite_play', 'emotion_demo')
        self.app.selected = self.app.menu_keys.index(key)
        self.app.change()
        if keep_settings:
            self.app.menu = True
        self.display.retire_outdated_reference()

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

    def rebuild(self, sheet, reference_mode):
        self.values = {key: value for key, value in self.values.items() if not key.startswith('button:')}
        for widget in self.content.winfo_children():
            widget.destroy()
        self.buttons = {}
        if sheet is None:
            return
        for column in range(2):
            used = column < self.drawer_columns
            self.content.columnconfigure(column, weight=int(used), uniform='drawer' if used else '')
        self.drawer_canvas.yview_moveto(0)
        pages = (len(self.app.menu_keys)+5)//6
        headings = {'settings': f'설정 {self.settings_page+1} / {pages}', 'characters': '캐릭터',
                    'reactions': '반응', 'conversation': '대화', 'connections': '연결 확인'}
        self.sheet_title.configure(text=headings[sheet])

        def add(index, key, label, callback):
            self.buttons[key] = self.row(index, label, callback)

        if sheet == 'settings':
            start = self.settings_page*6
            for index, key in enumerate(self.app.menu_keys[start:start+6]):
                add(index, key, LABELS.get(key, key), lambda k=key: self.setting(k))
            add(6, 'next_page', '다음 설정  →', self.next_page)
            add(7, 'connections', '연결 확인', lambda: self.show('connections'))
        elif sheet == 'characters':
            for index, (character, name) in enumerate(NAMES.items()):
                add(index, character, name, lambda c=character: self.choose(c))
            heading_row = 1 + math.ceil(len(NAMES) / self.drawer_columns)
            heading = tk.Label(self.content, text='배경', font=self.font, fg=TEXT, bg=PANEL, anchor='w')
            heading.grid(row=heading_row, column=0, columnspan=self.drawer_columns,
                         sticky='ew', padx=6, pady=(12, 3))
            for index, (key, label) in enumerate(THEME_LABELS.items(), start=heading_row*self.drawer_columns):
                add(index, key, label, lambda k=key: self.app.set_theme(k))
        elif sheet == 'reactions':
            actions = MOTION_CONTROLS[:2] if reference_mode else MOTION_CONTROLS
            for index, key in enumerate(actions):
                add(index, key, LABELS[key], lambda k=key: self.run_reaction(k))
            if reference_mode:
                add(2, 'settings', '표시 설정', self.open_settings)
            for index, (key, label) in enumerate(EMOTION_LABELS.items(), start=3):
                add(index, key, label, lambda k=key: self.app.preview_emotion(k))
        elif sheet == 'conversation':
            add(0, 'ai_settings', 'AI 설정', self.display.open_ai_settings)
            add(1, 'connections', '연결 확인', lambda: self.show('connections'))
            if self.app.settings.values['dialogue']:
                add(2, 'voice_demo', '음성 데모', self.start_demo)
            else:
                add(2, 'dialogue', '대화 설정', self.enable_dialogue)
        elif sheet == 'connections':
            self.connection_label = tk.Label(self.content, bg=PANEL, fg=TEXT, font=self.small,
                                             anchor='w', justify='left', wraplength=self.drawer_columns*self.drawer_wrap)
            self.connection_label.grid(row=1, column=0, columnspan=self.drawer_columns, sticky='ew', padx=4, pady=6)
            add(2, 'ai_settings', 'AI 설정', self.display.open_ai_settings)

        for widget in (self.drawer_canvas, self.content, *self.content.winfo_children(), *self.buttons.values()):
            tags = widget.bindtags()
            if isinstance(tags, tuple) and 'ControlPanelScroll' not in tags:
                widget.bindtags(('ControlPanelScroll', *tags))

        self.buttons['dismiss'] = self.fold_button

    def start_demo(self):
        self.dismiss()
        self.invoke('listen')

    def enable_dialogue(self):
        self.open_settings()
        self.app.selected = self.app.menu_keys.index('dialogue')

    def refresh(self, width, height):
        sheet = self.current_sheet()
        if sheet and self.app.chat_panel_open:
            self.display.chat_dialog.close()
        if self.app.menu and self.active and not self.sheet:
            self.sheet = 'settings'
        if self.sheet == 'settings' and not self.app.menu:
            self.sheet = None
        geometry = layout(width, height, bool(sheet or self.app.chat_panel_open),
                          keep_sheet=bool(sheet and self.sheet))
        active = geometry is not None
        control_open = bool(active and sheet)
        if self.app.control_panel_open and not control_open:
            self.app.last_input = time.monotonic()
        self.controls_used = self.controls_used or control_open
        self.app.control_panel_open = control_open
        self.app.native_scene = active
        if active != self.active:
            self.app.gestures.clear()
            self.app.menu_pointer = None
            self.display.dragging = False
            if active:
                self.display.canvas.configure(background=BG)
            else:
                self.display.canvas.configure(background='black')
            if not active:
                for widget in (self.header, self.panel, self.caption, self.drawer):
                    widget.place_forget()
            self.active = active
            self.geometry = None
            self.drawer_box = None
        if not active:
            self.place_compact_scene(width, height)
            return False
        self.compact_scene = None
        if self.compact_menu_visible:
            self.compact_menu_bar.place_forget()
            self.compact_menu_visible = False
        resized = geometry != self.geometry
        if resized:
            for name, widget in (('header', self.header), ('panel', self.panel),
                                 ('caption', self.caption), ('scene', self.display.canvas)):
                x, y, w, h = geometry[name]
                widget.place(x=x, y=y, relwidth=0, relheight=0, width=w, height=h)
            columns = 2 if geometry['panel'][3] == 84 else 4
            self.arrange_primary(columns)
            self.geometry = geometry
        self.scene_size = geometry['scene'][2:]
        drawer_width = geometry['drawer'][2]
        columns = 2 if drawer_width >= 300 else 1
        wrap = max(60, (drawer_width-32)//columns-16)
        if sheet and columns == self.drawer_columns and wrap != self.drawer_wrap:
            for button in self.buttons.values():
                button.configure(wraplength=wrap)
            if self.signature and self.signature[0] == 'connections':
                self.connection_label.configure(wraplength=columns * wrap)
        self.drawer_columns, self.drawer_wrap = columns, wrap
        reference_mode = self.display.reference_target() is True
        if sheet == 'settings':
            self.settings_page = self.app.selected//6
        signature = (sheet, self.settings_page, tuple(self.app.menu_keys), self.app.settings.values['dialogue'],
                     reference_mode, columns)
        if signature != self.signature:
            self.rebuild(sheet, reference_mode)
            if sheet is None:
                self.drawer.place_forget()
                self.drawer_box = None
            self.signature = signature
            resized = True
        if sheet is not None:
            x, y, w, height = geometry['drawer']
            box = (x, y, w, height)
            if box != self.drawer_box:
                self.drawer.place(x=x, y=y, width=w, height=height)
                self.drawer.lift()
                self.drawer_box = box

        character = self.app.state.character
        accent = ACCENTS[character]
        status = dialogue_status(self.app)
        title = f'{NAMES[character]}  ·  {status}'
        reference_visible = getattr(self.display, 'reference_presenting', False) is True
        if reference_visible:
            title += '  /  원본 ASCII' if self.app.settings.values['animation'] else '  /  원본 ASCII 정지'
        self.configure_changed('title', self.title, text=title, fg=accent)
        for key, button in self.primary.items():
            highlighted = key == sheet or (not sheet and key == 'chat')
            self.configure_changed('primary:'+key, button, bg=accent if highlighted else '#2b405b',
                                   fg=BG if highlighted or self.aqua else TEXT, state='disabled' if self.app.clean_until else 'normal')
        mood = self.app.state.mood.value
        context = bool(self.app.sleeping or self.app.clean_until or mood in ('listen', 'think', 'speak'))
        if context != self.context_visible:
            if context:
                self.context.pack(side='right')
            else:
                self.context.pack_forget()
            self.context_visible = context
        if context:
            self.configure_changed('context', self.context.control, text='깨우기' if self.app.sleeping else '취소')

        message = '' if reference_visible else '캐릭터를 톡톡 누르거나 부드럽게 쓸어 보세요.'
        if self.app.chat_status == 'thinking':
            message = '텍스트 응답을 기다리고 있어요.'
        elif mood == 'error':
            message = self.app.state.message
        elif mood in ('listen', 'think', 'speak'):
            if self.app.config.get('voice', {}).get('enabled'):
                message = {'listen': '목소리를 듣고 있어요.', 'think': '답변을 준비하고 있어요.',
                           'speak': self.app.state.message}[mood]
            else:
                message = '음성 대화 화면을 미리 보고 있어요.'
        if self.app.clean_until:
            message = f'{max(0, math.ceil(self.app.clean_until-time.monotonic()))}초 남음 · 취소 버튼으로 끝내기'
        elif getattr(self.app.renderer, 'missing_asset', False):
            message = '캐릭터 파일이 누락되었습니다. 원본 자산 경로를 확인해 주세요.'
        notice = getattr(self.display, 'visual_notice', '')
        reference_failed = reference_mode and getattr(self.display, 'failed_reference_character', None) == character
        if isinstance(notice, str) and notice and (not context or reference_failed and not self.app.clean_until):
            message = notice
        self.configure_changed('caption', self.caption, text=message, wraplength=geometry['caption'][2]-32)
        # The one-line idle hint takes less room. Longer replies and errors
        # expand upward, preserving the action bar and keeping output legible.
        _, caption_y, _, caption_h = geometry['caption']
        requested_height = self.caption.winfo_reqheight()
        caption_h_new = caption_h if caption_h < 34 else min(82, max(caption_h, requested_height))
        box = (caption_y + caption_h - caption_h_new, caption_h_new)
        if resized or getattr(self, 'caption_box', None) != box:
            self.caption.place_configure(y=box[0], height=box[1])
            self.caption.lift()
            if sheet is not None:
                self.drawer.lift()
            self.caption_box = box
        if sheet == 'settings':
            for key in self.app.menu_keys[self.settings_page*6:self.settings_page*6+6]:
                button = self.buttons[key]
                value = self.app.settings.values.get(key, '')
                if type(value) is bool: value = '켜짐' if value else '꺼짐'
                if key == 'character': value = NAMES[character]
                if key == 'visual_mode': value = value.upper()
                if key == 'favorite_select':
                    value = self.app.settings.values[self.app.favorite_key].get(character, '없음')
                    if self.app.settings.values.get('visual_mode') == '3d':
                        value = {'wave':'손 흔들기', 'hop':'점프'}.get(value, value)
                if key == 'brightness': value = '모니터에서 조절'
                disabled = reference_mode and key == 'emotion_demo'
                if disabled:
                    value = '원본 ASCII에서 사용 안 함'
                label = '전체화면 전환' if key == 'windowed' else LABELS.get(key, key)
                self.configure_changed('button:'+key, button, text=f'{label}\n{value}' if value != '' else label,
                                 bg='#405b7b' if self.app.menu_keys[self.app.selected]==key else '#2b405b',
                                 state='disabled' if disabled else 'normal')
        elif sheet == 'characters':
            selected_theme = self.app.settings.values['theme']
            for key in (*NAMES, *THEME_LABELS):
                selected = key in (character, selected_theme)
                self.configure_changed('button:'+key, self.buttons[key], bg=accent if selected else '#2b405b',
                                       fg=BG if selected or self.aqua else TEXT,
                                       activebackground=accent if selected else '#405b7b',
                                       activeforeground=BG if selected else TEXT)
        elif sheet == 'connections':
            self.configure_changed('button:status', self.connection_label, text=self.connection_summary())
        elif sheet == 'reactions':
            busy = not self.app.can_preview_emotion
            for key in EMOTION_LABELS:
                selected = self.app.state.emotion == key
                self.configure_changed('button:'+key, self.buttons[key],
                                       bg=accent if selected else '#2b405b',
                                       fg=BG if selected or self.aqua else TEXT,
                                       state='disabled' if busy else 'normal')
            favorite = self.app.settings.values[self.app.favorite_key].get(character, '없음')
            self.configure_changed('button:favorite_select', self.buttons['favorite_select'],
                                   text=f'즐겨찾기 선택\n{favorite}')
        return True

