#!/usr/bin/env python3
"""WiiM View: a full-screen "Now Playing" display for WiiM streamers.

Uses only the Python standard library, so it runs anywhere Python 3 runs
(Android/Termux, Raspberry Pi, macOS, Linux, Windows).

Usage:  python3 server.py                     (finds the WiiM automatically)
        WIIM_IP=192.168.1.50 python3 server.py
        PORT=9000 python3 server.py
Then open http://localhost:8080 on the same device, or http://<this-device-ip>:8080 from another one.
"""

import html
import json
import os
import re
import socket
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", 8080))
HERE = os.path.dirname(os.path.abspath(__file__))

NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "upnp": "urn:schemas-upnp-org:metadata-1-0/upnp/",
    "song": "www.wiimu.com/song/",
    "didl": "urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/",
}


CACHE = os.path.join(HERE, ".wiim_ip")


def is_wiim(ip, timeout=3):
    try:
        url = f"http://{ip}:49152/description.xml"
        desc = urllib.request.urlopen(url, timeout=timeout).read().decode(errors="ignore")
        return "WiiM" in desc or "Linkplay" in desc
    except OSError:
        return False


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # sends nothing, just picks the network interface
        return s.getsockname()[0]
    finally:
        s.close()


def ssdp_search():
    msg = (
        "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
        'MAN: "ssdp:discover"\r\nMX: 2\r\n'
        "ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n"
    ).encode()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(3)
    try:
        s.sendto(msg, ("239.255.255.250", 1900))
        while True:
            _, addr = s.recvfrom(4096)
            if is_wiim(addr[0]):
                return addr[0]
    except OSError:
        return None
    finally:
        s.close()


def scan_subnet():
    """Fallback when SSDP is blocked (happens on some Android devices): probe every IP in the /24."""
    from concurrent.futures import ThreadPoolExecutor
    prefix = local_ip().rsplit(".", 1)[0]
    ips = [f"{prefix}.{i}" for i in range(1, 255)]
    with ThreadPoolExecutor(64) as pool:
        for ip, ok in zip(ips, pool.map(lambda ip: is_wiim(ip, timeout=1), ips)):
            if ok:
                return ip
    return None


def find_wiim():
    """Assumes a single WiiM: try the cached IP, then SSDP discovery, then a subnet scan."""
    if os.environ.get("WIIM_IP"):
        return os.environ["WIIM_IP"]
    try:
        cached = open(CACHE).read().strip()
        if cached and is_wiim(cached):
            return cached
    except OSError:
        pass
    ip = ssdp_search() or scan_subnet()
    if ip:
        with open(CACHE, "w") as f:
            f.write(ip)
    return ip


WIIM_IP = None


def soap(path, service, action, args="<InstanceID>0</InstanceID>"):
    body = (
        '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
        f'<u:{action} xmlns:u="urn:schemas-upnp-org:service:{service}:1">{args}</u:{action}>'
        "</s:Body></s:Envelope>"
    ).encode()
    req = urllib.request.Request(
        f"http://{WIIM_IP}:49152/upnp/control/{path}",
        data=body,
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPACTION": f'"urn:schemas-upnp-org:service:{service}:1#{action}"',
        },
    )
    root = ET.fromstring(urllib.request.urlopen(req, timeout=3).read())
    resp = root.find(".//{*}" + action + "Response")
    return {child.tag.split("}")[-1]: (child.text or "") for child in resp}


def to_seconds(t):
    try:
        h, m, s = (int(x) for x in t.split(":"))
        return h * 3600 + m * 60 + s
    except ValueError:
        return 0


def now_playing():
    global WIIM_IP
    try:
        return read_wiim()
    except OSError:
        # The router may have given the WiiM a new IP: look for it again
        WIIM_IP = find_wiim()
        if not WIIM_IP:
            raise
        return read_wiim()


