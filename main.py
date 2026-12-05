"""Cognitive Home OS - simplified firmware for Raspberry Pi Pico W (MicroPython)

What it does:
  1. Reads sensors (motion, light, temperature(Pico), SOS button)
  2. Learns the room's habits and predicts the next one
  3. Decides: lights, heating/cooling relay, emergency alarm
  4. Shows status on the TFT screen and sends data to the server
"""
from machine import Pin, ADC, SPI, PWM
import framebuf, json, network, neopixel, time, urequests
from config import WIFI_PASS, WIFI_SSID

# ---------------- SETTINGS ----------------
SERVER_URL = "http://172.20.10.2:8000/api/hardware"
ROOM_NAME = "study"

STATE_FILE = "state.json"     # learned habits are saved here
HABITS = ["QUICK_PASS", "FOCUS_STUDY", "REST_RELAX", "SLEEP_MODE"]

EXIT_TIMEOUT = 15             # sec of stillness -> person has left
FOCUS_EXIT_TIMEOUT = 50       # longer timeout while studying
SLEEP_IDLE = 45               # dark + still this long -> sleep mode
INACTIVITY_ALERT = 40         # no motion during focus -> alert
INACTIVITY_ALARM_DURATION = 60 # sec to sound the inactivity alarm
TEMP_OFFSET = 4.0             # RP2040 self-heating correction (C)
FIRE_TEMP = 32.0              # thermal emergency (C)
TELEMETRY_EVERY = 5           # sec between server updates

# ---------------- HARDWARE ----------------
pir = Pin(7, Pin.IN, Pin.PULL_DOWN)
ldr = ADC(Pin(26))
chip_temp = ADC(4)
sos_btn = Pin(10, Pin.IN, Pin.PULL_UP)       # pressed = LOW
leds = neopixel.NeoPixel(Pin(1), 4)
relay = Pin(28, Pin.OUT, value=0)
buzzer = PWM(Pin(27))
buzzer.duty_u16(0)


# ---------------- DISPLAY (ST7735) ----------------
class Display:
    def __init__(self, spi, cs, dc, rst, bl, w=128, h=160):
        self.spi, self.w, self.h = spi, w, h
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.dc = Pin(dc, Pin.OUT, value=0)
        self.bl = Pin(bl, Pin.OUT, value=1)
        r = Pin(rst, Pin.OUT)
        for v in (1, 0, 1):                  # hardware reset
            r(v)
            time.sleep_ms(50)
        for c, data, delay in [(0x01, None, 150), (0x11, None, 255),
                               (0x3A, b"\x05", 10), (0x36, b"\xC0", 10),
                               (0x29, None, 100)]:
            self.send(c, data)
            time.sleep_ms(delay)

    def send(self, cmd, data=None):
        """Send one command byte, then optional data bytes."""
        self.cs(0)
        self.dc(0)
        self.spi.write(bytes([cmd]))
        if data:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def blit(self, buf, x, y, w, h):
        """Draw a RGB565 buffer at (x, y)."""
        self.send(0x2A, bytes([0, x, 0, x + w - 1]))
        self.send(0x2B, bytes([0, y, 0, y + h - 1]))
        self.send(0x2C, buf)

    def clear(self):
        row = bytes(self.w * 2 * 10)         # 10 black rows
        for y in range(0, self.h, 10):
            self.blit(row, 0, y, self.w, 10)


tft = Display(SPI(0, baudrate=20000000, sck=Pin(18), mosi=Pin(19)),
              cs=17, dc=3, rst=6, bl=2)
tft.clear()

FB_W, FB_H = 128, 138
buf = bytearray(FB_W * FB_H * 2)
fb = framebuf.FrameBuffer(buf, FB_W, FB_H, framebuf.RGB565)


# ---------------- WI-FI ----------------
def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASS)
        for _ in range(15):
            if wlan.isconnected():
                break
            time.sleep(1)
    print("Wi-Fi:", wlan.ifconfig()[0] if wlan.isconnected() else "offline mode")
    return wlan.isconnected()


def send_to_server(payload):
    try:
        urequests.post(SERVER_URL, headers={"Content-Type": "application/json"},
                       data=json.dumps(payload)).close()
    except Exception as e:
        print("Server error:", e)


