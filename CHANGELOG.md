# Changelog

## Unreleased — SteelSeries GameSense mouse mirror

- SteelSeries 3-zone mice, such as the Aerox 5, now mirror the Chroma mouse frame through SteelSeries GG GameSense. The previous, held and next roles go to zones `one`, `two` and `three` using `context-color` handlers. The new `runtime/gamesense.py` runs on its own thread, so a slow or closed GG never blocks Razer output. It sends at most 15 events a second plus a 1 s keepalive, retries every 5 s while GG is missing, and calls `stop_game` on Stop, when Fortnite exits and on close.
- `device-profile.json` accepts `gamesense_zones` to reorder the zones or turn the mirror off with `{}`. Controller status carries a `gamesense` block, and its `physical_verified` is always false. `last_failure` keeps the most recent error after the mirror recovers.
- Tests: zone averaging and blending, handler binding, registration, release, keepalive dedupe, missing and refused GG, and profile validation (259 tests).

## 0.2.30 — Lean launch with Fortnite

- Fixed the controller's memory growth (about 3 MB/s live, 3 GB after a long session). SDK frames now go out as immediate NULL-effect-ID calls instead of a create/set/delete effect per device per frame. Unchanged device frames are skipped and reasserted once a second. If Chroma rejects immediate frames, the session falls back to stored effect IDs (`sdk_diagnostics.effect_mode`, `skipped_frames`).
- numpy's OpenBLAS and the OpenMP runtime are capped at one thread. Their worker pools spin-waited on the controller's tiny arrays and used about 3.7 CPU cores.
- The hidden controller window no longer repaints its 132 preview keys every frame. When the window is shown, only keys whose color changed are repainted.
- `state.json` is written as compact JSON every 2 s instead of indented JSON every second. It now carries `window_visible`.
- The watchdog writes `watchdog-state.json` only when something changes, plus a 30 s heartbeat. It polls every 5 s while nothing runs and every 2 s while Fortnite or the controller runs.
- The controller exits on its own 30 s after Fortnite closes. The watchdog sends the new `quit` inbox command, and the controller releases the SDK before exiting. Nothing is killed. A controller that never ran with the game, has a visible window, or is in preview or manual-test mode is left running. The next Fortnite launch starts it again.
- Tests: immediate frames, skip and reassert, effect-ID fallback, quit policy and watchdog record cadence, thread-pool cap (246 tests).

## 0.2.29 — Live emote wheel and audio response

- The emote wheel now opens when the capture lands just after the wheel has already hidden the match HUD (1.5 s grace after the last live match HUD). Menus, chat and spectating clear the grace, and the direct emote key still needs a live match HUD.
- An open wheel takes over from the DJ show: a white glyph chases around the underglow, an eight-key ring on the keyboard, the mouse rows and the Bungee columns, then the DJ show resumes when the wheel closes.
- Audio bands mix per-channel FFT magnitudes instead of averaging the stereo samples first, so out-of-phase stereo content no longer cancels to silence. Band masks are precomputed once per stream.
- Tests: wheel grace, menu reset, wheel-over-DJ priority, peripheral spinner path and the stereo band spectrum (237 tests).

## 0.2.28 — Emote wheel and shield break detection

- Keep the emote wheel active when it covers the match HUD. Clicking a selection or holding and releasing the wheel key starts DJ lighting. A wheel that has timed out no longer consumes the next click.
- Detect a shield break when the blue fill disappears and the shield row still shows an explicit zero.

## 0.2.27 — Gameplay palette and wrist-rest feedback

- Matched health, shield and four inventory rarities to locally sampled HUD pixels. The MCP effect catalog exposes the measured RGB values.
- Numeric damage leaves a receding health or shield trail on the wrist rest. A confirmed magazine refill lights all eight segments immediately and sends a glint across them.
- The emote picker uses the recorded charcoal ring and white glyph colors. A reboot prompt after elimination starts a pair of pale pulses from the middle of the wrist rest.
- Added storyboard examples of both meters, including the recorded 100 to 97 health change. Peripheral previews now include follow-through flashes.

## 0.2.26 — Match moments

- New `runtime/moments.py`, driven by HUD notices and HUD bar changes the controller already records (no game memory):
  - **Victory Royale:** 12 s of fireworks bursting around the underglow over a gold and rainbow swirl. The mouse twinkles gold and the Bungee cycles the rainbow.
  - **Knocked down:** two red siren arcs rotate around the underglow. The mouse and Bungee fade red.
  - **Eliminated:** the ring turns red and drains into the wrist-rest center over 3 s. The mouse and Bungee fade out with it.
  - **Reboot:** mint light rises from the wrist rest to the top edge.
  - **Healing and shields:** while an item is in use, the wrist rest fills left to right in its color over its use time (shields blue, heals green), with a soft tint rising behind it and a white glint when done. It draws above the low-health heartbeat so progress stays visible.
  - **Reload:** magazine segments refill along the wrist rest in the weapon's rarity color.
  - **Health damage:** a red vignette around the ring for about half a second.
  - **Shield hit:** a blue ripple spreading from the center of the grid.
