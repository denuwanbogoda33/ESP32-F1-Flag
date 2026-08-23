import network
import socket
import time
import ntptime
import urequests
import ujson
import framebuf
from machine import Pin, I2C
import ssd1306

# ============================================================
# CONFIGURATION
# ============================================================
# Secrets (WiFi credentials, Last.fm key) live in config.py, which is
# gitignored so they never get pushed to GitHub. Copy config.example.py
# to config.py on the device and fill in your own values.
from config import WIFI_NETWORKS, LASTFM_API_KEY, LASTFM_USERNAME

OLED_WIDTH = 128
OLED_HEIGHT = 64
I2C_SDA = 21
I2C_SCL = 22

LATITUDE = 6.02463
LONGITUDE = 80.49557
LOCATION_NAME = "Thelijjawila"

WEATHER_UPDATE_MS = 10 * 60 * 1000
LASTFM_UPDATE_MS = 20 * 1000
PAGE_ROTATE_MS = 8000

TOUCH_PIN = 13

# ============================================================
# OLED SETUP
# ============================================================

i2c = I2C(0, scl=Pin(I2C_SCL), sda=Pin(I2C_SDA), freq=400000)
oled = ssd1306.SSD1306_I2C(OLED_WIDTH, OLED_HEIGHT, i2c)

# ============================================================
# ICONS & UI ASSETS (16x16 bitmaps)
# ============================================================
icons_data = {
    "wifi": b'\x00\x00\x07\xe0\x1f\xf8\x38\x1c\x70\x0e\xc0\x03\x87\xe1\x0f\xf0\x1c\x38\x38\x1c\x30\x0c\x03\xc0\x07\xe0\x04\x20\x00\x00\x00\x00',
    "music": b'\x01\xf0\x01\xf8\x01\x88\x01\x88\x01\x88\x01\x88\x01\x88\x01\x88\x19\x88\x39\x88\x79\x98\x79\xf8\x79\xf0\x39\xe0\x18\x40\x00\x00',
    "weather": b'\x00\x00\x03\xc0\x04\x20\x08\x10\x10\x08\x20\x04\x41\x82\x83\xc1\x83\xc1\x41\x82\x20\x04\x10\x08\x08\x10\x04\x20\x03\xc0\x00\x00',
    "f1": b'\x00\x00\x00\x00\x00\x00\x3f\xfc\x7f\xfe\xe0\x07\xc0\x03\x80\x01\x80\x01\xc0\x03\xe0\x07\x7f\xfe\x3f\xfc\x00\x00\x00\x00\x00\x00',
    "sys": b'\x0f\xf0\x18\x18\x30\x0c\x63\xc6\x67\xe6\xcf\xf3\xdf\xfb\xdf\xfb\xcf\xf3\x67\xe6\x63\xc6\x30\x0c\x18\x18\x0f\xf0\x00\x00\x00\x00'
}

icons = {k: framebuf.FrameBuffer(bytearray(v), 16, 16, framebuf.MONO_HLSB) for k, v in icons_data.items()}

# ============================================================
# LED SETUP
# ============================================================
GREEN = Pin(12, Pin.OUT)
YELLOW = Pin(14, Pin.OUT)
RED = Pin(26, Pin.OUT)
BLUE = Pin(33, Pin.OUT)
LEDS = [GREEN, YELLOW, RED, BLUE]

def _step(g, y, r, b):
    GREEN.value(g); YELLOW.value(y); RED.value(r); BLUE.value(b)

STATES = {
    "green": [(lambda: _step(1, 0, 0, 0), 100000)],
    "yellow": [(lambda: _step(0, 1, 0, 0), 500), (lambda: _step(0, 0, 0, 0), 500)],
    "dyellow": [(lambda: _step(0, 1, 0, 0), 120), (lambda: _step(0, 0, 0, 0), 120), (lambda: _step(0, 1, 0, 0), 120), (lambda: _step(0, 0, 0, 0), 640)],
    "red": [(lambda: _step(0, 0, 1, 0), 125), (lambda: _step(0, 0, 0, 0), 125)],
    "blue": [(lambda: _step(0, 0, 0, 1), 250), (lambda: _step(0, 0, 0, 0), 250)],
    "vsc": [(lambda: _step(0, 0, 0, 1), 400), (lambda: _step(0, 0, 0, 0), 400)],
    "sc": [(lambda: _step(0, 1, 0, 0), 200), (lambda: _step(0, 0, 0, 1), 200)],
    "chequered": [(lambda: _step(1, 0, 0, 1), 150), (lambda: _step(0, 1, 1, 0), 150)],
    "off": [(lambda: _step(0, 0, 0, 0), 100000)],
}

