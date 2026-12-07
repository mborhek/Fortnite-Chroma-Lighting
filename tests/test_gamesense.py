"""SteelSeries GameSense mirror, exercised without SteelSeries GG."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))

from effects import MOUSE_ZONES, compose, rarity_rgb, slot_overlay
from gamesense import BANDS, DEFAULT_ZONES, EVENT, GAME, GameSenseMirror, discover, handlers, zone_colors


class FakeGG:
    def __init__(self, fail=0):
        self.calls = []
        self.fail = fail
        self.lock = threading.Lock()

    def post(self, address, endpoint, payload):
        with self.lock:
            if self.fail:
                self.fail -= 1
                raise ConnectionError('refused')
            self.calls.append((address, endpoint, payload))

    def endpoints(self):
        with self.lock:
            return [endpoint for _, endpoint, _ in self.calls]

    def events(self):
        with self.lock:
            return [payload for _, endpoint, payload in self.calls if endpoint == 'game_event']


class GameSenseTests(unittest.TestCase):
    def mirror(self, gg, address='127.0.0.1:61800', **kwargs):
        mirror = GameSenseMirror(address=lambda: address, post=gg.post, **kwargs)
        self.addCleanup(mirror.close)
        return mirror

    def wait_for(self, predicate):
        until = time.monotonic() + 2
        while not predicate():
            if time.monotonic() > until:
                self.fail('Mirror did not reach the expected state')
            time.sleep(.005)

    def test_discover_reads_only_a_local_address(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'coreProps.json'
            self.assertIsNone(discover(path))
            path.write_text(json.dumps({'address': '127.0.0.1:61800', 'encryptedAddress': '127.0.0.1:61809'}))
            self.assertEqual(discover(path), '127.0.0.1:61800')
            path.write_text(json.dumps({'address': '10.0.0.5:61800'}))
            self.assertIsNone(discover(path))
            path.write_text('not json')
            self.assertIsNone(discover(path))

    def test_zones_average_the_chroma_mouse_frame(self):
        view = {'current': 2, 'slots': {1: 'legendary', 2: 'rare', 3: 'epic'},
                'previous': (1, 'legendary'), 'next': (3, 'epic')}
        _, mouse = slot_overlay(view, 0, 1)
        colors = zone_colors(compose('idle', 0), mouse, dict(MOUSE_ZONES))
        self.assertEqual(colors, {'previous': rarity_rgb('legendary', .9, 1),
                                  'held': rarity_rgb('rare', .9, 1),
                                  'next': rarity_rgb('epic', .9, 1)})
        # Without mapped cells each role samples its third of the frame.
        flat = [[(30, 60, 90)] * 22 for _ in range(6)]
        self.assertEqual(zone_colors(flat, None, BANDS), {role: (30, 60, 90) for role in BANDS})
        # Translucent overrides (follow-through flashes) blend over the frame.
        flash = {cell: (255, 255, 255, .5) for cell in BANDS['held']}
        self.assertEqual(zone_colors(flat, flash, BANDS)['held'], (142, 158, 172))

    def test_handlers_bind_context_colors_to_the_profile_zones(self):
        self.assertEqual(handlers({'held': 'two'}), [{'device-type': 'rgb-3-zone', 'zone': 'two',
                                                      'mode': 'context-color', 'context-frame-key': 'held-color'}])
        self.assertEqual({h['zone'] for h in handlers(DEFAULT_ZONES)}, {'one', 'two', 'three'})

    def test_registers_streams_and_releases_on_stop(self):
        gg = FakeGG()
        mirror = self.mirror(gg)
        mirror.update(True, [[(10, 20, 30)] * 22 for _ in range(6)])
        self.wait_for(lambda: gg.events())
        self.assertEqual(gg.endpoints()[:2], ['game_metadata', 'bind_game_event'])
        event = gg.events()[0]
        self.assertEqual((event['game'], event['event']), (GAME, EVENT))
        self.assertEqual(event['data']['frame']['held-color'], {'red': 10, 'green': 20, 'blue': 30})
        self.assertEqual(mirror.snapshot()['phase'], 'streaming')
        self.assertFalse(mirror.snapshot()['physical_verified'])
        mirror.update(False)
        self.wait_for(lambda: 'stop_game' in gg.endpoints())
        self.wait_for(lambda: mirror.snapshot()['phase'] == 'off')

    def test_unchanged_frames_are_not_resent_until_keepalive(self):
        gg = FakeGG()
        mirror = self.mirror(gg)
        pixels = [[(1, 2, 3)] * 22 for _ in range(6)]
        for _ in range(20):
            mirror.update(True, pixels)
            time.sleep(.01)
        self.wait_for(lambda: gg.events())
        self.assertEqual(len(gg.events()), 1)

    def test_missing_gg_retries_without_raising(self):
        gg = FakeGG()
        mirror = self.mirror(gg, address=None)
        mirror.update(True, [[(1, 2, 3)] * 22 for _ in range(6)])
        self.wait_for(lambda: mirror.snapshot()['phase'] == 'retrying')
        self.assertIn('not running', mirror.snapshot()['last_error'])
        self.assertEqual(gg.calls, [])

    def test_refused_connection_is_reported(self):
        gg = FakeGG(fail=1)
        mirror = self.mirror(gg)
        mirror.update(True, [[(1, 2, 3)] * 22 for _ in range(6)])
        self.wait_for(lambda: mirror.snapshot()['errors'] == 1)
        self.assertEqual(mirror.snapshot()['phase'], 'retrying')
        self.assertEqual(mirror.snapshot()['last_failure']['error'], 'ConnectionError: refused')

    def test_empty_zone_map_disables_the_mirror(self):
        gg = FakeGG()
        mirror = self.mirror(gg, zones={})
        mirror.update(True, [[(1, 2, 3)] * 22 for _ in range(6)])
        self.assertTrue(mirror.close())
        self.assertEqual(gg.calls, [])
        self.assertFalse(mirror.snapshot()['enabled'])


if __name__ == '__main__':
    unittest.main()
