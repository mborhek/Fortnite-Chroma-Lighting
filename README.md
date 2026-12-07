# Fortnite Chroma Lighting

Automatic Fortnite lighting for Windows and Razer Chroma devices. Controller **0.2.30** combines held weapon rarity colors, hotbar keys, mouse neighbors, Huntsman Elite underglow and wrist-rest cues, a Mouse Bungee V3 Chroma ring, consumables, match-moment cues (Victory Royale fireworks, knocked siren, healing bar, reload, damage) and an audio-reactive emote light show (kick rings, VU wrist rest, drops, rotating palettes).

On confirmed placement, the numpad wall rises in rows, the stairs climb diagonally, the floor fills from 4 to 6, and the cone closes at 8. The material shimmer flashes as it locks in, then fades into the held blueprint when you keep the same piece selected. A held blueprint has a slow scanline across its interior and pulses when you place. Each confirmed placement sweeps its material across the keyboard underglow, and quick chains fill a combo meter along the wrist rest. [Play the numpad preview](workshop/build-renderer-preview.html).

## Gameplay lighting preview

![Animated controller output for the reboot beacon, emote wheel, magazine refill, shield loss and health loss](workshop/hud-cues.gif)

Each grid shows the Huntsman underglow with the wrist rest along the bottom. The five examples run together on a three-second loop. Regenerate the animation locally with `python tools/render_hud_preview.py`.

## Install

1. Install **64-bit Python 3.14** with the Windows Python launcher and Razer Synapse / Chroma with its SDK components enabled.
2. Download or clone this project into a permanent folder. Run **Setup Fortnite Chroma.cmd**. It creates a local Python environment, downloads the dependencies and installs and starts the automatic background watcher.
3. Open Fortnite. The watcher launches the renderer when the Fortnite game process appears, including during loading and Alt-Tab. Use **Start Fortnite Chroma.cmd** to open the controls. Gameplay inference needs a readable English match HUD in the foreground.
4. In Razer Chroma Apps, enable the main switch and this controller's pythonw.exe entry. Give it priority over competing lighting apps. Disable the built-in Fortnite integration if it overrides the custom renderer.

Clone from PowerShell in the folder where you want to keep the project.

~~~powershell
git clone https://github.com/Juicy5505/Fortnite-Chroma-Lighting.git
Set-Location Fortnite-Chroma-Lighting
& '.\Setup Fortnite Chroma.cmd'
~~~

Setup installs automatic start at Windows sign-in. Use `tools/setup.ps1 -NoAutostart` to prepare the Python environment and assistant configuration without registering a Startup shortcut. To reinstall or repair automatic startup, run the installer below.

~~~powershell
powershell -ExecutionPolicy Bypass -File tools/install_autostart.ps1
~~~

The per-user **Fortnite Chroma Automatic** Startup shortcut runs a hidden watcher. It recovers a closed or crashed renderer while Fortnite is running, without terminating a hung process. **Stop / release Razer**, or closing the controller, returns lighting to Synapse and pauses automatic output for that game instance. The next Fortnite launch resumes automatically; **Start** resumes sooner. Output releases when Fortnite exits, and a renderer the watcher saw running with the game exits on its own 30 seconds later (a visible controller window, preview or manual test keeps it open). Reopening the launcher displays the existing controller; mutexes prevent duplicate watchers and renderers. To disable automatic launch, remove the shortcut from your Windows Startup folder and end only this project's watchdog process.

## Adapt the scheme to your keyboard and mouse

Open the clone in your local AI assistant and give it this prompt.

> Follow the setup guide in README.md. Identify my keyboard and mouse models and the LEDs available through Razer Chroma. Use workshop/device-profile.example.json to create or update my local device-profile.json. Validate the mapping, apply it to the Fortnite Chroma controller, and tell me which keys and zones I should see during a match.