current_state = "off"
_step_index = 0
_step_deadline = 0

def set_state(name):
    global current_state, _step_index, _step_deadline
    if name not in STATES: name = "off"
    if name != current_state:
        print("Flag ->", name)
        current_state = name
        _step_index = 0; _step_deadline = 0

def render_leds():
    global _step_index, _step_deadline
    now = time.ticks_ms()
    if time.ticks_diff(now, _step_deadline) >= 0:
        steps = STATES[current_state]
        fn, duration = steps[_step_index % len(steps)]
        fn()
        _step_index += 1
        _step_deadline = time.ticks_add(now, duration)

# ============================================================
# TOUCH & WIFI & CLOCK
# ============================================================
touch = Pin(TOUCH_PIN, Pin.IN)
last_touch = 0

wlan = network.WLAN(network.STA_IF)

def connect_wifi():
    wlan.active(True)
    if wlan.isconnected(): return wlan.ifconfig()[0]

    for ssid, password in WIFI_NETWORKS.items():
        print(f"Trying to connect to {ssid}...")
        wlan.connect(ssid, password)

        timeout = 10
        while not wlan.isconnected() and timeout > 0:
            time.sleep_ms(500)
            timeout -= 0.5
            oled.fill(0)
            oled.fill_rect(10, 20, 108, 24, 1)
            oled.text("CONNECTING", 24, 24, 0)
            display_ssid = ssid[:12] + ".." if len(ssid) > 14 else ssid
            text_x = max(12, 64 - (len(display_ssid) * 4))
            oled.text(display_ssid, text_x, 34, 0)
            oled.show()

        if wlan.isconnected():
            ip_addr = wlan.ifconfig()[0]

            # --- EXPOSE THE IP ADDRESS LOUD AND CLEAR ---
            print("\n" + "="*35)
            print(f"SUCCESS! Connected to: {ssid}")
            print(f"YOUR IP ADDRESS IS: {ip_addr}")
            print("="*35 + "\n")

            # Display it on the OLED for 4 seconds so you can read it
            oled.fill(0)
            oled.fill_rect(0, 0, 128, 16, 1)
            oled.text("WIFI CONNECTED!", 4, 4, 0)
            oled.text("HTTP Server @", 4, 25, 1)

            # Draw IP address in bigger, scaled text
            draw_2x_text(ip_addr, 4, 40)
            oled.show()

            time.sleep(4) # Freeze screen so user can copy it down
            return ip_addr
        else:
            wlan.disconnect()

    oled.fill(0)
    oled.text("WIFI FAILED", 20, 32, 1)
    oled.show()
    time.sleep(2)
    return None

def get_local_time():
    return time.localtime(time.time() + (5 * 3600 + 1800))

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]

# ============================================================
# API DATA
# ============================================================
weather = {"temperature": "--", "humidity": "--", "wind": "--", "rain": "--", "description": "No data"}
last_weather_update = 0

def update_weather():
    global weather, last_weather_update
    if not wlan.isconnected(): return
    try:
        url = f"https://api.open-meteo.com/v1/forecast?latitude={LATITUDE}&longitude={LONGITUDE}&current=temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m&timezone=Asia%2FColombo"
        r = urequests.get(url).json()["current"]
        weather["temperature"] = r["temperature_2m"]
        weather["humidity"] = r["relative_humidity_2m"]
        weather["wind"] = r["wind_speed_10m"]
        weather["rain"] = r["precipitation"]

        codes = {0:"CLEAR", 1:"CLOUDY", 2:"CLOUDY", 3:"CLOUDY", 45:"FOG", 48:"FOG", 51:"DRIZZLE", 61:"RAIN", 63:"RAIN", 65:"RAIN", 71:"SNOW", 80:"SHOWERS", 81:"SHOWERS", 95:"THUNDER", 96:"STORM"}
        weather["description"] = codes.get(r["weather_code"], "MIXED")
        last_weather_update = time.ticks_ms()
    except Exception as e:
        print("Weather err:", e)

