# WiiM View for Android

Turn an old Android phone or tablet into a big, always-on **"Now Playing" screen** for your WiiM streamer (WiiM Ultra, Pro, Amp, Mini...).

The WiiM Ultra has a nice screen, but it's small and hard to read from the couch. WiiM View shows the **song, artist and album in big letters** on any Android device next to your setup, while you keep controlling everything from the WiiM Home app, Spotify or whatever you normally use.

I kept the default view simple: just big text, readable from across the room. If you prefer album art, there's a **cover view** too (see [Views](#views)).

| Simple view (default) | Cover view |
|---|---|
| ![Simple view](docs/now-playing.png) | ![Cover view](docs/cover.png) |

## Features

- **Big, readable text.** Song, artist and album auto-size to fill the screen, one line each, and the title stays the largest. Long names don't shrink past a readable size: they scroll sideways instead, one line at a time (see [Long names](#long-names)).
- **Two views:** a simple, text-only view, and a cover view with album art, a blurred background and source / quality / volume.
- **Progress bar** at the bottom.
- **Idle screen.** When nothing is playing (or you're on a TV / HDMI / optical input, which has no track info), it shows a clock, the current source and the volume.
- **Finds your WiiM automatically.** No IP to type. If the router gives the WiiM a new address, it finds it again.
- **Runs only on the Android device.** No computer, Raspberry Pi or cloud service needed.
- **Always on.** Runs as a supervised service: if it crashes, it restarts on its own. It can also start when the phone boots.
- **Works with any source** the WiiM reports metadata for: Spotify Connect, Tidal, AirPlay, DLNA, radio...
- **One file, no dependencies.** A single Python script using only the standard library.

## Requirements

- An Android phone or tablet (Android 7 or newer) on the **same Wi-Fi network** as the WiiM.
- [Termux](https://termux.dev), a free terminal app for Android.
- Chrome (or any browser) on the Android device.
- Assumes **one WiiM** on the network. If you have more than one, see [Configuration](#configuration).

## Installation

### 1. Install Termux

Termux is **not** up to date on the Google Play Store, so get it from one of these:

- **F-Droid:** [f-droid.org/packages/com.termux](https://f-droid.org/packages/com.termux/) (recommended by the Termux team).
- **GitHub:** the official APK from [github.com/termux/termux-app/releases](https://github.com/termux/termux-app/releases). Pick the `universal` APK if you're not sure which one.
- **Uptodown:** if F-Droid won't install anything on your device (it happened to me), search for *Termux* on uptodown.com and download the APK from there. That worked.

Android will ask you to allow installing apps from your browser or file manager. Allow it.

> **Optional, to start on boot:** also install [Termux:Boot](https://f-droid.org/packages/com.termux.boot/) and open it once. It must come **from the same source as Termux** (both from F-Droid, both from GitHub, etc.), otherwise Android refuses to install it.

### 2. Run the installer

Open Termux and paste this line (long-press → **Paste**), then press Enter:

```sh
curl -fsSL https://raw.githubusercontent.com/javicane/wiim-view-android/main/install.sh | bash
```

It installs the Termux packages it needs (Python and termux-services), downloads WiiM View, registers it as a service and adds the boot script. It takes a couple of minutes and doesn't ask any questions.

### 3. Restart Termux

When it finishes, type `exit` to close Termux completely, then open it again. The service starts by itself from now on. Check it with:

```sh
sv status wiim-view
```

It should say `run: wiim-view (pid ...)`.

### 4. Open the screen

In Chrome on the same device, go to:

```
http://localhost:8080
```

Tap the screen once to go full screen (it also tries to lock landscape). That's it.

You can also open `http://<android-device-ip>:8080` from any other device on your network.

## Views

Pick a view with the address you open in Chrome. You can switch any time; nothing to reinstall.

| View | Address | Shows |
|---|---|---|
| **Simple** (default) | `http://localhost:8080` | Song, artist and album in big letters on a dark green background, and a progress bar. |
| **Cover** | `http://localhost:8080/?view=cover` | Album art, a blurred background made from the cover's colors, song / artist / album, and source, quality (bit depth / sample rate) and volume. |

Both views handle [long names](#long-names) the same way, work in landscape and portrait, and share the same idle screen:

| Long names (simple) | Long names (cover) | Nothing playing |
|---|---|---|
| ![Long names, simple view](docs/long-names.png) | ![Long names, cover view](docs/cover-long-names.png) | ![Idle screen](docs/idle.png) |

<img src="docs/cover-portrait.png" alt="Cover view in portrait" width="260">

When a source has no album art (some radio stations, for example), the cover view hides the art and centers the text.

### Long names

Song, artist and album always take one line each. Each line shrinks to fit, but only down to a size that's still readable from the couch: roughly the size at which 25 characters fill the line for the song, 20 for the artist and 30 for the album. The song always stays the largest, then the artist, then the album.

When a name doesn't fit even at that size, it shows the beginning with a fade on the right edge, and scrolls sideways like a ticker to show the rest. To keep it easy to follow, **only one line moves at a time**: the song goes all the way around once, then the artist, then the album, with a short pause between them, and then it starts again. Lines that fit stay still and are skipped.

To tweak it, edit `server.py`: `MIN_CHARS` sets the minimum size of each line (fewer characters = bigger text, more scrolling), and `scrollInTurns()` sets the speed and the pause.

**Start on boot with the cover view:** install with `VIEW=cover`:

```sh
curl -fsSL https://raw.githubusercontent.com/javicane/wiim-view-android/main/install.sh | VIEW=cover bash
```

Or edit `~/.termux/boot/wiim-view` and change the address at the end to `http://localhost:8080/?view=cover`.

## Make it a dedicated display

- **Battery:** Settings → Apps → Termux → Battery → **Unrestricted**. Without this, Android may kill Termux after a few hours.
- **Keep the Termux notification.** It holds a wake lock that keeps the service alive. Don't dismiss it.
- **Screen on:** the page asks Chrome to keep the screen on. If your device still turns it off, enable *Developer options → Stay awake* (screen stays on while charging).
- **Start on boot:** with Termux:Boot installed, the phone starts the service and opens Chrome on `http://localhost:8080` by itself after a restart. If Chrome doesn't open, give Termux the *Display over other apps* permission.
- **Battery health:** a phone that's always plugged in should be charged to 80% at most. Many phones have a *Battery protection* or *Optimized charging* setting. Otherwise, a cheap timer plug that charges a couple of hours a day works well.
- **Stand:** any phone stand works. Don't block the WiiM's ventilation if you put it on top.

## Updating

Run the installer again. It replaces `server.py` and restarts the service:

```sh
curl -fsSL https://raw.githubusercontent.com/javicane/wiim-view-android/main/install.sh | bash
```

If you installed with `VIEW=cover`, add it again when updating. Otherwise the boot script goes back to the simple view:

```sh
curl -fsSL https://raw.githubusercontent.com/javicane/wiim-view-android/main/install.sh | VIEW=cover bash
```

## Useful commands

| What | Command |
|---|---|
| Is it running? | `sv status wiim-view` |
| Restart | `sv restart wiim-view` |
| Stop / start | `sv down wiim-view` / `sv up wiim-view` |
| See the log | `tail -f $PREFIX/var/log/sv/wiim-view/current` |
| Uninstall | `curl -fsSL https://raw.githubusercontent.com/javicane/wiim-view-android/main/uninstall.sh \| bash` |

## Configuration

Edit the service file:

```sh
nano $PREFIX/var/service/wiim-view/run
```

Uncomment and set:

- `WIIM_IP=192.168.1.50` to use a fixed address instead of auto-discovery. Use this if you have **more than one WiiM**.
- `PORT=8080` to use another port.

Then run `sv restart wiim-view`.

### Preview mode

To see how a song would look without playing it, add `t` (title), `a` (artist) and `d` (album) to the URL:

```
http://localhost:8080/?t=Crimen&a=Gustavo%20Cerati&d=Ahi%20Vamos
```

For the cover view, add `view=cover` and optionally `art` (image URL), `src` (`SPOTIFY`, `TIDAL`, `AIRPLAY`...), `vol`, `bits`, `rate` and `paused`:

```
http://localhost:8080/?view=cover&t=Crimen&a=Gustavo%20Cerati&d=Ahi%20Vamos&src=TIDAL&bits=24&rate=96000&vol=30
```

Open `http://localhost:8080` without parameters to go back to the live view.

## Troubleshooting

**"Can't reach the WiiM" on the idle screen**
- Make sure the Android device and the WiiM are on the same Wi-Fi network. A "guest" network or a router with *AP / client isolation* blocks devices from seeing each other.
- Check the log: `tail -n 30 $PREFIX/var/log/sv/wiim-view/current`
- Set the IP manually (see [Configuration](#configuration)). You'll find it in WiiM Home → device settings → Network.

**`sv status` says `unable to open supervise/ok`**
The service manager hadn't picked up the service yet. Wait a few seconds and run it again. If it persists, close Termux with `exit` and reopen it.

**`sv status` says `down` or keeps restarting**
Look at the log. If it says `Address already in use`, something else is using port 8080: an old copy you started by hand (stop it with CTRL+C) or another app. Change the port if needed.

**It stops after a while**
Set Termux's battery usage to *Unrestricted* and keep its notification. Some brands (Xiaomi, Huawei, Samsung...) have extra battery killers. See [dontkillmyapp.com](https://dontkillmyapp.com) for your phone.

**Song info missing**
Some inputs (HDMI ARC, optical, line in, Bluetooth on some devices) don't carry track information. The idle screen shows the source and volume instead.

## How it works

`server.py` is a tiny web server that runs on the Android device:

1. It finds the WiiM on your network with UPnP/SSDP discovery. If that's blocked, it scans your local subnet. The address is cached in `.wiim_ip`.
2. Every 2 seconds the page asks the server for the current state, and the server queries the WiiM over its local UPnP interface (`AVTransport` and `RenderingControl`, port 49152). That's the same information the WiiM shows on its own screen.
3. The page renders it in Chrome.

Everything stays on your local network. The only outside request is the cover view loading the album art image from the URL the WiiM reports (for example Spotify's image server).

It also runs on a Raspberry Pi, Mac, Linux or Windows machine: `python3 server.py` and open `http://<that-machine-ip>:8080` from any browser.

## Credits

- Inspired by the [simple Python web app for WiiM Mini](https://www.audiosciencereview.com/forum/index.php?threads/simple-python-web-app-for-wiim-mini-display.35233/) shared on Audio Science Review.
- See also [wiim-now-playing](https://github.com/cvdlinden/wiim-now-playing) by cvdlinden, a more complete Node.js project (album art, controls, Raspberry Pi focus).

This is an unofficial community project, not affiliated with or endorsed by WiiM or Linkplay.

## License

[MIT](LICENSE)