def read_wiim():
    media = soap("rendertransport1", "AVTransport", "GetMediaInfo")
    transport = soap("rendertransport1", "AVTransport", "GetTransportInfo")
    position = soap("rendertransport1", "AVTransport", "GetPositionInfo")
    volume = soap("rendercontrol1", "RenderingControl", "GetVolume",
                  "<InstanceID>0</InstanceID><Channel>Master</Channel>")

    info = {
        "state": transport.get("CurrentTransportState", ""),
        "source": media.get("PlayMedium", ""),
        "position": to_seconds(position.get("RelTime", "0:0:0")),
        "duration": to_seconds(position.get("TrackDuration", "0:0:0")),
        "volume": int(volume.get("CurrentVolume") or 0),
    }

    meta = media.get("CurrentURIMetaData", "")
    if meta.startswith("<"):
        try:
            item = ET.fromstring(meta).find("didl:item", NS)
            get = lambda tag: html.unescape((item.findtext(tag, "", NS) or "").strip())
            info.update(
                title=get("dc:title"),
                artist=get("upnp:artist"),
                album=get("upnp:album"),
                art=get("upnp:albumArtURI"),
                bits=get("song:format_s"),
                rate=get("song:rate_hz"),
                bitrate=get("song:bitrate"),
                quality=get("song:actualQuality"),
            )
        except ET.ParseError:
            pass
    return info


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/now"):
            try:
                payload, status = json.dumps(now_playing()).encode(), 200
            except Exception as e:  # WiiM off or unreachable
                payload, status = json.dumps({"error": str(e)}).encode(), 502
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return
        page = PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *args):
        pass