- Manual previews of these events now also drive the underglow, mouse and Bungee.
- Worst-case frame with every cue stacked: about 6 ms (inside the 33 ms tick).
- Validation: 215 offline tests pass (13 new). Physical output needs confirmation on the hardware.

## 0.2.25 — Music / emote light show

- New `runtime/music.py` director, driven only by the existing loopback-audio summary (bands, bass-onset pulse, energy, treble). No tempo or song guessing; nothing recorded.
- Kicks: each bass kick sends two rings around the underglow from the wrist-rest center, meeting at the top in about 0.5 s.
- Treble: hi-hat glints along the top edge of the underglow, denser with more treble.
- Wrist rest: a center-out VU meter with a peak marker that holds 0.4 s and then falls.
- Drops: after a breakdown, a sharp energy surge fires a white underglow flash, a rainbow chase around the ring and a shockwave across the keys (8 s cooldown).
- Palettes: Neon Night, Sunset Drive, Toxic, Ice and Victory cross-fade every 16 kicks and on each drop. The bass floor follows the palette, and the palette carries over to the next emote.
- Mouse: fills rear-to-front with the music level; kicks brighten it and a drop flashes it white.
- Bungee: left arc = bass, center = mids, right arc = treble.
- Silent emotes: a dim, slow palette glow instead of a dark board.
- Emote wheel open: a bright segment spins around the underglow until you pick.
- Validation: 202 offline tests pass (16 new). Physical output needs confirmation on the hardware.

## 0.2.24 — Underglow, wrist-rest and follow-through cues

