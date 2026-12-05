# Add-ons

An add-on is a `.txt` file of Equalizer APO lines. Sound Deck lists every add-on it finds in:

```
C:\Program Files\EqualizerAPO\config\sounddeck-addons\
```

Each one gets an on/off switch under **Device and add-ons**. Create the folder if it doesn't exist, then copy the files there.

## Loud-bang limiter (recommended for gaming)

Equalizer APO has no limiter or compressor of its own, so this one uses a free plugin. It catches sudden loud spikes such as gunshots, explosions or a teammate yelling into a mic.

1. Download **ReaPlugs** (free, from Cockos, the makers of REAPER). Choose the **64-bit** installer and install it.
2. Open Equalizer APO's **Configuration Editor**. It's in the Start menu under Equalizer APO.
3. Click the green **+**, then **Plugins → VST plugin**, and choose `reacomp-standalone.dll` from the ReaPlugs folder.
4. Click **Open panel** and set it up. Good starting values: Ratio **8:1**, Threshold **-12 dB**, Attack **1 ms**, Release **150 ms**, and **Limit output** on. Close the panel.
5. Copy the `VSTPlugin:` line that the editor created, using the text mode button on that filter.
6. Paste it into a new file named `limiter.txt` in the `sounddeck-addons` folder, and save.
7. Remove the plugin from the Configuration Editor again and save, so it isn't applied twice.
8. In Sound Deck, switch **limiter.txt** on.

## Example included here

`extra-bass.txt` is a plain example add-on (no plugin needed) that you can copy into the folder to see how add-ons work.
