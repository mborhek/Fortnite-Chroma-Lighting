# Fortnite Chroma: shared agent instructions

Both Codex and Claude Code read this file. Codex reads `AGENTS.md` directly. Claude Code reads `CLAUDE.md`, which imports this file. Put shared rules here, not in `CLAUDE.md`.

For a fresh clone, follow [the install and hardware mapping guide](README.md#install). Use `device-profile.json` in the clone root for the local hardware mapping. Validate it before restarting the controller.

## Start and end of a maintenance session

1. **Start:** read `HANDOFF.md` in this folder if it exists. It holds the live task, the last verified state and the next steps. Then run `git status -sb` and `git log --oneline -3`.
2. **During:** another agent may have edited files since `HANDOFF.md` was written, so trust git and the files over the handoff. Keep unrelated dirty files. Never act under the other agent's identity.
3. **Before stopping** (usage running low, task done, or handing over): update `HANDOFF.md` so it covers:
   - what changed and the commit hashes;
   - what is verified and what is not;
   - exact next steps;
   - any new owner instructions.

   Keep it short and current. Replace stale sections; don't append a diary.

`HANDOFF.md` is local scratch and is excluded through `.git/info/exclude`. Never commit it.

## What this is

Local Fortnite lighting for Alex's Razer hardware:
- Huntsman Elite keyboard, including the underglow and wrist rest;
- Razer mouse;
- Mouse Bungee.

It is driven through the Razer Chroma SDK. It infers game state only from the screen HUD, audio and the user's own inputs. It ships as a Claude Code plugin (`.claude-plugin/`) and a Codex plugin (`.codex-plugin/`), both with the `razer-local` MCP server.

- Alex's maintenance checkout is `A:\Fortnite Chroma\fortnite-chroma`.
- Version: see `VERSION`. When bumping, update every file that carries the version: `plugin.json`, both plugin manifests, `workshop/catalog.json`, `build-keypad-map.json`, `BUILD-KEYPAD-MAP.md`, `README.md`, `skills/fortnite-chroma/SKILL.md` and the `CHANGELOG.md` entry. Also bump `controller_version` in `runtime/controller.py`.
- Sibling project: `A:\Fortnite Chroma\Fortnite-Chroma-Lighting-agent`, a Python Claude Agent SDK app (lighting design assistant) that vendors this repo's SDK layer. See its own `AGENTS.md`.
- NZXT work is parked in `A:\Fortnite Chroma\parked`. **No NZXT content in this repo.**

## Layout

| Path | Role |
|---|---|
| `runtime/controller.py` | Main loop. Brings together the HUD, gameplay, effects, glow and build pad, then calls `output.update`. |
| `runtime/sdk.py` | Razer Unicode core SDK. Loads `RzChromatic64.dll` through ctypes. A process mutex (`Local\AlexFortniteChromaSDKOutput`) gives one owner of the lighting output. `send(pixels, overrides)` handles CHROMA_CUSTOM2 keyboard frames and per-device and Bungee overrides. |
| `runtime/effects.py` | Event animations on the 6x22 key canvas, plus `device_pixels` resampling. |
| `runtime/underglow.py` | CHROMA_CUSTOM2 (type 9) frame: `Color[8][24]` plus flagged `Key[6][22]`. `compose()` takes `(r,g,b)` to replace a cell or `(r,g,b,a)` to blend over it. |
| `runtime/glow.py` | Underglow and wrist-rest cues: comet, shield split, storm creep, heartbeat, edit blueprint, DJ floor, and mouse→Bungee follow-through. |
| `runtime/moments.py` | 0.2.26 match moments: victory fireworks, knocked siren, eliminated drain, reboot rise, heal/shield progress bar, reload segments, damage vignette, shield ripple. |
| `runtime/music.py` | 0.2.25 music/emote director: kick rings, treble sparkles, wrist-rest VU, drops, rotating palettes, mouse level fill, Bungee band arcs, emote-wheel spinner. |
| `runtime/gamesense.py` | SteelSeries GG GameSense mirror. Averages the 9x7 Chroma mouse frame into previous/held/next `rgb-3-zone` context colors on its own thread. Releases with `stop_game`. |
| `runtime/server.py` | `razer-local` MCP server (stdio). |
| `runtime/watchdog.py` | Hidden supervisor started by the Windows Startup shortcut. |
| `tests/` | Offline unittest suite (246 tests at 0.2.30). |
| `workshop/` | Previews, catalogs and the build keypad map. |
| `tools/` | Packaging, release and restart helpers. `tools/storyboard.py` renders `workshop/storyboard.html` from the real cue code (`render(names)` is also used by the agent app). `tools/watch_screen.py` is the owner-requested gameplay screen watch (frames go to `%TEMP%\fortnite-chroma-watch` (outside the repo); delete them after review). |

## Commands

Run tests from the clone root with the Python environment created by Setup.

```powershell
./.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_*.py'
```

The MCP server is defined in `.mcp.json`, which is gitignored. It runs:
- interpreter: `A:/Fortnite Chroma/.venv/Scripts/python.exe`
- script: `runtime/server.py`
- environment: `FORTNITE_CHROMA_HOME=A:/Fortnite Chroma/fortnite-chroma`

## Hard rules (owner decisions; do not relax)

- **Standing approval (Alex, 11/18/2026):** pushing `main` to `origin` and restarting the lighting controller are pre-approved, including mid-game. To restart, use `tools/restart_controller.py` (or `tools/restart_background_controller.ps1`). Run the tests before pushing, and never force-push.
- **Still ask Alex first** before you:
  - create tags or GitHub releases;
  - stop or restart the watchdog;
  - stop or restart any other service.
- **Never kill or restart** Razer, Synapse, Chroma, NVIDIA, audio, Fortnite or anti-cheat processes.
- **Physical LEDs need Alex's eyes.**
  - A zero SDK return code, a changing frame hash, a passing test or a live heartbeat is not proof of visible lighting.
  - Never claim LEDs changed. State exactly what was and was not verified.
- **No game memory reads, injection or game input automation.** Screen and audio data stay in RAM. The one exception is `tools/watch_screen.py`, run only when Alex asks for a gameplay watch; delete its frames after review and never commit or upload them.
- **Razer configuration:**
  - Don't edit the live Synapse or Chroma Studio databases.
  - Change Chroma Apps only through the backed-up `razer_*` tools.
- **Previews:** run hardware previews outside Fortnite, and only when asked.
- **Plugin manifests:**
  - Never convert the Codex `marketplace.json` to the Claude format, or the reverse. The two plugin manifests stay separate.
  - Don't install the Canva CLI without approval.
- **Secrets:** never print, persist or commit credentials or tokens. If Alex pastes a key, remind them not to.
- **Commits:**
  - Commit locally when a coherent change is tested.
  - End the message with your own tool's attribution line.
- **Keep untracked files you didn't make.** Leave `recovery-latest.tmp.py` and `sdk-probe.json` alone.

## Lighting design preferences

- Build shapes are numpad-only. The blueprint color is `#A7B4D1`.
- Keep the selected-slot glow and the held-rarity keyboard color.
- Mouse zones: front = previous slot, middle = held slot, rear = next slot.
- Bungee arcs: left = previous slot, center = held slot, right = next slot.
- Razer hardware comes first. NZXT is parked.

## Known limits (be honest about these)

- **Storm:** the circle shrinking is not detectable. The storm cue uses time spent in the storm as a stand-in.
- **Low-health heartbeat:** it is only as accurate as the HUD health-bar read.
- **Underglow:** Razer does not document which Color-grid cells drive the physical underglow LEDs, so effects are spatial fields over the whole 8x24 grid.
