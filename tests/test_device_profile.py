import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))

from device_profile import DeviceProfile, load_profile, read_profile
from effects import compose, rarity_rgb, slot_overlay


class DeviceProfileTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'device-profile.json'

    def write_profile(self, data):
        self.path.write_text(json.dumps(data), encoding='utf-8')

    def test_example_preserves_stock_layout(self):
        self.assertEqual(read_profile(ROOT / 'workshop' / 'device-profile.example.json'), DeviceProfile())
        self.assertEqual(load_profile(self.path), (DeviceProfile(), 'default', None))

    def test_custom_hotbar_and_single_zone_mouse(self):
        self.write_profile({
            'keyboard_extended': False,
            'build_numpad': False,
            'hotbar_keys': [None, [3, 14], None, None, None],
            'mouse_zones': {'previous': [], 'held': [[7, 3]], 'next': []},
        })
        profile, source, error = load_profile(self.path)
        self.assertEqual(source, 'custom')
        self.assertIsNone(error)
        self.assertFalse(profile.keyboard_extended)
        self.assertFalse(profile.build_numpad)
        view = {
            'current': 2, 'slots': {1: 'legendary', 2: 'rare'},
            'previous': (1, 'legendary'), 'next': (0, 'pickaxe'),
        }
        keys, mouse = slot_overlay(view, 0, 1, slot_keys=profile.hotbar_keys, mouse_zones=profile.mouse_zones)
        self.assertEqual(keys, {(3, 14): rarity_rgb('rare', .96, 1)})
        self.assertEqual(mouse, {(7, 3): rarity_rgb('rare', .9, 1)})
        base = compose('idle', 0)
        ripple = compose('idle', 0, equip_cue=(2, 'rare', 0), slot_keys=profile.hotbar_keys)
        self.assertNotEqual(ripple[3][14], base[3][14])
        self.assertEqual(ripple[1][3], base[1][3])
        self.assertEqual(compose('idle', 0, equip_cue=(1, 'rare', 0), slot_keys=profile.hotbar_keys), base)

    def test_all_mouse_rarity_zones_can_be_disabled(self):
        self.write_profile({'mouse_zones': {'previous': [], 'held': [], 'next': []}})
        profile = read_profile(self.path)
        view = {'current': 1, 'slots': {1: 'rare'}, 'next': (0, 'pickaxe')}
        keys, mouse = slot_overlay(view, 0, mouse_zones=profile.mouse_zones)
        self.assertTrue(keys)
        self.assertEqual(mouse, {})

    def test_gamesense_zones_can_be_reordered_or_disabled(self):
        self.write_profile({'gamesense_zones': {'previous': 'three', 'held': 'two', 'next': 'one'}})
        self.assertEqual(read_profile(self.path).gamesense_zones, {'previous': 'three', 'held': 'two', 'next': 'one'})
        self.write_profile({'gamesense_zones': {}})
        self.assertEqual(read_profile(self.path).gamesense_zones, {})
        self.assertEqual(DeviceProfile().gamesense_zones, {'previous': 'one', 'held': 'two', 'next': 'three'})

    def test_invalid_mapping_falls_back_as_a_unit(self):
        for data in (
            {'gamesense_zones': {'held': 'four'}},
            {'gamesense_zones': {'held': 'one', 'next': 'one'}},
            {'gamesense_zones': {'front': 'one'}},
            {'gamesense_zones': ['one', 'two', 'three']},
            {'keyboard_extended': 1},
            {'hotbar_keys': [[6, 0], None, None, None, None]},
            {'hotbar_keys': [[1, 2], [1, 2], None, None, None]},
            {'mouse_zones': {'previous': [[7, 3]], 'held': [[7, 3]], 'next': []}},
            {'mouse_zones': {'previous': [[7, 3]], 'held': [], 'next': []}},
        ):
            with self.subTest(data=data):
                self.write_profile(data)
                profile, source, error = load_profile(self.path)
                self.assertEqual(profile, DeviceProfile())
                self.assertEqual(source, 'default')
                self.assertIn('device-profile.json', error)
