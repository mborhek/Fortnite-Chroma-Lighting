"""Validate the optional, clone-local hardware mapping."""
import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path

from effects import MOUSE_ZONES, SLOT_KEYS
from gamesense import DEFAULT_ZONES, ROLES, ZONE_NAMES

PROFILE_NAME = 'device-profile.json'


@dataclass
class DeviceProfile:
    keyboard_extended: bool = True
    build_numpad: bool = True
    hotbar_keys: dict = field(default_factory=SLOT_KEYS.copy)
    mouse_zones: dict = field(default_factory=MOUSE_ZONES.copy)
    gamesense_zones: dict = field(default_factory=DEFAULT_ZONES.copy)


def coordinate(value, rows, columns):
    if (not isinstance(value, list) or len(value) != 2
            or any(type(component) is not int for component in value)
            or not (0 <= value[0] < rows and 0 <= value[1] < columns)):
        raise ValueError(f'Expected a [row, column] within the {rows}x{columns} frame: {value!r}')
    return tuple(value)


def read_profile(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    defaults = DeviceProfile()
    if not isinstance(data, dict) or data.keys() - vars(defaults).keys():
        raise ValueError('Expected an object with recognized device profile fields')
    extended = data.get('keyboard_extended', defaults.keyboard_extended)
    numpad = data.get('build_numpad', defaults.build_numpad)
    if type(extended) is not bool or type(numpad) is not bool:
        raise ValueError('keyboard_extended and build_numpad must be true or false')
    hotbar = defaults.hotbar_keys
    if 'hotbar_keys' in data:
        keys = data['hotbar_keys']
        if not isinstance(keys, list) or len(keys) != 5:
            raise ValueError('hotbar_keys must contain five entries, one per slot')
        hotbar = {slot: coordinate(cell, 6, 22) for slot, cell in enumerate(keys, 1) if cell is not None}
        if len(set(hotbar.values())) != len(hotbar):
            raise ValueError('Each mapped hotbar slot needs a distinct cell')
    zones = defaults.mouse_zones
    if 'mouse_zones' in data:
        zones = data['mouse_zones']
        if (not isinstance(zones, dict) or zones.keys() != defaults.mouse_zones.keys()
                or not all(isinstance(cells, list) for cells in zones.values())):
            raise ValueError('mouse_zones needs previous, held and next lists')
        zones = {role: tuple(coordinate(cell, 9, 7) for cell in cells) for role, cells in zones.items()}
        all_cells = [cell for cells in zones.values() for cell in cells]
        if len(set(all_cells)) != len(all_cells):
            raise ValueError('A mouse cell can be assigned only once')
        if all_cells and not zones['held']:
            raise ValueError('Assign a held zone when mapping mouse LEDs')
    gamesense = defaults.gamesense_zones
    if 'gamesense_zones' in data:
        gamesense = data['gamesense_zones']
        if (not isinstance(gamesense, dict) or gamesense.keys() - set(ROLES)
                or any(zone not in ZONE_NAMES for zone in gamesense.values())
                or len(set(gamesense.values())) != len(gamesense)):
            raise ValueError('gamesense_zones maps previous, held and next to distinct zones one, two or three')
    return DeviceProfile(extended, numpad, hotbar, zones, gamesense)


def load_profile(path):
    """Keep rendering with the stock layout if the local file cannot be loaded."""
    try:
        return read_profile(path), 'custom', None
    except FileNotFoundError:
        return DeviceProfile(), 'default', None
    except (OSError, ValueError) as error:
        return DeviceProfile(), 'default', f'{path.name}: {error}'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, nargs='?', default=Path(PROFILE_NAME))
    args = parser.parse_args()
    try:
        read_profile(args.path)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{args.path}: {error}\n')
    print(f'Valid device profile: {args.path}')
