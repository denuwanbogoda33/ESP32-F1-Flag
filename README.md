# ESP32 F1 Flag Controller

A live F1 flag/status indicator: an ESP32 with an OLED and RGB LEDs that mirrors
live F1 track status (green, yellow, safety car, red flag, chequered, etc.),
plus a small OLED dashboard (clock, weather, Last.fm now-playing) and a web
dashboard that drives it manually or auto-syncs it from a live F1 timing feed.

## Structure

```
esp32-f1-flags/
├── firmware/
│   ├── main.py              # MicroPython firmware for the ESP32
│   └── config.example.py    # Template for WiFi/API secrets — copy to config.py
├── web/
│   └── index.html           # Browser dashboard: manual flag buttons + live auto-sync
├── LICENSE
└── README.md
```

## Hardware

- ESP32 dev board
- SSD1306 OLED (I2C, 128x64) — SDA on GPIO 21, SCL on GPIO 22
- 4 LEDs (or an RGB flag rig) on GPIO 12 (green), 14 (yellow), 26 (red), 33 (blue)
- Touch pad on GPIO 13 for manual page cycling

## Firmware setup

1. Flash MicroPython onto the ESP32.
2. Copy `firmware/config.example.py` to `firmware/config.py` and fill in your
   WiFi SSIDs/passwords and Last.fm API key + username.
   `config.py` is gitignored, so your credentials never get pushed.
3. Upload `main.py`, `config.py`, and the `ssd1306.py` driver (get it from
   [micropython-ssd1306](https://github.com/stlehmann/micropython-ssd1306) if
   you don't already have it) to the board with `ampy`, `rshell`, `mpremote`,
   or Thonny.
4. Reset the board. It connects to WiFi, starts an HTTP server on port 80, and
   cycles through Home / Weather / Music / F1 Status / System pages
   (touch GPIO 13 to advance manually, or wait for the auto-rotate timer).

### Setting the flag remotely

```
GET http://<esp32-ip>/flag?state=<state>
```

Valid `state` values: `green`, `yellow`, `dyellow`, `red`, `blue`, `vsc`, `sc`,
`chequered`, `off`.

## Web dashboard

`web/index.html` is a static page — open it directly in a browser or host it
anywhere static files work (GitHub Pages included). Enter your ESP32's IP
address in the input field, then either:

- Click a flag button to set it manually, or
- Leave "Automatically sync live F1 Track Flags to ESP32" checked and the page
  will push track-status changes straight to the ESP32 as they come in from
  the live timing feed. ( You better Refresh the page after entering the IP to activate the live service )

## Notes

- `firmware/config.py` (your real secrets) is intentionally excluded via
  `.gitignore` — never commit it.
- The Last.fm API key in this project is a personal key tied to one account;
  swap in your own via `config.py`.