- Elimination: a gold comet laps the whole underglow ring once (1.5 s), starting and ending on the right side nearest the mouse.
- Shield break: a cyan ring cracks white at the center of the underglow and splits toward both ends (1 s).
- Storm: purple creeps in from both ends of the underglow, reaching further the longer the storm banner stays visible (full depth after 30 s). The game's circle shrink is not readable from the screen, so time in the storm stands in for it. Brief banner gaps under 3 s keep the depth; leaving the storm fades it over 1 s.
- Low health: a slow red lub-dub heartbeat on the wrist rest only, while the HUD health bar reads 1-30 in a live match (not in menus or while spectating).
- DJ / emotes: a bass floor glow around the underglow ring pulses with the music (audio pulse or the four lowest bands).
- Edit mode: a dim blueprint blue (#A7B4D1) on the wrist rest while the edit panel is open.
- Mouse and Bungee: elimination and build-placement flashes start on the underglow and finish on the mouse, then the Bungee 80 ms later (0.4 s fade). Device overrides now accept `(r, g, b, alpha)` cells that blend over the device's own frame color.
- Previews of `elimination`, `shield_break`, `storm` and `dj` now include their underglow cue.
- Validation: 186 offline tests pass (17 new). Underglow LED placement, the heartbeat's dependence on HUD health-bar accuracy, and the peripheral flashes need physical confirmation.

## 0.2.23 — Huntsman underglow and a livelier build pad

- The keyboard frame is now sent as CHROMA_CUSTOM2 (8x24 Color grid plus flagged 6x22 keys), which reaches the Huntsman Elite underglow and wrist rest without moving any key. The grid carries an ambient spread of the scene by default. If the SDK rejects the extended frame, output falls back to the 6x22 frame for the session and records the reason in `keyboard_mode`. The new `keyboard_extended` configure option switches modes by hand.
- Build placement: each confirmed placement sweeps its material across the underglow from left to right. Placements chained within 1.6 s fill a wrist-rest combo meter, which turns white-hot and pulses at five, holds for 1.4 s and fades.
- Held blueprint: the outline stays exact whitish blue (#A7B4D1). A slow scanline now travels the interior along the build path, and the interior pulses briefly when the place input lands.
- Placement shimmer: filled keys flash toward white at 70-80% progress, then hand off to the live (animated) blueprint instead of a frozen frame.
- Status reports Synapse's Chroma Apps switch for this renderer. When Synapse has switched `pythonw.exe` off, SDK calls still return 0 while nothing is shown; `razer_get_status` now explains this in `warnings`.
- Validation: 169 offline tests pass. Underglow LED placement, the extended-frame key behavior and the new build timings need physical confirmation.

## 0.2.22 — Construction follows the numpad shape

- Walls rise in rows, stairs climb from lower left to upper right, floors fill from 4 through 5 to 6, and cones close from the base corners to the peak on 8.
- Wood, brick and metal shimmer within the placed silhouette. When the same piece is still held, the final 190 ms blend into the whitish-blue outline and dimmer interior.
- The interactive keypad preview includes all twelve construction animations from the runtime renderer.

## 0.2.21 — Automatic game activation and combat motion

- Setup installs and immediately starts a hidden per-user watcher. It launches the renderer when Fortnite appears, including loading/background windows, and recovers a closed or crashed renderer without killing hung processes.
- Stop and Close release the SDK and pause only the current game instance. Start or a new Fortnite process resumes output. Fortnite exit releases lighting. HUD and input inference remain foreground-only.
- Added held-rarity magazine-refill sweeps, moving cyan shield shards and a gold elimination comet. Existing numpad edit/placement and mouse/bungee rarity layouts remain included.
- Regenerated the actual-renderer gallery with 46 effects plus 14 fire/reload rarity variants (60 entries).
- Validation: 153 tests passed; live Stop/release and watcher relaunch checks passed. Full reboot startup and clean-machine setup remain unverified. Latest physical result is still Studio lighting despite accepted SDK frames; the owner is restarting Windows to check Razer refresh.

## 0.2.20

- Match a material deduction to inputs before its first captured lower count. A later click cannot claim an earlier resource drop, including when screen processing is delayed. Confirmation cannot renew old evidence.
- Preserve the earlier saved shape when another piece is selected or clicked during confirmation. Retain later inputs for the next separate deduction, and retire earlier inputs even when a deduction is rejected.
- Expose resource confirmation votes and the first capture timestamp in MCP diagnostics; confirmed placements include input, first deduction and confirmation timestamps.
- All 145 offline tests pass, including five new placement timing regressions. Live build/edit calibration and physical output verification remain pending.

## 0.2.19

- Confirm edit cells independently. Changing or obscuring one cell darkens that cell immediately without blanking the other confirmed cells. Relighting still requires two distinct fresh agreeing captures; changing grid, losing edit context or low confidence resets the votes. MCP diagnostics include per-cell votes.
- Give wood staggered plank motion, brick stacked courses and metal a diagonal sweep. Glints soften near the end, and all animation stays inside the saved placement mask. These are design timings pending live comparison.
- Add an SDK-free interactive preview exported from the actual Python renderer, with shape/material selection, animation scrubbing and editable 2x2/3x3 masks.
- All 140 offline tests pass. Live edit polarity, HUD coverage, material colors, construction timing and physical output still need calibration.

## 0.2.18

- Connected the four build-piece bindings to distinct whitish-blue numpad silhouettes. Other numpad keys are dark while showing a build; the main hotbar row and mouse/bungee rarity layouts continue.
- Added perspective-corrected 3x3 and 2x2 edit-grid reading behind explicit CONFIRM/RESET context. Two distinct matching frames authorize lit retained cells; removed or uncertain cells are dark. Live color polarity and HUD calibration remain pending.
- Added a 0.95-second material fill/glint confined to the saved placed shape, authorized by a recent placement input and stable wood/brick/metal count deduction. Blocked clicks, unknown material and ambiguous piece changes do not authorize shimmer. Infinite-resource Creative is unsupported.
- Added build evidence to MCP gameplay diagnostics and packaged the OpenCV dependency. All 136 offline tests pass, including 15 new build/image tests. Live construction timing, rotations and arbitrary edited silhouettes outside the edit panel remain unverified or unsupported.

## 0.2.17

- Emote DJ: fractional bar edges, bass-attack blooms, treble highlights and music-driven color travel. No tempo guessing or audio recording.
- Six synthetic-spectrum/rendering regressions added; full suite: 121 passed.

- Added a brief equipped-rarity selection ripple when changing slots.
- Added the 17-key numpad wall, stair, floor and cone design and offline placement sparkle preview; live build-piece/material/placement detection remains pending.
- Sampled the on-screen stair blueprint and five spectator rarity tiles. The sampled blueprint updates the offline keypad preview; other colors remain references.

## 0.2.16

- Preserved the owner-confirmed selected-slot glow and keyboard palette following held rarity.
- Added read-only MCP device-layout reporting: installed LED maps, distinct coordinate spaces, fresh connection evidence and physical topology references.
- Retained SDK failure history and successful recovery counts while keeping failed sessions' current results empty.
- Explicit spectator banner detection isolates local camera controls from the spectated player's HUD-driven effects; live spectator validation remains pending.
- Documented the TintaView, OpenRazer and Polychromatic review and packaged the complete portable project as Fortnite Chroma Lighting. The suite now has 110 passing tests.

## 0.2.15

- Bungee neighbor colors wrap around the full left and right arcs, including the front corners. Front center stays on the held rarity.
- MCP gameplay diagnostics expose the submitted held and neighbor palettes and bungee LED allocation.
- Portable Windows setup, relative launchers and a curated source ZIP support installation on another PC.

## 0.2.14

- Added brief bungee front-center neighbor previews, superseded by the steady front arc in 0.2.15.

## 0.2.13

- Keyboard base follows held rarity; hotbar keys are brighter.
- Mouse has a held-rarity middle band between its scroll neighbors.
- Improved Mythic tile recognition and remembered gold color.
- Added native Bungee V3 Chroma output and corrected the generic custom-effect buffer size.

## 0.2.12

- Claude baseline with HUD observation, input inference, rarity overlays, emote DJ and native Chroma output.