# ---------------- SENSORS ----------------
def average_adc(adc, samples=8):
    total = 0
    for _ in range(samples):
        total += adc.read_u16()
        time.sleep_ms(2)
    return total // samples


def read_light():
    """Light level 0-100%."""
    pct = (average_adc(ldr) - 1500) / (35000 - 1500) * 100
    return round(max(0.0, min(100.0, pct)), 1)


def read_temp():
    """Temperature in Celsius."""
    volts = average_adc(chip_temp) * 3.3 / 65535
    return round(27.0 - (volts - 0.706) / 0.001721 - TEMP_OFFSET, 1)


# ---------------- LEARNING ----------------
def load_model():
    """Habit counts + 'what habit usually follows what habit' table."""
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except OSError:
        return {"last": "NONE",
                "counts": {h: 0 for h in HABITS},
                "next": {h: {x: 1 for x in HABITS} for h in ["NONE"] + HABITS}}


def classify(duration, avg_light):
    """Name a finished visit."""
    if duration < 20:
        return "QUICK_PASS"
    if avg_light >= 35:
        return "FOCUS_STUDY"
    if avg_light >= 15:
        return "REST_RELAX"
    return "SLEEP_MODE"


def learn(model, duration, avg_light):
    habit = classify(duration, avg_light)
    model["counts"][habit] += 1
    model["next"][model["last"]][habit] += 1
    model["last"] = habit
    with open(STATE_FILE, "w") as f:
        json.dump(model, f)
    return habit


def predict(model, light, occupied, idle):
    """Return (predicted habit, confidence %)."""
    if not occupied and light < 20 and idle >= SLEEP_IDLE:
        return "SLEEP_MODE", 88.0

    row = model["next"][model["last"]]
    counts = model["counts"]
    row_total, count_total = sum(row.values()), sum(counts.values())

    # Bonus score based on how bright the room is right now
    bonus = {"QUICK_PASS": 0.05,
             "FOCUS_STUDY": 0.20 if light >= 35 else 0,
             "REST_RELAX": 0.20 if 20 <= light < 35 else 0,
             "SLEEP_MODE": 0.25 if light < 20 else 0}

    scores = {}
    for h in HABITS:
        from_history = row[h] / row_total                           # what usually comes next
        from_frequency = (counts[h] + 1) / (count_total + len(HABITS))  # what is common overall
        scores[h] = 0.55 * from_history + 0.30 * from_frequency + bonus[h]

    best = max(scores, key=scores.get)
    return best, round(scores[best] / sum(scores.values()) * 100, 1)


# ---------------- DECISIONS ----------------
def decide(occupied, temp, habit, sos, inactivity_alert):
    """Return (light_on, relay_on, hvac_mode, emergency_type, reason)."""
    # Emergency check
    emergency = "NONE"
    if sos:
        emergency = "SOS_BUTTON"
    elif temp >= FIRE_TEMP:
        emergency = "THERMAL_HAZARD"
    elif inactivity_alert:
        emergency = "INACTIVITY_CHECK"

    if emergency != "NONE":
        return True, False, "SAFETY_CUTOFF", emergency, "Emergency: " + emergency

    # Heating / cooling
    if not occupied:
        return False, False, "ECO_OFF", emergency, "Room empty: lights and HVAC off"
    if habit == "FOCUS_STUDY":
        if temp >= 23:
            return True, True, "COOLING_ON", emergency, "Cooling on: %sC while studying" % temp
        return True, False, "COMFORT_OK", emergency, "Temperature OK (%sC)" % temp
    if temp < 21:
        return True, True, "HEATING_ON", emergency, "Heating on: cool room (%sC)" % temp
    return True, False, "ECO_STANDBY", emergency, "HVAC eco mode"


def set_leds(color):
    leds.fill(color)
    leds.write()


def apply_outputs(light_on, relay_on, emergency, pulse):
    if emergency:
        set_leds((255, 0, 0) if pulse else (0, 0, 0))    # flashing red
        buzzer.freq(2400 if pulse else 1800)             # two-tone siren
        buzzer.duty_u16(32768)
    else:
        buzzer.duty_u16(0)
        set_leds((255, 255, 255) if light_on else (0, 0, 0))
    relay(1 if relay_on else 0)


