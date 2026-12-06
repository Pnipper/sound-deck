# Sound Deck

A slider panel for game audio on Windows. Turn down explosions, bring out footsteps and voices, tame harsh gunfire, widen or narrow the stereo field, clean up your mic, and switch presets automatically when a game starts.

Sound Deck changes only the sound coming out of your PC, the same way a gaming headset's equalizer does. It never reads, injects into or modifies a game. It writes one settings file for **Equalizer APO**, a free open-source audio processor that works inside Windows' own sound system.

> Some organised tournaments and leagues ban any outside audio software. For normal online play this kind of tool is standard, but check the rules if you play in an official competition.

## Screenshots

**The widget**: a slim always-on-top strip for use while you play.

<img src="docs/widget.png" alt="Sound Deck widget: footsteps buttons, dials for Master, Booms, Steps, Voices and See-through, a mini analyzer, Mic and Bypass" width="781">

**The full panel**: quick controls, the response curve, the live analyzer, game sound sliders and the 10-band equalizer.

<img src="docs/panel.png" alt="Sound Deck full panel with quick controls, response curve, analyzer, game sound sliders and equalizer" width="540">

## What you can change

| Area | Controls |
| --- | --- |
| Quick controls | Footsteps button (Off / Low / Medium / High), Bypass, mic mute, preset, Master, Enhance, Booms, Footsteps, Voices |
| Widget | A slim always-on-top strip: Footsteps Off / Low / Med / High, dials for Master, Booms, Steps, Voices and See-through, a mini analyzer, mic mute, Bypass, and ⋯ to open the full panel. It remembers where you put it. |
| Analyzer | Live LED-style spectrum with peak caps, left/right level meters with peak hold, peak and RMS readouts, clip light |
| Game sound | Booms (explosions, engines), Impact (footstep body), Voices, Footsteps (detail, reloads), Harshness (gun crack, hiss), Air (distance cues) |
| Enhance | One knob for clarity, air and width |
| Master | Level, auto headroom (prevents distortion when you boost) |
| 10-band equalizer | 31 Hz to 16 kHz |
| Stereo and space | Width 0 to 200%, balance, headphone blend (crossfeed), mono, swap left and right |
| Filters and timing | Low cut, high cut, per-side delay |
| Surround | Center, subwoofer, side and rear levels for 5.1 / 7.1 |
| Microphone | Mute; plus level, low cut, body, presence and de-ess when Equalizer APO is installed on the mic |
| 3D sound | Shortcut to Windows' built-in spatial sound (Windows Sonic) for 3D positioning in headphones |
| Presets | 8 built in (Competitive FPS, Battle Royale, Story / Cinematic, Night mode, Voice chat focus, Music, Headphone comfort, Flat), plus your own |
| Game auto-switch | Loads a preset while a game's .exe is running |
| Panel sizes | Full, Half (main sound controls) or Compact (quick controls only) |
| Add-ons | Switch extra Equalizer APO files on and off, such as a limiter for loud bangs |
| Advanced | Your own Equalizer APO lines, and a live view of the exact file being written |
| Bypass | Instantly compare against untouched sound |

## Hotkeys

These work while a game has focus.

| Keys | Does |
| --- | --- |
| Ctrl+Alt+S | Show or hide the widget |
| Ctrl+Alt+F | Footsteps button: Off → Low → Medium → High → Off |
| Ctrl+Alt+B | Bypass on or off |
| Ctrl+Alt+M | Mute or unmute your microphone |

Dials: drag up or down, or use the mouse wheel; double-click resets them (See-through goes back to fully solid). Mic mute uses Windows' own microphone mute, so it works in Discord and game chat.

The widget opens as a small Microsoft Edge (or Chrome) app window and is pinned on top of other windows. It shows over games running in **borderless** or **windowed** mode. Exclusive fullscreen hides every other window. It's an ordinary window, not something injected into the game.

## Install

