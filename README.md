# M.I.R.A. - Cognitive Home OS


Micro Intelligent Resident Assistant; an intelligent room system built on a Raspberry Pi Pico W. It watches who is in a room and how bright it is, learns the user's routine, predicts when they will arrive, controls the lighting by itself, and explains every decision in plain language.



# Features :
1. Environmental sensing - A PIR sensor detects motion and an LDR measures the light level (0-100 %).
2. Activity monitoring - Works out whether a room is occupied or empty, and records each stay: entry time, exit time and duration.
3. Habit learning	- Learns the user's routine by counting how often each room is used at each weekday and hour.
4. Prediction -	Predicts that the user is about to arrive (for example "study room, Mondays, 19:00") and gives a confidence percentage.
5. Decision engine - Switches the lamp (the 4 RGB LEDs) on and off autonomously using simple rules.
6. Explainable AI	- Every decision is stored with a human-readable reason.
7. Dashboard -A web page showing room status, learned habits, recent stays and the explanation log.



# The System Architecture :
<img width="1546" height="1125" alt="IMG_3600" src="https://github.com/user-attachments/assets/09c65089-e9f0-4095-b5d2-5b6497c3f3c1" />



# Data flow : 
The Pico reads the PIR and LDR.
It sends the values as JSON to the backend over Wi-Fi (POST /sensors/readings, POST /sensors/motion).
The backend saves them in SQLite and runs its engines.
The reply to each request contains the lamp decision ("lamp": "on" or "off").
The Pico switches its LEDs accordingly. If the backend is unreachable, the Pico falls back to its own local decision.
The dashboard reads the same API and shows everything.



# Hardware :
Board	Joy-IT RB-P-XPLR explorer board
Microcontroller	Raspberry Pi Pico W (RP2040 with Wi-Fi)
Motion	PIR sensor, pin GP7
Light	LDR with a 1 kOhm voltage divider, analog pin GP26 (calibrated to 0-100 %)
Lighting	4 NeoPixel (WS2812) RGB LEDs, pin GP1
Relay	pin GP28
Buzzer	pin GP27
Display	ST7735 TFT, SPI0 (SCK GP18, MOSI GP19, CS GP17, DC GP3, RES GP6, BL GP2)

• point to be noted -
The board's DHT11 sensor was not usable, so temperature and humidity were removed from the project scope. The temperature shown in the Pico firmware comes from the RP2040's internal chip sensor and is not a room temperature. The backend ignores it.
The Pico has no real-time clock. The backend therefore timestamps every message when it arrives, and the Pico never sends times.
Program the Pico through its own micro-USB port. The board's USB-C port only supplies power.



# Technologies :
Backend language - Node.js (JavaScript, ES modules), version 22.13 or newer
Web server	- Node's built-in http module with a small custom router (no external dependencies)
Database	- SQLite through Node's built-in node:sqlite
Dashboard	- HTML, CSS and vanilla JavaScript
Device firmware	- MicroPython on the Pico W
Communication	- HTTP with JSON over Wi-Fi
Tools	- VS Code, MicroPico extension, Postman



# How does M.I.R.A work? 

A. Activity engine (occupancy):
A room is occupied if motion was seen in the last 5 minutes.
Motion events less than 5 minutes apart belong to the same stay. A longer gap means the person left, and the next motion starts a new stay.
Entry = first motion of the stay. Exit = last motion seen. Duration = exit minus entry.


B. Habit learning:
Learning is counting, NOT MACHINE LEARNING!
Every motion event adds 1 to a tally for room + weekday + hour. Each day counts only once per hour.
A high tally means a habit, for example (study, Monday, 19:00).


C. Prediction:
In the 15 minutes before an hour, the engine looks at the tallies for the current weekday: confidence = days the pattern was seen / days of data for that weekday. A prediction is made when the pattern was seen on at least 3 days and has at least 60 % confidence.
Example: the study room was used at 19:00 on 4 of 5 Mondays, so confidence is 80 %. At 18:50 on a Monday the system expects the user.


D. Decision engine (the lamp):
The engine runs every time data arrives, and also every 10 seconds in the background.
Condition	Action Source -
1. Room occupied and light below 30 %	Lamp ON	rule
2. A habit predicts the user is arriving soon	Lamp ON in advance	prediction
3. Room empty for 5 minutes and no habit expected	Lamp OFF	rule
(The lamp state is the latest row in the device_actions table, so every change has a record.)


E. Explainable AI:
Every decision is saved with a sentence explaining why, and shown on the dashboard in "Why did the system do that?". Nothing is switched without a stored reason.


F. On-device engine (Pico firmware):
The Pico firmware also contains its own fast edge logic:
1. classifies each stay as QUICK_PASS, FOCUS_STUDY, REST_RELAX or SLEEP_MODE, based on duration and light,
2. predicts the next behaviour with a blend of a transition table (Markov-style), overall frequency and a light-level bonus,
3.runs emergency checks (a thermal threshold and prolonged inactivity during a focus session),
4. shows status on the TFT display.
(When the backend is reachable, the backend decides the lamp (except during an emergency). If it is not reachable, the Pico uses its local decision.)



• API Reference - Base URL: http://localhost:8000. All bodies are JSON.
• Database - SQLite, one file (cognitive_home.db).



# Design Decisions :
1. Counting instead of machine learning. It works with only a few days of data, and every prediction can be explained with real numbers, which suits the Explainable AI goal.
2. HTTP instead of MQTT. It needs no extra broker, so the system is simpler and more reliable. The Pico's request also carries the backend's answer.
3. Server-side decisions. Rules and explanations live in one place and are easy to change. The hardware only senses and obeys, with a local fallback.
4. Node.js with built-in modules. The course requires Node.js. Using only built-ins means zero dependencies and a one-command start.
5. Simple stay detection. Five minutes without motion is treated as "the room is empty".



# Limitations and Future work :

Limitations -
1. A PIR sensor cannot tell who is in the room, so the system assumes one resident. The exit time is the last motion seen, not the exact moment of leaving.
2. Habit prediction needs several days of real data. The demo seeder is used to show learning.
3. Weekly patterns only: one-off events are not predicted.
4. Temperature and humidity were removed because the sensor was faulty.
5. No user accounts or authentication.

Future work -
1. Add a working temperature sensor and bring back climate control.
2. A wellness advisor: daily check-ins combined with sensor data to find patterns.
3. Replace HTTP with MQTT for multi-room scaling.
4. Optional machine learning once more data is available.
5. User accounts and a mobile app.



# Team :
1. Elman Emil (Backend: Node.js server, SQLite database, engines, dashboard, API)
2. Rayhan Shajib (Hardware and Pico firmware: sensors, LEDs, display, edge logic)
   
<video src="./project_demo.mp4" controls width="100%">
  Your browser does not support the video tag.
</video>