# ---------------- SCREEN ----------------
def draw_screen(online, occupied, temp, light, habit, conf, light_on, hvac, emergency_type, visits):
    fb.fill(0)
    if emergency_type != "NONE":
        fb.fill_rect(0, 0, 128, 18, 0xF800)
        fb.text("!! EMERGENCY !!", 4, 5, 0xFFFF)
        fb.text("Type:" + emergency_type[:11], 0, 24, 0xFFE0)
    else:
        fb.text("COGNITIVE OS", 16, 4, 0x07FF)
        fb.text("%s (#%d)" % ("OCCUPIED" if occupied else "EMPTY", visits), 0, 22,
                0x07E0 if occupied else 0x9492)
    fb.text("API:ONLINE" if online else "API:OFFLINE", 0, 38, 0x07E0 if online else 0xF800)
    fb.text("T:%sC L:%s%%" % (temp, light), 0, 54, 0xFFFF)
    fb.text("Next:" + habit[:11], 0, 72, 0x07FF)
    fb.text("Conf: %s%%" % conf, 0, 88, 0x9492)
    fb.text("LED:%s %s" % ("ON" if light_on else "OFF", hvac[:7]), 0, 106, 0xFFE0)
    tft.blit(buf, 0, 10, FB_W, FB_H)


# ---------------- MAIN LOOP ----------------
online = connect_wifi()
model = load_model()

occupied = False
entry_time = 0
last_motion = time.time()
light_samples = []
visits = 0
last_sent = 0
last_state = None
pulse = False
sos_until = 0
inactivity_alarm_until = 0
inactivity_alarm_triggered = False

set_leds((0, 0, 0))
print("Cognitive Home OS started")

try:
    while True:
        now = time.time()
        light = read_light()
        temp = read_temp()

        # SOS button -> 6 second alarm
        if sos_btn.value() == 0:
            sos_until = now + 6

        # Motion -> someone is here
        if pir.value() == 1:
            last_motion = now
            inactivity_alarm_until = 0
            inactivity_alarm_triggered = False
            if not occupied:
                occupied = True
                visits += 1
                entry_time = now
                light_samples = []

        idle = int(now - last_motion)
        habit, conf = predict(model, light, occupied, idle)

        # Person leaves -> learn from the visit
        if occupied:
            light_samples.append(light)
            limit = FOCUS_EXIT_TIMEOUT if habit == "FOCUS_STUDY" else EXIT_TIMEOUT
            if idle >= limit:
                occupied = False
                duration = max(1, int(last_motion - entry_time))
                avg_light = sum(light_samples) / len(light_samples)
                print("Visit learned:", learn(model, duration, avg_light))

        if (not inactivity_alarm_triggered and occupied and
                habit == "FOCUS_STUDY" and idle >= INACTIVITY_ALERT):
            inactivity_alarm_until = now + INACTIVITY_ALARM_DURATION
            inactivity_alarm_triggered = True

        light_on, relay_on, hvac, emerg_type, reason = decide(
            occupied, temp, habit, now < sos_until, now < inactivity_alarm_until)
        emergency = emerg_type != "NONE"

        pulse = not pulse
        apply_outputs(light_on, relay_on, emergency, pulse)

        # Send data when something changes, or every few seconds
        state = (occupied, light_on, relay_on, hvac, emergency, habit)
        if state != last_state or now - last_sent >= TELEMETRY_EVERY:
            last_state, last_sent = state, now
            payload = {
                "room": ROOM_NAME, "occupied": occupied, "visit_count": visits,
                "temperature_c": temp, "light_pct": light,
                "lighting_on": light_on, "hvac_relay_on": relay_on, "hvac_mode": hvac,
                "predicted_habit": habit, "confidence_pct": conf,
                "emergency": emergency, "emergency_type": emerg_type, "xai_reason": reason,
            }
            if online:
                send_to_server(payload)
            print(json.dumps(payload))

        draw_screen(online, occupied, temp, light, habit, conf, light_on, hvac, emerg_type, visits)
        time.sleep(0.5)

except KeyboardInterrupt:
    set_leds((0, 0, 0))
    relay(0)
    buzzer.duty_u16(0)
    buzzer.deinit()
    tft.clear()
    print("Stopped.")