music = {"title": "No music", "artist": "", "playing": False}
last_music_update = 0

def update_lastfm():
    global music, last_music_update
    if not LASTFM_API_KEY or not wlan.isconnected(): return
    try:
        url = f"https://ws.audioscrobbler.com/2.0/?method=user.getRecentTracks&user={LASTFM_USERNAME}&api_key={LASTFM_API_KEY}&format=json&limit=1"
        data = urequests.get(url, headers={"User-Agent": "ESP32"}).json()
        track = data["recenttracks"]["track"][0]
        music["title"] = track.get("name", "Unknown")
        music["artist"] = track.get("artist", {}).get("#text", "")
        music["playing"] = (track.get("@attr", {}).get("nowplaying") == "true")
        last_music_update = time.ticks_ms()
    except:
        pass

# ============================================================
# UI DRAWING HELPERS
# ============================================================
def draw_2x_text(text, x, y):
    w = len(text) * 8
    buf = bytearray(w)
    fb = framebuf.FrameBuffer(buf, w, 8, framebuf.MONO_HLSB)
    fb.fill(0)
    fb.text(text, 0, 0, 1)
    for i in range(w):
        for j in range(8):
            if fb.pixel(i, j):
                oled.fill_rect(x + i*2, y + j*2, 2, 2, 1)

def ui_header(title, icon_name=None):
    oled.fill_rect(0, 0, 128, 16, 1)
    if icon_name and icon_name in icons:
        oled.blit(icons[icon_name], 2, 0, 0)
    oled.text(title, 22 if icon_name else 4, 4, 0)
    if wlan.isconnected():
        oled.text("W", 116, 4, 0)