PAGE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#000000">
<meta name="mobile-web-app-capable" content="yes">
<title>WiiM View</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { height: 100%; background: #000; color: #fff; overflow: hidden;
    font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }


  /* --k is set by fit(): 1 = largest size, shrinks when the text does not fit */
  main { --k: 1; position: relative; height: 100%; display: flex; align-items: center;
    justify-content: center; padding: 5vmin 6vw 13vmin; text-align: center; }
  #meta { width: 100%; max-height: 100%; overflow: hidden; display: flex; flex-direction: column;
    gap: calc(var(--k) * 3.5vmin); }
  #title, #artist, #album { --f: 1; }
  /* --min is set by fit(): the text never gets smaller than that, it scrolls instead */
  #title  { font-size: max(var(--min, 0px), calc(var(--k) * var(--f) * 24vmin)); font-weight: 800; line-height: 1.05; }
  #artist { font-size: max(var(--min, 0px), calc(var(--k) * var(--f) * 14vmin)); font-weight: 500; line-height: 1.1; }
  #album  { font-size: max(var(--min, 0px), calc(var(--k) * var(--f) * 10vmin)); opacity: .8; line-height: 1.1; }
  #artist:empty, #album:empty { display: none; }  /* source without artist / album: no leftover gap */
  #bar { position: absolute; left: 20%; right: 20%; bottom: 6vmin; height: 1.2vmin;
    border-radius: 1vmin; background: rgba(255,255,255,.2); overflow: hidden; }
  #fill { height: 100%; width: 0; background: rgba(255,255,255,.85); }
  /* Always one line each */
  #title, #artist, #album { white-space: nowrap; overflow: hidden; }
  /* Too long even at the minimum size: one line that scrolls like a train (two copies, loops seamlessly).
     Only one line moves at a time, see scrollInTurns() */
  /* Fade the right edge (there is more text); while moving, fade the left edge too */
  #meta .scroll { text-align: left;
    -webkit-mask-image: linear-gradient(90deg, #000 96%, transparent);
    mask-image: linear-gradient(90deg, #000 96%, transparent); }
  #meta .scroll.moving {
    -webkit-mask-image: linear-gradient(90deg, transparent, #000 4%, #000 96%, transparent);
    mask-image: linear-gradient(90deg, transparent, #000 4%, #000 96%, transparent); }
  .run { display: inline-block; }
  .run span { padding-right: 1.5em; }


  /* Paused / nothing playing / source without metadata (TV) */
  body.paused #meta { opacity: .5; }
  #idle { display: none; position: absolute; inset: 0; flex-direction: column;
    align-items: center; justify-content: center; gap: 3vmin; }
  body:not(.idle) { background: #0a2a1e; }
  body.idle main { display: none; }
  body.idle #idle { display: flex; }
  #clock { font-size: 22vmin; font-weight: 200; font-variant-numeric: tabular-nums; }
  #idleInfo { font-size: 5vmin; opacity: .6; text-align: center; }

  #hint { position: fixed; bottom: 2vmin; right: 3vmin; font-size: 2.4vmin; opacity: .35; }
  body.fs #hint { display: none; }

  /* ---------- Cover view (?view=cover): album art, blurred background, source / quality / volume ---------- */
  #bg, #art, #footer { display: none; }
  body.cover:not(.idle) { background: #000; }
  body.cover #bg { display: block; position: fixed; inset: -10%; background-size: cover; background-position: center;
    filter: blur(60px) brightness(.45) saturate(1.3); }
  body.cover main { justify-content: flex-start; gap: 5vmin; padding: 6vmin 6vmin 13vmin; text-align: left; }
  body.cover #art { display: block; flex: none; height: calc(100vh - 19vmin); width: calc(100vh - 19vmin);
    max-width: 45vw; max-height: 45vw; border-radius: 2vmin; object-fit: cover; background: #222;
    box-shadow: 0 2vmin 6vmin rgba(0,0,0,.6); }
  body.cover #meta { flex: 1; min-width: 0; min-height: 0; }
  body.cover #title  { font-size: max(var(--min, 0px), calc(var(--k) * var(--f) * 15vmin)); }
  body.cover #artist { font-size: max(var(--min, 0px), calc(var(--k) * var(--f) * 10vmin)); }
  body.cover #album  { font-size: max(var(--min, 0px), calc(var(--k) * var(--f) * 7.5vmin)); }
  body.cover #footer { display: flex; flex-wrap: wrap; gap: 2vmin; margin-top: 1vmin; font-size: 3.4vmin; opacity: .8; }
  body.cover .chip { border: 1px solid rgba(255,255,255,.4); border-radius: 99px; padding: .5vmin 2.2vmin; }
  body.cover #bar { left: 6vmin; right: 6vmin; }
  body.cover.noart #art { display: none; }
  body.cover.noart main { justify-content: center; text-align: center; }
  body.cover.noart #footer { justify-content: center; }
  body.cover.paused #meta { opacity: 1; }
  body.cover.paused #art { filter: grayscale(.6) brightness(.6); }
  @media (orientation: portrait) {
    body.cover main { flex-direction: column; justify-content: center; text-align: center; padding: 6vmin 6vw 13vmin; }
    body.cover #art { width: 80vw; height: 80vw; max-width: 50vh; max-height: 50vh; }
    body.cover #meta { flex: 0 1 auto; width: 100%; }
    body.cover #footer { justify-content: center; }
  }
</style>
</head>
<body class="idle">
<div id="bg"></div>
<main>
  <img id="art" alt="" onerror="setArt('')">
  <div id="meta">
    <div id="title"></div>
    <div id="artist"></div>
    <div id="album"></div>
    <div id="footer"></div>
  </div>
  <div id="bar"><div id="fill"></div></div>
</main>
<div id="idle">
  <div id="clock"></div>
  <div id="idleInfo"></div>
</div>
<div id="hint">Tap the screen to go full screen</div>

<script>
const $ = id => document.getElementById(id);
const SOURCES = { SPOTIFY: "Spotify", TIDAL: "Tidal", AIRPLAY: "AirPlay", DLNA: "DLNA",
  "HDMI": "TV (HDMI)", "OPTICAL": "Optical", "LINE-IN": "Line in", "BLUETOOTH": "Bluetooth",
  "PHONO": "Phono", "COAXIAL": "Coaxial", "USB": "USB", "RADIO-NETWORK": "Radio" };
let state = {}, lastFetch = 0, lastText = "", lastArt = null;
const params = new URLSearchParams(location.search);
const COVER = params.get("view") === "cover";
document.body.classList.toggle("cover", COVER);

// Safety cap for absurdly long metadata; anything that doesn't fit scrolls (see fit())
const MAX = 200;
const clip = t => {
  t = (t || "").trim();
  if (t.length <= MAX) return t;
  const cut = t.slice(0, MAX - 1);
  const sp = cut.lastIndexOf(" ");
  return (sp > MAX * 0.6 ? cut.slice(0, sp) : cut).replace(/[\s,.;:\-\u2013(]+$/, "") + "\u2026";
};
const sourceName = s => SOURCES[(s || "").toUpperCase()] || s || "";
const esc = t => String(t).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// Cover view: show the album art, or hide it (and the blurred background) when there is none
function setArt(url) {
  document.body.classList.toggle("noart", !url);
  $("bg").style.backgroundImage = url ? `url("${url}")` : "none";
  if (url) $("art").src = url; else $("art").removeAttribute("src");
  fit();
}

// Cover view footer: source, quality and volume
function chips(d) {
  const out = [sourceName(d.source)];
  if (d.bits && d.rate) out.push(`${Math.min(d.bits, 24)} bit / ${(d.rate / 1000).toFixed(1).replace(".0", "")} kHz`);
  else if (d.bitrate) out.push(`${d.bitrate} kbps`);
  if (d.volume != null) out.push(`Vol ${d.volume}`);
  return out.filter(Boolean).map(c => `<span class="chip">${esc(c)}</span>`).join("");
}

function render() {
  const d = state;
  const hasTrack = d.title && !d.error;
  document.body.classList.toggle("idle", !hasTrack || d.state === "STOPPED" || d.state === "NO_MEDIA_PRESENT");
  document.body.classList.toggle("paused", d.state === "PAUSED_PLAYBACK");

  if (d.error) $("idleInfo").textContent = "Can't reach the WiiM";
  else $("idleInfo").textContent = [sourceName(d.source), d.volume != null ? `Vol ${d.volume}` : ""].filter(Boolean).join(" \u00b7 ");

  if (document.body.classList.contains("idle")) { lastText = ""; return; }
  const text = [d.title, d.artist, d.album].join("|");
  if (text !== lastText) {
    lastText = text;
    $("title").dataset.text = clip(d.title);
    $("artist").dataset.text = clip(d.artist);
    $("album").dataset.text = clip(d.album);
    if (COVER) $("footer").innerHTML = chips(d);
    fit();
  }
  if (COVER) {
    const html = chips(d);
    if ($("footer").innerHTML !== html) { $("footer").innerHTML = html; fit(); }
    if ((d.art || "") !== lastArt) {
      lastArt = d.art || "";
      setArt(lastArt);
    }
  }
  progress();
}

async function poll() {
  const q = params;
  if (q.has("t")) {  // preview mode: ?t=title&a=artist&d=album (cover view also: &art=URL&src=SPOTIFY&vol=20&bits=24&rate=96000&paused)
    state = { state: q.has("paused") ? "PAUSED_PLAYBACK" : "PLAYING", title: q.get("t"), artist: q.get("a"), album: q.get("d"),
      art: q.get("art"), source: q.get("src") || "SPOTIFY", volume: q.get("vol") || 20,
      bits: q.get("bits") || 16, rate: q.get("rate") || 44100, position: 60, duration: 200 };
    lastFetch = Date.now(); render(); return;
  }
  try {
    const r = await fetch("/api/now", { cache: "no-store" });
    state = await r.json();
  } catch (e) {
    state = { error: String(e) };
  }
  lastFetch = Date.now();
  render();
}

// Minimum size of each line: the size at which this many characters fill the line.
// Lower = bigger minimum. Past that, the line stops shrinking and scrolls instead.
const MIN_CHARS = { title: 25, artist: 20, album: 30 };
const SAMPLE = "The quick brown fox jumps over the lazy dog";
const ctx = document.createElement("canvas").getContext("2d");
const px = el => parseFloat(getComputedStyle(el).fontSize);
function minPx(el) {
  const cs = getComputedStyle(el);
  ctx.font = `${cs.fontWeight} 100px ${cs.fontFamily}`;
  const charW = ctx.measureText(SAMPLE).width / SAMPLE.length / 100;  // average char width per px of font size
  return el.clientWidth / (MIN_CHARS[el.id] * charW);
}

// Two copies side by side: moving left by exactly one copy ends where it started, so it loops seamlessly
function scroll(el) {
  const t = esc(el.dataset.text);
  el.classList.add("scroll");
  el.innerHTML = `<span class="run"><span>${t}</span><span aria-hidden="true">${t}</span></span>`;
}

// One line at a time: title goes once around, then artist, then album, and again.
// A new fit() bumps scrollTurn, which stops the previous loop.
let scrollTurn = 0;
async function scrollInTurns(els) {
  const turn = ++scrollTurn;
  if (!els.length) return;
  const wait = ms => new Promise(r => setTimeout(r, ms));
  while (turn === scrollTurn) {
    for (const el of els) {
      await wait(2000);
      if (turn !== scrollTurn) return;
      const run = el.querySelector(".run");
      const secs = run.firstChild.offsetWidth / (px(el) * 1.25);  // ~2 characters per second
      el.classList.add("moving");
      await run.animate([{ transform: "translateX(0)" }, { transform: "translateX(-50%)" }],
        { duration: secs * 1000, easing: "linear" }).finished.catch(() => {});
      el.classList.remove("moving");
    }
  }
}

// 1) Each line shrinks on its own until it fits in one line (but not below its minimum size).
// 2) Keep the hierarchy: title > artist > album.
// 3) If the three together still don't fit on screen, shrink them all proportionally.
// 4) Lines that don't fit even at their minimum size scroll.
function fit() {
  const main = document.querySelector("main"), meta = $("meta");
  const els = ["title", "artist", "album"].map($);
  const fits = el => el.scrollWidth <= el.clientWidth + 1;
  main.style.setProperty("--k", 1);
  for (const el of els) {
    el.classList.remove("scroll", "moving");
    el.textContent = el.dataset.text || "";
    el.style.setProperty("--f", 1);
    el.style.setProperty("--min", "0px");
  }
  for (const el of els) {
    el.min = Math.min(minPx(el), px(el));  // never bigger than the full size
    el.style.setProperty("--min", `${el.min}px`);
  }
  const atMin = el => px(el) <= el.min + 0.5;
  for (const el of els) {
    for (let f = 1; f >= 0.3; f -= 0.03) {
      el.style.setProperty("--f", f);
      if (fits(el) || atMin(el)) break;
    }
  }
  // Artist is at most 80% of the title size, album at most 80% of the artist size (this wins over the minimum)
  for (let i = 1; i < els.length; i++) {
    const el = els[i], limit = px(els[i - 1]) * 0.8, cur = px(el);
    if (cur > limit) {
      el.min = Math.min(el.min, limit);
      el.style.setProperty("--min", `${el.min}px`);
      el.style.setProperty("--f", parseFloat(el.style.getPropertyValue("--f")) * limit / cur);
    }
  }
  for (let k = 1; k >= 0.3; k -= 0.03) {
    main.style.setProperty("--k", k);
    if (meta.scrollHeight <= meta.clientHeight + 1) break;
  }
  const moving = els.filter(el => el.dataset.text && !fits(el));
  moving.forEach(scroll);
  scrollInTurns(moving);
}

function progress() {
  const dur = state.duration || 0;
  const elapsed = (state.position || 0) + (state.state === "PLAYING" ? (Date.now() - lastFetch) / 1000 : 0);
  $("fill").style.width = dur ? `${Math.min(elapsed / dur, 1) * 100}%` : "0";
}

function clock() {
  $("clock").textContent = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

document.body.addEventListener("click", async () => {
  try {
    if (!document.fullscreenElement) {
      await document.documentElement.requestFullscreen();
      await screen.orientation?.lock?.("landscape").catch(() => {});
    }
  } catch (e) {}
});
addEventListener("resize", () => { lastText = ""; render(); });
document.addEventListener("fullscreenchange", () =>
  document.body.classList.toggle("fs", !!document.fullscreenElement));

// Keep the screen on (works when the page is opened as localhost)
async function keepAwake() {
  try { await navigator.wakeLock?.request("screen"); } catch (e) {}
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) keepAwake(); });
keepAwake();

poll(); clock();
setInterval(poll, 2000);
setInterval(() => { clock(); progress(); }, 500);
</script>
</body>
</html>
'''


if __name__ == "__main__":
    print("Looking for the WiiM...", flush=True)
    WIIM_IP = find_wiim()
    print(f"WiiM found at {WIIM_IP}" if WIIM_IP else "WiiM not found yet, will keep trying", flush=True)
    print(f"Open http://localhost:{PORT} on this device or http://{local_ip()}:{PORT} from another one", flush=True)
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()
