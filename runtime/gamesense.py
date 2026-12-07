"""Mirror the Chroma mouse frame onto SteelSeries 3-zone mice through GG GameSense.

SteelSeries GG serves GameSense on 127.0.0.1; the port is in coreProps.json.
Each mirrored role (previous / held / next) averages its cells of the 9x7
Chroma mouse frame, so the zones follow the same rarity bands, follow-through
flashes and DJ cells a Razer mouse would show. The mirror never reads game
state of its own and never edits GG settings. Accepted events are not proof
of visible LEDs.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import threading
import time
import urllib.request

from effects import device_pixels
from sdk import blend

GAME = 'FORTNITE_CHROMA'
EVENT = 'MOUSE_ZONES'
DEVICE_TYPE = 'rgb-3-zone'
ZONE_NAMES = ('one', 'two', 'three')
ROLES = ('previous', 'held', 'next')
DEFAULT_ZONES = {'previous': 'one', 'held': 'two', 'next': 'three'}
# Front, middle and rear thirds of the 9x7 frame for roles without mapped cells.
BANDS = {role: tuple((r, c) for r in range(3*i, 3*i + 3) for c in range(7))
         for i, role in enumerate(ROLES)}
MIN_INTERVAL = 1 / 15   # At most 15 lighting events per second.
KEEPALIVE = 1.0         # Resend the last colors so GG keeps the zones.
RETRY = 5.0             # GG closed or restarting: look again after this long.
TIMEOUT = 0.5


def core_props_path():
    return Path(os.environ.get('PROGRAMDATA', 'C:/ProgramData')) / 'SteelSeries' / 'SteelSeries Engine 3' / 'coreProps.json'


def discover(path=None):
    """Return GG's local GameSense address, or None when GG is not running."""
    try:
        address = json.loads(Path(path or core_props_path()).read_text(encoding='utf-8-sig'))['address']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    host = str(address).split(':')[0]
    return address if host in ('127.0.0.1', 'localhost') else None


def zone_colors(pixels, mouse_overrides, cells):
    """Average the Chroma mouse frame over each role's cells: {role: (r, g, b)}."""
    frame = device_pixels(pixels, 9, 7)
    for (r, c), value in (mouse_overrides or {}).items():
        if 0 <= r < 9 and 0 <= c < 7:
            frame[r*7 + c] = blend(frame[r*7 + c], value)
    colors = {}
    for role, role_cells in cells.items():
        samples = [frame[r*7 + c] for r, c in role_cells]
        colors[role] = tuple(round(sum(channel) / len(samples)) for channel in zip(*samples))
    return colors


def handlers(zones):
    return [{'device-type': DEVICE_TYPE, 'zone': zone, 'mode': 'context-color',
             'context-frame-key': f'{role}-color'} for role, zone in zones.items()]


class GameSenseMirror:
    """Latest-frame-wins sender on its own thread; a slow GG never blocks Razer output."""

    def __init__(self, zones=None, mouse_zones=None, *, address=discover, post=None):
        self.zones = dict(DEFAULT_ZONES if zones is None else zones)
        mouse_zones = mouse_zones or {}
        self.cells = {role: tuple(mouse_zones.get(role) or BANDS[role]) for role in self.zones}
        self._address = address
        self._post = post or self._http_post
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._condition = threading.Condition()
        self._enabled = False
        self._colors = None
        self._closing = False
        self._state = {'enabled': bool(self.zones), 'device_type': DEVICE_TYPE, 'zones': dict(self.zones),
                       'phase': 'off', 'address': None, 'registered': False, 'events_sent': 0,
                       'errors': 0, 'last_error': None, 'last_failure': None, 'last_sent_at': None, 'colors': None,
                       'physical_verified': False}
        self._thread = None
        if self.zones:
            self._thread = threading.Thread(target=self._run, name='GameSense mirror', daemon=True)
            self._thread.start()

    def update(self, enabled, pixels=None, mouse_overrides=None):
        if not self.zones:
            return
        colors = zone_colors(pixels, mouse_overrides, self.cells) if enabled and pixels is not None else None
        with self._condition:
            self._enabled = bool(enabled)
            self._colors = colors
            self._condition.notify_all()

    def snapshot(self):
        with self._condition:
            return deepcopy(self._state)

    def close(self, timeout=3):
        if self._thread is None:
            return True
        with self._condition:
            self._closing = True
            self._condition.notify_all()
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _http_post(self, address, endpoint, payload):
        request = urllib.request.Request(f'http://{address}/{endpoint}', data=json.dumps(payload).encode(),
                                         headers={'Content-Type': 'application/json'}, method='POST')
        with self._opener.open(request, timeout=TIMEOUT) as response:
            response.read()

    def _register(self, address):
        self._post(address, 'game_metadata', {'game': GAME, 'game_display_name': 'Fortnite Chroma Lighting',
                                              'developer': 'Fortnite Chroma', 'deinitialize_timer_length_ms': 5000})
        self._post(address, 'bind_game_event', {'game': GAME, 'event': EVENT, 'min_value': 0, 'max_value': 100,
                                                'value_optional': True, 'handlers': handlers(self.zones)})

    def _publish(self, **values):
        with self._condition:
            self._state.update(values)

    def _run(self):
        address = None
        sent = None
        sent_at = 0.
        retry_at = 0.
        value = 0
        while True:
            with self._condition:
                while True:
                    if self._closing:
                        break
                    now = time.monotonic()
                    wanted = self._enabled and self._colors is not None
                    if not wanted and address is None:
                        self._state['phase'] = 'off'
                        self._condition.wait()
                        continue
                    if wanted and now < retry_at:
                        self._condition.wait(retry_at - now)
                        continue
                    if wanted and self._colors == sent and now - sent_at < KEEPALIVE:
                        self._condition.wait(KEEPALIVE - (now - sent_at))
                        continue
                    if wanted and now - sent_at < MIN_INTERVAL:
                        self._condition.wait(MIN_INTERVAL - (now - sent_at))
                        continue
                    break
                closing, colors = self._closing, (self._colors if self._enabled else None)
            if closing or colors is None:
                # Release the zones to GG at once instead of waiting for its timeout.
                if address is not None:
                    try:
                        self._post(address, 'stop_game', {'game': GAME})
                    except Exception:
                        pass
                    address, sent = None, None
                    self._publish(phase='off', registered=False, colors=None)
                if closing:
                    return
                continue
            try:
                if address is None:
                    found = self._address()
                    if found is None:
                        raise ConnectionError('SteelSeries GG is not running (no coreProps.json address)')
                    self._register(found)
                    address = found
                    self._publish(address=address, registered=True)
                value = (value + 1) % 101
                frame = {f'{role}-color': {'red': rgb[0], 'green': rgb[1], 'blue': rgb[2]}
                         for role, rgb in colors.items()}
                self._post(address, 'game_event', {'game': GAME, 'event': EVENT,
                                                   'data': {'value': value, 'frame': frame}})
                sent, sent_at = colors, time.monotonic()
                with self._condition:
                    self._state.update(phase='streaming', last_error=None, last_sent_at=time.time(),
                                       events_sent=self._state['events_sent'] + 1, colors=dict(colors))
            except Exception as error:
                address, sent = None, None
                retry_at = time.monotonic() + RETRY
                # last_error clears on recovery; last_failure keeps the evidence.
                message = f'{type(error).__name__}: {error}'[:300]
                with self._condition:
                    self._state.update(phase='retrying', registered=False, last_error=message,
                                       last_failure={'at': time.time(), 'error': message},
                                       errors=self._state['errors'] + 1)