def ui_footer(page_index, total_pages):
    dot_w = 6
    start_x = 64 - ((total_pages * dot_w) // 2)
    for i in range(total_pages):
        x = start_x + (i * dot_w)
        if i == page_index:
            oled.fill_rect(x, 58, 4, 4, 1)
        else:
            oled.rect(x, 58, 4, 4, 1)

# ============================================================
# PAGES
# ============================================================
def draw_home():
    t = get_local_time()
    time_string = "%02d:%02d" % (t[3], t[4])
    date_string = "%s, %02d %s" % (DAYS[t[6]], t[2], MONTHS[t[1] - 1])
    draw_2x_text(time_string, 24, 12)
    oled.text(date_string, 64 - (len(date_string)*4), 34)
    oled.hline(14, 46, 100, 1)
    if weather["temperature"] != "--":
        w_txt = f"{weather['temperature']}C {weather['description']}"
        oled.text(w_txt, 64 - (len(w_txt)*4), 50)

def draw_weather():
    ui_header("WEATHER", "weather")
    if weather["temperature"] != "--":
        oled.text(LOCATION_NAME[:15], 4, 18)
        oled.text(f"{weather['temperature']} C", 4, 28)
        oled.text(f"{weather['description'][:9]}", 64, 28)
        oled.text(f"HUM:{weather['humidity']}%", 4, 38)
        oled.text(f"WND:{weather['wind']}", 64, 38)
        oled.text(f"RAIN:{weather['rain']}mm", 4, 48)
    else:
        oled.text("FETCHING...", 24, 32)

music_scroll_x = 128

def draw_music():
    global music_scroll_x
    ui_header("MUSIC", "music")
    status = "> PLAYING" if music["playing"] else "RECENT"
    oled.text(status, 4, 20)
    title = music["title"]
    title_width = len(title) * 8
    oled.fill_rect(0, 32, 128, 10, 0)
    oled.text(title, music_scroll_x, 32)
    music_scroll_x -= 3
    if music_scroll_x < -title_width:
        music_scroll_x = 128
    oled.text(music["artist"][:15], 4, 46)

def draw_f1():
    ui_header("F1 STATUS", "f1")
    state = current_state.upper()
    for i in range(0, 128, 8):
        oled.fill_rect(i, 18, 4, 4, 1)
        oled.fill_rect(i+4, 22, 4, 4, 1)
    draw_2x_text(state[:7], 64 - (min(len(state), 7)*8), 32)

def draw_system():
    ui_header("SYSTEM", "sys")
    oled.text("WiFi:", 4, 22)
    oled.text("OK" if wlan.isconnected() else "DISC", 44, 22)
    if wlan.isconnected():
        oled.text(wlan.ifconfig()[0], 4, 34)
    oled.text(f"RAM: OK", 4, 46)

# ============================================================
# PAGE MANAGER
# ============================================================
TOTAL_PAGES = 5
current_page = 0
last_page_change = time.ticks_ms()

def transition_wipe():
    for i in range(0, 65, 16):
        oled.fill_rect(0, 0, 128, i, 0)
        oled.hline(0, i, 128, 1)
        oled.show()

def next_page():
    global current_page, last_page_change, music_scroll_x
    transition_wipe()
    current_page = (current_page + 1) % TOTAL_PAGES
    last_page_change = time.ticks_ms()
    music_scroll_x = 128
    oled.fill(0)

def draw_page():
    oled.fill(0)
    if current_page == 0: draw_home()
    elif current_page == 1: draw_weather()
    elif current_page == 2: draw_music()
    elif current_page == 3: draw_f1()
    elif current_page == 4: draw_system()
    if current_page != 0:
        ui_footer(current_page, TOTAL_PAGES)
    oled.show()

# ============================================================
# HTTP SERVER & TOUCH
# ============================================================
def start_server(ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", 80))
    s.listen(2)
    s.settimeout(0.05)
    return s

def handle_client(s):
    try: conn, addr = s.accept()
    except: return
    conn.settimeout(1.0)
    try:
        req = conn.recv(1024).decode()
        if "state=" in req:
            state = req.split("state=")[1].split(" ")[0].split("&")[0]
            set_state(state)
        body = f"ESP32 UI\nFlag: {current_state}\nPage: {current_page}"
        conn.send(f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\n\r\n{body}".encode())
    except: pass
    finally: conn.close()

def handle_touch():
    global last_touch
    now = time.ticks_ms()
    if touch.value() and time.ticks_diff(now, last_touch) > 500:
        last_touch = now
        next_page()

# ============================================================
# STARTUP ANIMATION
# ============================================================
def startup_anim():
    for radius in range(2, 32, 4):
        oled.fill(0)
        oled.fill_rect(64-radius, 32-(radius//2), radius*2, radius, 1)
        oled.show()
        time.sleep_ms(20)
    oled.fill(0)
    draw_2x_text("ESP32", 24, 16)
    oled.text("INIT SYSTEM", 20, 40)
    oled.show()
    for led in LEDS: led.on(); time.sleep_ms(100)
    for led in LEDS: led.off(); time.sleep_ms(100)
    time.sleep_ms(400)

# ============================================================
# MAIN
# ============================================================
def main():
    startup_anim()
    ip = connect_wifi()
    if ip:
        ntptime.settime()
        update_weather()
        update_lastfm()

    srv = start_server(ip) if ip else None

    global last_weather_update, last_music_update, last_page_change
    last_draw = 0

    while True:
        now = time.ticks_ms()

        render_leds()
        if srv: handle_client(srv)
        handle_touch()

        if time.ticks_diff(now, last_weather_update) >= WEATHER_UPDATE_MS:
            update_weather()
        if time.ticks_diff(now, last_music_update) >= LASTFM_UPDATE_MS:
            update_lastfm()
        if time.ticks_diff(now, last_page_change) >= PAGE_ROTATE_MS:
            next_page()

        if time.ticks_diff(now, last_draw) >= 40:
            draw_page()
            last_draw = now

        time.sleep_ms(5)

main()