1. **Install Equalizer APO** from [sourceforge.net/projects/equalizerapo](https://sourceforge.net/projects/equalizerapo/). In the Configurator that opens at the end, tick your headphones or speakers. Tick your microphone too if you want the mic sound controls (mic mute works either way). Restart your PC when it asks.
   - **Bluetooth headphones show up twice**: as "Headphones" (music and games) and "Headset … Hands-Free" (calls). Tick the **Headphones** one, or both. If Sound Deck changes nothing, this is almost always why: open **Equalizer APO Device Selector** from the Start menu to fix it.
2. **Install Python 3** from [python.org/downloads](https://www.python.org/downloads/). Tick **"Add python.exe to PATH"** during setup.
3. **Download Sound Deck**: get **Sound-Deck-…-Windows.zip** (under **Assets**) from the [latest release](https://github.com/Pnipper/sound-deck/releases/latest), then right-click it → **Extract All...** into a folder you'll keep, for example Documents.
4. **Double-click `Start Sound Deck.bat`.** The panel opens in your browser.
   - The first time, it installs two free add-ons for the analyzer (PyAudioWPatch and numpy) into a `lib` folder inside Sound Deck. If that fails, everything else still works and the analyzer shows levels only.
   - Got the **Python install manager** from python.org instead of Python itself? That's fine: Sound Deck asks it to install Python the first time.
   - Don't start it from inside the ZIP. Extract it first; Sound Deck tells you if you forget.
   - If Windows asks for administrator permission, say yes. Equalizer APO's settings live in Program Files, and writing there sometimes needs it.

5. **Optional: double-click `Create Desktop Shortcut.bat`.** It puts a **Sound Deck** shortcut with the Sound Deck logo on your desktop, so you can start it from there. The black window starts minimised.

Keep the black window open while you use the panel; closing it stops the panel. Your sound settings stay applied either way.

## How it works

- Sound Deck writes `sounddeck.txt` into Equalizer APO's config folder (normally `C:\Program Files\EqualizerAPO\config`).
- The first time it runs, it backs up your `config.txt` as `config.before-sounddeck.txt` and adds one line to it: `Include: sounddeck.txt`.
- Equalizer APO applies changes the moment the file is saved, so every slider move is heard straight away.
- The panel runs only on your PC (`127.0.0.1:8765`) and nothing is sent anywhere.

### Good to know

- Equalizer APO works per device, not per app. A slider changes everything on that output while it's on, so use presets and auto-switch for different games.
- No outside program can isolate one sound effect inside a game's mix. Sound Deck shapes the frequency ranges where those sounds live.
- Widths above 100% mix in a little inverted opposite channel. If anything sounds odd, set width back to 100%.
- There's no "4K" for audio. Sound Deck can't add detail a game never recorded, but Enhance and 3D sound make what's there clearer and easier to place.
- Auto headroom lowers the overall level by your biggest boost, so stacking boosts (footsteps button, Enhance and sliders) makes everything quieter. Turn your volume up to match.
- Auto headroom accounts for Sound Deck's own boosts, not for add-ons or custom lines.

## Uninstall or undo

Delete the `Include: sounddeck.txt` line from `config.txt`, or restore `config.before-sounddeck.txt`. Then delete the Sound Deck folder.

## Files

| File | What it is |
| --- | --- |
| `Start Sound Deck.bat` | Double-click to start |
| `Create Desktop Shortcut.bat` | Adds a Sound Deck shortcut with the logo to your desktop |
| `sounddeck.ico`, `icon.png` | The Sound Deck logo |
| `sounddeck.py` | The local server and config writer |
| `ui.html` | The panel |
| `analyzer.py` | Live spectrum and level meter (uses PyAudioWPatch and numpy when installed) |
| `addon-examples/` | Example add-ons and how to set up a loud-bang limiter |
| `state.json`, `my-presets.json` | Your settings and presets, created on first use |
| `lib/` | The analyzer add-ons, installed on first use |
| `docs/` | Screenshots for this page |

## Made by

Sound Deck is made by [Pnipper](https://github.com/Pnipper). A small credit on the widget and panel links back here.

## License

MIT
