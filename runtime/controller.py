"""Local RGB controller. Captures screen text + default output audio, never game memory."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import json
import os
import sys
from pathlib import Path
import time
import uuid
# The frames, HUD crops and audio FFTs are tiny arrays. Multi-threaded BLAS/OpenMP
# pools only spin-wait on them (measured ~3.7 cores live), so cap them before numpy loads.
for _pool in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_pool, '1')
import tkinter as tk
from tkinter import ttk
from effects import EFFECTS, MODES, frame, compose, slot_overlay, bungee_overlay, held_rarity, lighting_summary, SelectionRipple
from gameplay import Gameplay
from builds import BuildPad, MATERIALS
from glow import Glow, follow, MOUSE_CELLS, BUNGEE_CELLS, LOW_HEALTH
from music import apply_keys
from moments import CONSUMABLE_CUES
# Manual previews that also drive the underglow / peripheral cues.
GLOW_PREVIEWS=frozenset(('elimination','shield_break','storm','dj','victory','downed','eliminated',
                         'reboot','reload','damage','shield_hit'))|CONSUMABLE_CUES.keys()
import keybinds
from hud import Observer
from output import LightingOutput
from gamesense import GameSenseMirror
from audio import Audio
from lifecycle import GamePresence, pause_for_session, paused, resume
from device_profile import PROFILE_NAME, load_profile
import appstate

ROOT = Path(os.environ.get('FORTNITE_CHROMA_HOME', str(Path(__file__).resolve().parents[1])))
STATE = ROOT / 'state.json'
COMMAND = ROOT / 'command.json'
INBOX = ROOT / 'commands'
INBOX.mkdir(exist_ok=True)
LOCK = ROOT / 'controller.lock'
U = C.windll.user32
U.GetForegroundWindow.restype = W.HWND
U.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
K = C.windll.kernel32
K.OpenProcess.restype = W.HANDLE
K.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
K.QueryFullProcessImageNameW.argtypes = [W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)]
K.CloseHandle.argtypes = [W.HANDLE]
U.GetAncestor.argtypes = [W.HWND, W.UINT]
U.GetAncestor.restype = W.HWND
U.ShowWindowAsync.argtypes = [W.HWND, C.c_int]

def request_existing_window():
    """Ask the mutex owner to show its window without launching another renderer."""
    token = uuid.uuid4().hex
    path = INBOX / f'{time.time_ns()}-{token}.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({'id': token, 'timestamp': time.time(), 'action': 'show'}))
    temp.replace(path)

def in_fortnite():
    pid = W.DWORD()
    U.GetWindowThreadProcessId(U.GetForegroundWindow(), C.byref(pid))
    handle = K.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return False
    try:
        buf = C.create_unicode_buffer(32768)
        size = W.DWORD(len(buf))
        return bool(K.QueryFullProcessImageNameW(handle, 0, buf, C.byref(size))) and Path(buf.value).name.lower() == 'fortniteclient-win64-shipping.exe'
    finally:
        K.CloseHandle(handle)

class App:
    quit_requested = False
    window_visible = False
    hwnd = None
    def __init__(self):
        self.root = tk.Tk()
        if '--background' in sys.argv:
            self.root.withdraw()
        self.root.title('Fortnite Chroma — Custom Lighting')
        self.root.configure(bg='#10151e')
        self.root.geometry('940x755')
        self.lighting = LightingOutput()
        self.audio = Audio()
        self.observer = Observer(in_fortnite)
        self.gameplay = Gameplay()
        self.build_pad = BuildPad()
        self.glow = Glow()
        self.selection_ripple = SelectionRipple()
        self.manual_mode = None
        self.chat_open = False
        self.mode = 'idle'
        self.started = time.monotonic()
        self.until = 0.
        self.manual_pending = False
        self.manual_storm = False
        self.presence = GamePresence()
        self.game_sessions = self.presence.sessions()
        self.autostart = '--start' in sys.argv
        self.output = self.autostart and not paused(ROOT, self.game_sessions)
        self.allow_preview = tk.BooleanVar(value=False)
        self.automatic = tk.BooleanVar(value=True)
        self.brightness = tk.DoubleVar(value=1.0)
        self.dj_scale = tk.DoubleVar(value=1.15)
        self.dj_decay = tk.DoubleVar(value=.22)
        self.dj_background = tk.BooleanVar(value=True)
        self.device_profile, self.profile_source, self.profile_error = load_profile(ROOT / PROFILE_NAME)
        extended_override = os.environ.get('FORTNITE_CHROMA_KEYBOARD_EXTENDED')
        self.keyboard_extended = (self.device_profile.keyboard_extended if extended_override is None
                                  else extended_override != '0')
        self.lighting.set_keyboard_extended(self.keyboard_extended)
        # SteelSeries GG mice mirror the Chroma mouse frame (previous / held / next).
        self.gamesense = GameSenseMirror(self.device_profile.gamesense_zones, self.device_profile.mouse_zones)
        for variable in (self.dj_scale, self.dj_decay):
            variable.trace_add('write', lambda *_: self.audio.configure(self.dj_scale.get(), self.dj_decay.get()))
        self.last_keys = set()
        self.last_command = 0
        self.last_save = 0
        self.hwnd = None
        self.window_visible = '--background' not in sys.argv
        self.quit_requested = False
        self.shown = [['#111111']*22 for _ in range(6)]
        self.app_flags = appstate.read_flags()
        self.app_checked = time.monotonic()
        self.acknowledged = []
        self.last_click = False
        self.last_impact = 0.
        self.pickaxe_key = tk.StringVar(value='MiddleMouse')
        self.pickaxe_selected = False
        self.last_tool_keys = set()
        self.binds, self.binds_source = keybinds.load()
        self.last_role_keys = set()
        self.harvest = tk.StringVar(value='equipped')
        self.effect_choice = tk.StringVar(value='idle')
        self.status = tk.StringVar(value='Preview ready. Start output to send lighting to Razer.')
        self.detail = tk.StringVar()
        self.active_label = tk.StringVar()
        ttk.Label(self.root,text='FORTNITE CHROMA',font=('Segoe UI',22,'bold')).pack(pady=(14,3))
        ttk.Label(self.root,text='Shields • Healing • Harvesting • Weapons • Movement • Storm • Rainbow DJ').pack()
        self.canvas = tk.Canvas(self.root,width=830,height=184,bg='#080c12',highlightthickness=0)
        self.canvas.pack(pady=12)
        self.keys = [[self.canvas.create_rectangle(8+c*37,8+r*28,40+c*37,31+r*28,fill='#111111',outline='#222a36') for c in range(22)] for r in range(6)]
        row = ttk.Frame(self.root); row.pack(pady=5)
        for mode,label in [('idle','Idle'),('mini','Mini shield'),('big','Big pot'),('slurp','Slurp Juice'),('storm','Storm'),('dj','Rainbow DJ')]:
            ttk.Button(row,text=label,command=lambda m=mode:self.select(m)).pack(side='left',padx=3)
        chooser=ttk.Frame(self.root); chooser.pack(pady=5)
        ttk.Label(chooser,text='All effects').pack(side='left',padx=5)
        ttk.Combobox(chooser,textvariable=self.effect_choice,values=MODES,state='readonly',width=25).pack(side='left')
        ttk.Button(chooser,text='Play effect',command=lambda:self.select(self.effect_choice.get())).pack(side='left',padx=5)
        harvest_row=ttk.Frame(self.root); harvest_row.pack(pady=5)
        ttk.Label(harvest_row,text='Pickaxe bursts').pack(side='left',padx=5)
        ttk.Combobox(harvest_row,textvariable=self.harvest,values=('off','equipped','held'),state='readonly',width=12).pack(side='left')
        ttk.Label(harvest_row,text='Equip key').pack(side='left',padx=5)
        ttk.Combobox(harvest_row,textvariable=self.pickaxe_key,values=('MiddleMouse','1','F','Mouse4','Mouse5'),state='readonly',width=12).pack(side='left')
        options = ttk.Frame(self.root); options.pack(pady=8)
        ttk.Checkbutton(options,text='Automatic game lighting (HUD + input)',variable=self.automatic).pack(side='left',padx=10)
        ttk.Checkbutton(options,text='Allow output outside Fortnite (test)',variable=self.allow_preview).pack(side='left',padx=10)
        controls=ttk.Frame(self.root); controls.pack()
        ttk.Button(controls,text='Start lighting output',command=self.start).pack(side='left',padx=8)
        ttk.Button(controls,text='Stop / release Razer',command=self.stop).pack(side='left',padx=8)
        ttk.Label(controls,text='Brightness').pack(side='left')
        ttk.Scale(controls,from_=.1,to=1,variable=self.brightness,length=160).pack(side='left')
        dj_controls=ttk.Frame(self.root); dj_controls.pack(pady=6)
        ttk.Label(dj_controls,text='DJ bar height').pack(side='left',padx=4)
        ttk.Scale(dj_controls,from_=.25,to=3,variable=self.dj_scale,length=110).pack(side='left')
        ttk.Label(dj_controls,text='Decay (seconds)').pack(side='left',padx=4)
        ttk.Scale(dj_controls,from_=.05,to=1.5,variable=self.dj_decay,length=110).pack(side='left')
        ttk.Checkbutton(dj_controls,text='Reactive rainbow background',variable=self.dj_background).pack(side='left',padx=8)
        ttk.Label(self.root,textvariable=self.active_label,font=('Segoe UI',12,'bold')).pack(pady=8)
        ttk.Label(self.root,textvariable=self.status,wraplength=850).pack()
        ttk.Label(self.root,textvariable=self.detail,wraplength=850).pack(pady=6)
        ttk.Button(self.root,text='Return to automatic lighting',command=lambda:self.select('idle')).pack(pady=5)
        ttk.Label(self.root,text='Automatic cues: storm, consumables, ammo, rarity, health/shield and specific notifications.').pack()
        ttk.Label(self.root,text='Pickaxe: middle click equips, left click bursts. Unknown rarity stays neutral. Emotes (B wheel, numpad, backslash) run the DJ to the music you hear. Keys 1-5: rarity. Mouse: previous / held / next. Bungee: left / held / right.').pack(pady=4)
        self.root.protocol('WM_DELETE_WINDOW',self.close)
        self.root.after(33,self.tick)
    def select(self,mode):
        self.manual_mode = mode if mode != 'idle' else None
        self.started = time.monotonic()
        self.manual_pending = bool(self.manual_mode and self.output and not self.lighting.snapshot()['initialized'])
        duration = EFFECTS[mode].duration
        self.until = self.started + duration if self.manual_mode and duration and not self.manual_pending else 0.
    def start(self):
        resume(ROOT)
        self.output = True
        self.status.set('Output armed; waiting for Fortnite to start or the test checkbox.')
    def stop(self):
        pause_for_session(ROOT, self.game_sessions)
        self.output = False
        self.lighting.update(False)
        self.gamesense.update(False)
        self.status.set('Releasing lighting to Razer.')
    def show_window(self):
        # Show the existing top-level HWND without activating it over the game.
        self.root.update_idletasks()
        hwnd = U.GetAncestor(self.root.winfo_id(), 2)  # GA_ROOT
        U.ShowWindowAsync(hwnd, 4)  # SW_SHOWNOACTIVATE also restores a minimized window.
    def tick(self):
        # Tk drops a recurring callback when it raises. A status-file reader can
        # briefly deny os.replace on Windows; that must never freeze gameplay.
        try:
            self._tick()
        except Exception:
            self.root.report_callback_exception(*sys.exc_info())
        finally:
            if self.quit_requested:
                # The watchdog asks an auto-launched controller to exit after
                # Fortnite closes; nothing stays resident between matches.
                self.close(pause=False)
            else:
                self.root.after(33, self.tick)
    def paint_keys(self, pixels):
        """Mirror the frame on the window canvas only while it can be seen."""
        if self.hwnd is None:
            self.root.update_idletasks()
            self.hwnd = U.GetAncestor(self.root.winfo_id(), 2)  # GA_ROOT
        # show_window reveals the HWND directly, so ask Windows rather than Tk.
        self.window_visible = bool(U.IsWindowVisible(self.hwnd)) and not U.IsIconic(self.hwnd)
        if not self.window_visible:
            return
        for r in range(6):
            for c in range(22):
                color='#%02x%02x%02x'%pixels[r][c]
                if self.shown[r][c]!=color:
                    self.shown[r][c]=color
                    self.canvas.itemconfig(self.keys[r][c],fill=color)
    @staticmethod
    def glow_overrides(cue, overrides):
        """Merge a Glow frame into the device override dict sent to the SDK."""
        overrides=dict(overrides or {})
        overrides['underglow']=cue['underglow']
        for device,region in (('mouse',MOUSE_CELLS),('bungee',BUNGEE_CELLS)):
            # Music cells (DJ) sit under the follow-through flash.
            if cue.get(device+'_cells'):
                overrides[device]={**(overrides.get(device) or {}),**cue[device+'_cells']}
            if cue[device]:
                rgb,alpha=cue[device]
                overrides[device]=follow(overrides.get(device),region,rgb,alpha)
        return overrides

    def _tick(self):
        now = time.monotonic()
        foreground = in_fortnite()
        sessions = self.presence.sessions(now)
        if sessions and sessions != self.game_sessions and self.autostart:
            self.start()
        self.game_sessions = sessions
        chord = U.GetAsyncKeyState(0x11)&0x8000 and U.GetAsyncKeyState(0x12)&0x8000
        pressed = {n for n in (0,1,2,3,4,5,6) if self.allow_preview.get() and chord and U.GetAsyncKeyState(ord(str(n)))&0x8000}
        for n in pressed-self.last_keys:
            if n==6:
                self.harvest.set('equipped'); self.gameplay.pickaxe=not self.gameplay.pickaxe
                continue
            mode={0:'idle',1:'mini',2:'big',3:'slurp',4:'storm',5:'dj'}[n]
            self.select('idle' if mode in ('storm','dj') and self.mode==mode else mode)
        self.last_keys=pressed
        try:
            if COMMAND.exists() and COMMAND.stat().st_mtime_ns != self.last_command:
                self.last_command=COMMAND.stat().st_mtime_ns
                cmd=json.loads(COMMAND.read_text())
                if cmd.get('mode') in MODES: self.select(cmd['mode'])
                if cmd.get('action')=='start': self.start()
                if cmd.get('action')=='stop': self.stop()
        except (OSError,ValueError): pass
        for path in sorted(INBOX.glob('*.json'))[:50]:
            try:
                cmd=json.loads(path.read_text())
                if time.time()-cmd.get('timestamp',0)>10:
                    path.unlink(missing_ok=True); continue
                if cmd.get('mode') in MODES: self.select(cmd['mode'])
                if 'brightness' in cmd: self.brightness.set(max(0,min(1,float(cmd['brightness']))))
                if 'allow_preview' in cmd: self.allow_preview.set(bool(cmd['allow_preview']))
                if 'automatic' in cmd: self.automatic.set(bool(cmd['automatic']))
                if 'dj_scale' in cmd: self.dj_scale.set(max(.25,min(3,float(cmd['dj_scale']))))
                if 'dj_decay' in cmd: self.dj_decay.set(max(.05,min(1.5,float(cmd['dj_decay']))))
                if 'dj_background' in cmd: self.dj_background.set(bool(cmd['dj_background']))
                if 'keyboard_extended' in cmd:
                    self.keyboard_extended=bool(cmd['keyboard_extended'])
                    self.lighting.set_keyboard_extended(self.keyboard_extended)
                if cmd.get('harvest') in ('off','equipped','held'): self.harvest.set(cmd['harvest'])
                if cmd.get('pickaxe_key') in ('MiddleMouse','1','F','Mouse4','Mouse5'): self.pickaxe_key.set(cmd['pickaxe_key'])
                if cmd.get('action')=='start': self.start()
                if cmd.get('action')=='stop': self.stop()
                if cmd.get('action')=='show': self.show_window()
                if cmd.get('action')=='quit': self.quit_requested=True
                self.acknowledged=(self.acknowledged+[cmd['id']])[-32:]
                self.last_save=0
                path.unlink(missing_ok=True)
            except (OSError,ValueError,KeyError):
                path.unlink(missing_ok=True)
        output_state = self.lighting.snapshot()
        if self.manual_pending and output_state['initialized']:
            self.started = now
            duration = EFFECTS[self.manual_mode].duration
            self.until = now + duration if duration else 0.
            self.manual_pending = False
        if self.until and now>self.until:
            self.manual_mode=None; self.until=0
        tool_codes={'MiddleMouse':4,'1':ord('1'),'F':ord('F'),'Mouse4':5,'Mouse5':6}
        watched=set(tool_codes.values())|{ord(str(n)) for n in range(1,7)}|{0x0D,0x1B,0x09}
        keys={code for code in watched if U.GetAsyncKeyState(code)&0x8000}
        newly=keys-self.last_tool_keys
        equip=foreground and not chord and tool_codes[self.pickaxe_key.get()] in newly
        switch=bool(newly & ({ord(str(n)) for n in range(1,7)}-{tool_codes[self.pickaxe_key.get()]}))
        if not foreground:
            self.chat_open=False
        elif 0x0D in newly:
            self.chat_open=not self.chat_open
        elif 0x1B in newly:
            self.chat_open=False
        blocked=self.chat_open or bool(keys & {0x09,0x1B}) or bool(chord)
        self.last_tool_keys=keys
        click=bool(U.GetAsyncKeyState(1)&0x8000)
        # Fortnite keybinds (ClientSettings.Sav): movement/build/edit inference.
        role_codes=set().union(*self.binds.values())
        role_keys={code for code in role_codes if U.GetAsyncKeyState(code)&0x8000} if foreground and not chord else set()
        role_new=role_keys-self.last_role_keys
        self.last_role_keys=role_keys
        moves=frozenset(role for role,codes in self.binds.items() if codes & role_new)
        switch=switch or bool(role_new & self.binds['slots'])
        equip=equip or bool(role_new & self.binds['pickaxe'])
        moving=any(U.GetAsyncKeyState(ord(k))&0x8000 for k in 'WASD')
        held=frozenset(role for role,codes in self.binds.items() if codes & role_keys)
        self.gameplay.tick(now,foreground,self.automatic.get(),self.observer.hud,
                           click,equip,switch,blocked,self.harvest.get(),moves,moving,held=held)
        self.build_pad.tick(now,self.gameplay.hud,enabled=foreground and self.automatic.get() and not self.manual_mode,
                            blocked=blocked,moves=moves,click=click,equip=equip,switch=switch)
        self.pickaxe_selected=self.gameplay.pickaxe
        overrides=None
        slot_view=None
        if self.manual_mode:
            self.selection_ripple.observe(None,now,enabled=False)
            self.mode=self.manual_mode
            pixels=frame(self.mode,now-self.started,self.audio.bands,self.brightness.get(),dj_background=self.dj_background.get(),dj_motion=self.audio.motion)
            # Previews of the underglow / peripheral cues for the events that have them.
            if self.manual_mode in GLOW_PREVIEWS:
                cue=self.glow.frame(now,self.brightness.get(),
                                    base=self.manual_mode if self.manual_mode in ('storm','dj') else 'idle',
                                    history=[{'mode':self.manual_mode,'at':self.started,'rarity':'legendary'}],
                                    motion=self.audio.motion,bands=self.audio.bands,
                                    action=(self.manual_mode,self.started))
                apply_keys(pixels,cue['keys'])
                overrides=self.glow_overrides(cue,{})
        else:
            action=self.gameplay.action
            # Build/edit feedback belongs solely to the numpad overlay.
            if action and action.mode in ('build','edit'):
                action=None
            self.mode=action.mode if action else self.gameplay.base
            slot_view=self.gameplay.slot_view(now)
            equipped_rarity=(held_rarity(slot_view) if slot_view else None)
            hud=self.gameplay.hud
            ripple_enabled=(foreground and self.output and self.automatic.get() and not blocked
                            and hud.in_match and not hud.menu and 0 <= now-hud.observed <= 1.8)
            equip_cue=self.selection_ripple.observe(slot_view,now,enabled=ripple_enabled,context=hud.spectating)
            pixels=compose(self.gameplay.base,now,action,self.audio.bands,self.brightness.get(),now,
                           dj_background=self.dj_background.get(),equipped_rarity=equipped_rarity,
                           equip_cue=equip_cue,dj_motion=self.audio.motion,slot_keys=self.device_profile.hotbar_keys)
            keyboard,mouse=slot_overlay(slot_view,now,self.brightness.get(),
                                        slot_keys=self.device_profile.hotbar_keys,
                                        mouse_zones=self.device_profile.mouse_zones)
            for (r,c),rgb in keyboard.items():
                pixels[r][c]=rgb
            if self.device_profile.build_numpad:
                for (r,c),rgb in self.build_pad.overlay(now,self.brightness.get()).items():
                    pixels[r][c]=rgb
            overrides={'mouse':mouse,'bungee':bungee_overlay(slot_view,self.brightness.get())} if slot_view else {}
            # Huntsman underglow/wrist rest (8x24 Color grid; key LEDs are unaffected):
            # storm, DJ floor, edit blueprint, low-health heartbeat, shield split,
            # build sweep, elimination comet, then mouse -> Bungee follow-through.
            fresh=0 <= now-hud.observed <= 1.8
            low=bool(fresh and hud.in_match and not hud.menu and not hud.spectating
                     and hud.health is not None and 0 < hud.health <= LOW_HEALTH)
            placed=self.build_pad.placements[-1] if self.build_pad.placements else None
            cue=self.glow.frame(now,self.brightness.get(),base=self.gameplay.base,
                                history=self.gameplay.history,low_health=low,
                                editing=self.build_pad.editing,motion=self.audio.motion,
                                bands=self.audio.bands,
                                build=self.build_pad.underglow(now,self.brightness.get()),
                                placement=(placed[0],MATERIALS[placed[1]]) if placed else None,
                                wheel_open=self.gameplay.picker_since is not None,
                                reboot_wait=foreground and self.automatic.get() and fresh and hud.reboot_wait,
                                action=(self.gameplay.action.mode,self.gameplay.action.started)
                                       if self.gameplay.action else None)
            apply_keys(pixels,cue['keys'])
            overrides=self.glow_overrides(cue,overrides)
        self.paint_keys(pixels)
        # Process presence activates the scheme even during loading or Alt-Tab.
        # HUD and input inference remain foreground-only. Closing the game releases Studio.
        stream = bool(sessions) or self.allow_preview.get()
        self.lighting.update(self.output and stream, pixels if stream else None, overrides if stream else None)
        self.gamesense.update(self.output and stream, pixels if stream else None,
                              (overrides or {}).get('mouse') if stream else None)
        phase = output_state['phase']
        if now-self.app_checked>5:
            self.app_checked=now
            self.app_flags=appstate.read_flags()
        app_problem=appstate.problem(self.app_flags)
        if app_problem and self.output:
            self.status.set(app_problem)
        elif output_state['error']:
            self.status.set('Chroma connection retry: ' + output_state['error'])
        elif phase == 'streaming':
            active = output_state['diagnostics'].get('control_active')
            if active is False:
                self.status.set('Razer is receiving frames but has not granted this app lighting control.')
            elif active is True:
                self.status.set('Razer reports this app has lighting control. Physical LEDs still need verification.')
            else:
                self.status.set('Chroma SDK is accepting frames; lighting ownership is unknown.')
        elif phase == 'holding':
            self.status.set('Chroma app stays connected; waiting for Fortnite to return to the foreground.')
        elif phase == 'starting':
            self.status.set('Connecting to Razer Chroma; controls remain available.')
        elif phase == 'off':
            self.status.set('Waiting for Fortnite to start.' if self.output else 'Output off; lighting released to Razer.')
        else:
            self.status.set('Output armed; waiting for Fortnite or the test checkbox.')
        self.active_label.set(f'Effect: {self.mode.upper()}  •  Output: {"armed" if self.output else "off"}')
        detail = self.observer.status+'\n'+self.audio.status
        if self.profile_error:
            detail += '\nUsing the default device profile. ' + self.profile_error
        self.detail.set(detail)
        # Heartbeat every 2 s (the MCP server calls it stale after 4 s); command
        # acknowledgements reset last_save so they are written at once.
        if now-self.last_save>=2:
            self.last_save=now
            data={'pid':os.getpid(),'timestamp':time.time(),'mode':self.mode,'output_armed':self.output,'foreground_fortnite':foreground,'game_running':bool(sessions),'automatic_launch':self.autostart,'sdk_initialized':output_state['initialized'],'sdk_last_result':output_state['last_result'],'sdk_diagnostics':output_state['diagnostics'],'sdk_output':output_state,'physical_verified':False,'audio':self.audio.status,'observer':self.observer.status,'observer_diagnostics':self.observer.diagnostics,'acknowledged':self.acknowledged,'allow_preview':self.allow_preview.get(),'automatic':self.automatic.get(),'brightness':self.brightness.get(),'harvest':self.harvest.get(),'pickaxe_key':self.pickaxe_key.get(),'pickaxe_selected':self.pickaxe_selected,'controller_version':'0.2.30','window_visible':self.window_visible,'keyboard_extended':self.keyboard_extended,'chroma_app':dict(self.app_flags,problem=app_problem),'keybinds':self.binds_source,'dj_settings':{'scale':self.dj_scale.get(),'decay':self.dj_decay.get(),'background':self.dj_background.get()},'audio_peak':max(self.audio.bands),'audio_motion':self.audio.motion,'manual_test':self.manual_mode,'gameplay':self.gameplay.snapshot(),'build_pad':self.build_pad.snapshot(),'lighting':lighting_summary(slot_view,self.brightness.get())}
            data['device_profile'] = {'source': self.profile_source, 'error': self.profile_error}
            data['gamesense'] = self.gamesense.snapshot()
            tmp=STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(data,separators=(',',':'))); tmp.replace(STATE)
    def close(self, pause=True):
        if pause:
            pause_for_session(ROOT, self.game_sessions)
        self.output=False
        self.lighting.close()
        self.gamesense.close()
        self.audio.stop_event.set(); self.observer.stop_event.set()
        STATE.unlink(missing_ok=True)
        self.root.destroy()

if __name__=='__main__':
    # Named mutex prevents competing controllers. Scoped to this Windows session.
    K.CreateMutexW.restype=W.HANDLE
    K.CreateMutexW.argtypes=[C.c_void_p,W.BOOL,W.LPCWSTR]
    mutex=K.CreateMutexW(None,False,'Local\\AlexFortniteChromaController')
    if K.GetLastError()==183:
        if '--background' not in sys.argv:
            request_existing_window()
        raise SystemExit(0)
    try:
        U.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    except (AttributeError,OSError):
        U.SetProcessDPIAware()
    App().root.mainloop()