This controller sends Windows Razer Chroma SDK frames. Device support and the number of independently addressable LEDs depend on your hardware. Use the assistant's `razer_list_devices` and `razer_get_device_layouts` tools if available. Without MCP, the following command lists keyboard and mouse model definitions installed with the SDK.

~~~powershell
./.venv/Scripts/python.exe -c "import sys, json; sys.path.insert(0, 'runtime'); from layouts import device_layouts; print(json.dumps([d for d in device_layouts()['devices'] if d['category'] in ('keyboard','mouse')], indent=2))"
~~~

Match those definitions to the actual models shown in Synapse. Use Windows renderer-frame coordinates that are supported for the model. The SDK's installed device matrix, physical LED numbers and renderer frame can use different coordinate spaces. Where the model or mapping is uncertain, verify the LEDs before assigning a zone.

Create `device-profile.json` in the clone root using the [example profile](workshop/device-profile.example.json) as a starting point. The example preserves the stock Huntsman Elite and Mamba Elite layout. Git ignores the local file.

| Field | How to map it |
| --- | --- |
| `hotbar_keys` | Five entries in slot order. Use zero-based `[row, column]` cells in the 6×22 keyboard frame, with `null` for any unmapped slot. The selection ripple follows the mapped key. |
| `mouse_zones` | Assign distinct zero-based cells in the 9×7 mouse frame to `previous`, `held` and `next`. For a single addressable zone, populate only `held`. Three empty lists turn off the mouse rarity overlay and retain the general animations. |
| `keyboard_extended` | Set to `false` for keyboards that use the standard 6×22 frame. Keep `true` for a compatible underglow keyboard. |
| `build_numpad` | Set to `false` on keyboards without a numpad to turn off that overlay. |
| `gamesense_zones` | SteelSeries GameSense zones (`one`, `two`, `three`) for `previous`, `held` and `next`. Swap them if the zones light in the wrong order; `{}` turns the SteelSeries mirror off. See [SteelSeries mice](#steelseries-mice-through-gamesense). |

Validate the profile and restart the controller to apply it.

~~~powershell
./.venv/Scripts/python.exe runtime/device_profile.py
powershell -ExecutionPolicy Bypass -File tools/restart_background_controller.ps1
~~~

Controller status reports `device_profile.source` as `custom` when the profile loads. If the file is invalid, the controller reports the error and uses the stock layout. In a match, switch between two differently colored items and check the mapped hotbar keys and mouse zones.

### SteelSeries mice through GameSense

A SteelSeries 3-zone RGB mouse, such as the Aerox 5, can show the mouse scheme through SteelSeries GG instead of Razer Chroma. While Razer output streams, the controller also sends the Chroma mouse frame to GG's local GameSense server, whose address it reads from `%PROGRAMDATA%\SteelSeries\SteelSeries Engine 3\coreProps.json`. Each `gamesense_zones` role averages the frame cells listed for it in `mouse_zones`. The zones show the previous, held and next rarities, the follow-through flashes and the DJ cells that a Razer mouse would show. A role with no mapped cells samples the front, middle or rear third of the frame.

GG lists the integration as **Fortnite Chroma Lighting**. It sends at most 15 events a second and a keepalive every second. **Stop / release Razer** or closing the controller also releases the mouse to GG. If the controller stops without releasing, GG returns to its own lighting 5 seconds later. If GG is closed, the mirror retries every 5 seconds and Razer output carries on. GG's own Fortnite (CV GameSense) integration can compete for the same zones. Turn it off in GG if the mouse flickers between the two schemes. Controller status reports the mirror under `gamesense`. An accepted event does not prove visible LEDs. Check the zone order on the mouse and swap `gamesense_zones` if needed.

## Rarity layout

| Device region | Display |
| --- | --- |
| Keyboard animation | Held weapon rarity with action effects layered over it |
| Keyboard keys 1–5 | Each hotbar item's rarity; selected key pulses brightest |
| Mouse front / wheel | Previous item reached by scrolling up |
| Mouse middle | Currently held rarity |
| Mouse rear / logo | Next item reached by scrolling down |
| Bungee full left arc, including front-left | Previous item / scroll up |
| Bungee front center | Held rarity, steady |
| Bungee full right arc, including front-right | Next item / scroll down |

The Mamba Elite side LEDs use a 3 / 1 / 3 allocation. The held band is approximately one third of each neighbor band, the nearest LED allocation to 35%. Other mice can expose different zones.

For the Bungee V3 Chroma, the eight physical LEDs use Razer's installed matrix: left arc 7/6/5, center 0/4, right arc 1/2/3. Front center LED 4 stays on the held rarity; the adjacent front corners show the two neighbors. Rear center also shows held rarity. The diffuser can blend adjacent colors; check orientation and visibility from your seat.

Uncommon is green, Rare blue, Epic purple, Legendary orange, Mythic golden yellow and Exotic turquoise. Common or unknown items use neutral white; pickaxe uses dim white. Learned occupied neighbors wrap through the pickaxe and skip empty slots. Ambiguous or unrecognized tiles may remain unknown.

## Gameplay palette

The health and shield bars use `#2DB635` and `#0791DC`. The quickbar, held-item accents and magazine use the recorded uncommon `#6EBE14`, rare `#19A9EE`, epic `#C85CF7` and exotic `#21E6BE`. On a numeric hit, the wrist rest shows the remaining bar and the lost portion recedes over 0.45 seconds. A confirmed refill lights the full wrist-rest magazine immediately, followed by a 0.70-second glint.

## Effects and detection

The catalog has **46 renderer effects**. Six weapon classes across seven rarities give **42 class/rarity combinations**. Automatic coverage includes weapon fire, pickaxe swings, supported healing/shield items, damage, shield break, storm, emote DJ and recognized result cues. Reload completion now sends a rising magazine sweep in the held rarity, shield break scatters moving cyan shards, and elimination sends a gold comet across the keyboard. Reload detection reports an observed magazine refill, not the start of a reload. Build-piece silhouettes use local piece bindings; edit masks use visible grid cells, and material shimmer requires a resource decrease after a placement input. Movement uses local keybind inference.

The emote picker follows the recorded charcoal wheel (#2F3030) and white glyphs (#FCFDFD). After elimination, a visible reboot prompt sends two ice-white (#EDFFFF) pulses outward on the wrist rest. The beacon ends with the prompt.

Detection uses visible English HUD pixels and ordinary local input. Keybinds are read from Fortnite settings. This is inference rather than a native game event feed. Capture was calibrated at 1920×1080; rarity tests also cover scaled 1440p tiles. Other resolutions, HUD scales, languages and modes need validation. A catalog entry does not guarantee automatic detection of every corresponding mechanic.

When an explicit English **SPECTATING** banner is visible in the top-center HUD, local camera inputs no longer trigger weapon, movement or emote effects. Visible ammo, health and rarity changes still drive the spectated player's lighting. Entering or leaving spectating resets the old loadout and action comparison. Banner recognition and hotbar visibility need live spectator validation; switching between spectated players can temporarily retain the previous player's remembered rarities until fresh scans replace them.

Emote DJ uses playback audio loopback, never the microphone. Its fractional equalizer bars track 22 frequency bands. Bass attacks launch soft expanding blooms; treble adds small highlights within lit bars, and color travel follows audio energy and bass pulses. Silence stops the color travel after the pulse tail decays. This reacts to the mixed default playback endpoint, including other applications; it does not isolate an emote song or estimate its tempo. Screen pixels and audio remain in memory. The controller does not read game memory, inject code or automate gameplay. After starting, base animations continue across Alt-Tab while gameplay inference clears when Fortnite loses focus.

## Hardware and troubleshooting

The native Razer SDK receives keyboard, mouse, mousepad, headset, keypad and Chroma Link frames. Bungee output uses the generic accessory matrix discovered from Razer's installed definition. Connected families and physical zones vary; devices without individually addressable zones cannot reproduce every region.

If Studio lighting persists, check the Chroma Apps main switch, the enabled **Fortnite Chroma Custom Lighting** pythonw.exe entry, controller output and app priority. Fortnite focus gates HUD inference, not renderer activation. SDK success proves software acceptance; looking at the hardware confirms its visible layout. A registry readback does not prove that the running Razer service refreshed.

For a safe background restart:

~~~powershell
powershell -ExecutionPolicy Bypass -File tools/restart_background_controller.ps1
~~~

The helper requests SDK release and verifies the renderer process before restarting it. It does not restart Razer services or Fortnite.

## Optional assistant plugin / MCP

Setup generates local .mcp.json and mcp.json using your installation path. Register the generated **razer-local** server in an MCP client, or use the included Claude/Codex plugin manifests and skills/fortnite-chroma. The controller also works without an assistant. MCP tools inspect gameplay inference, submitted rarity palettes, app priority and SDK state, and support explicit previews.

`razer_get_device_layouts` reads installed per-LED maps without opening a second lighting session. It separates physical reference topology, Windows device matrices and generic renderer frames, and distinguishes installed metadata from fresh connection evidence. `sdk_output` in controller status retains the last failure, failure/recovery counts and last successful submission time after recovery. Neither report verifies physical output.

## Development and verification

~~~powershell
./.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_*.py'
./.venv/Scripts/python.exe tools/package_local_plugin.py
~~~

The package command writes a curated versioned ZIP beside the project and verifies every file hash. It excludes local state, logs, commands, captures, backups, generated MCP paths and environments. Upstream research headers retain their original license and provenance under research/official-wrapper.

The offline suite includes the 42 weapon and rarity combinations, mouse zones, custom device profiles, SDK buffer size, recovery history and spectator input isolation. The visible result depends on the connected hardware and Chroma Apps output control.

Implementation research from TintaView, OpenRazer and Polychromatic is documented with pinned revisions in [upstream review](skills/fortnite-chroma/references/upstream-review.md). This Windows controller continues to use the native Razer SDK; the Linux driver and frontend are reference material.

See [CHANGELOG.md](CHANGELOG.md), [the effect gallery](workshop/preview.html), and [effect provenance](workshop/EFFECT-PROVENANCE.md). This community project is not affiliated with Epic Games or Razer.

Screen color references and the numpad build/edit implementation are in [the color review](workshop/COLOR-REVIEW.md) and [the keypad map](workshop/BUILD-KEYPAD-MAP.md). Wall, stair, floor and cone previews use the sampled whitish blue. The rest of the numpad goes dark to reveal the silhouette; the main number-row hotbar, mouse and bungee keep their rarity lighting.

Wall edits map the visible 3-by-3 cells to numpad 7/8/9, 4/5/6, 1/2/3. Floor edits use four key groups around the center. Each cell needs two distinct fresh agreeing captures to light. Changing or obscuring one cell darkens that cell immediately while the other confirmed cells stay lit. Placement shimmer saves the shape at the placement input, then waits for a stable wood, brick or metal count decrease. The input must precede the first captured deduction, rather than its later confirming capture. A later piece switch cannot move or suppress that earlier shimmer. Later inputs remain available for the next separate deduction, while rejected deductions retire their earlier inputs. Wood fills in staggered planks, brick rises in courses, and metal sweeps diagonally, with glints that soften toward the end.

Open [the renderer preview](workshop/build-renderer-preview.html) to choose a shape, scrub each material animation and toggle individual edit cells without starting Fortnite or Razer. Regenerate it with `python tools/export_build_preview.py`; its frames come directly from the runtime renderer.

The build/edit path passes offline synthetic-image and state-transition checks. Live calibration is pending for cell polarity, OCR layout, orientation and construction timing. Material colors are provisional. Rotated builds and arbitrary edited silhouettes outside the visible edit grid are not recognized. Infinite-resource Creative placement cannot be confirmed through resource deduction and therefore does not shimmer. Unsupported or ambiguous views remain unknown.
