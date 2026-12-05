# M.I.R.A - Cognitive Home OS (Node.js + SQLite)

No `npm install` needed: it only uses what is built into Node.js (needs Node 22.13 or newer).

## Run
    node --version        # must be v22.13 or higher (else install the LTS from nodejs.org)
    npm start             # or: node src/server.js
Open http://localhost:8000  (the dashboard). A file `cognitive_home.db` is created = your SQLite database.

## How it works (say this to your tutor)
Pico (PIR + LDR) --HTTP/JSON--> Node.js server --> SQLite
                                   |-> activity engine  (room empty or not, entry/exit/duration)
                                   |-> habit engine     (counts motion per room/weekday/hour)
                                   |-> prediction       (usual hour is coming up -> expect the user)
                                   |-> decision engine  (lamp on/off + a sentence explaining why)
Dashboard (HTML) <-- reads the API every 3 seconds

Decision rules (the lamp = the LED on the board):
1. Someone is in the room AND light is below 30%  -> lamp ON  (because the room is dark and someone is there)
2. Habit says the user usually arrives soon        -> lamp ON  (because you usually use the study on Mondays around 19:00 ...)
3. Room empty for 5 minutes AND no habit expected  -> lamp OFF (because the room has been empty ...)
Every decision is saved in the table `device_actions` with its explanation = Explainable AI.

Habit learning is counting (not machine learning), so every prediction can be explained with numbers.
Limits: PIR cannot tell who is in the room; exit time = last movement seen; one resident.

## Files
    src/server.js      web server + API routes
    src/db.js          SQLite tables
    src/ingest.js      all sensor data enters here
    src/occupancy.js   activity engine (Module 2)
    src/habits.js      habit learning + prediction (Modules 3, 4)
    src/decisions.js   decision engine + explanations (Modules 5, 7)
    src/demo.js        fake history for the demo
    public/dashboard.html   dashboard (Module 7)
    sensors/simulator.js    fake Pico for testing

## API
    POST /sensors/readings   {"room":"study","type":"light","value":35.2}   -> {"ok":true,"lamp":"on"}
    POST /sensors/motion     {"room":"study"}                                -> {"ok":true,"lamp":"on"}
    GET  /status             rooms: occupied?, light, lamp, expected soon
    GET  /occupancy/:room/sessions
    GET  /habits             GET /predictions?at=2026-11-30T18:50:00
    GET  /actions            every decision with its explanation
    GET  /devices/state?room=study
    POST /demo/seed | /demo/expect-soon?room=study | /demo/reset

## Demo script (2 minutes)
1. Dashboard > "Load 3 weeks of habits" -> the habit table fills in.
2. "Light: dark (15%)" then "Simulate motion" -> room OCCUPIED, lamp ON, reason shown (rule).
3. "Reset all data" > "Load 3 weeks of habits" > "Expect this room soon" -> lamp ON because of the habit (prediction).
4. Send no motion for 5 minutes -> lamp OFF with a reason. (Faster: EMPTY_AFTER_MIN=1 npm start)
5. Browser: http://localhost:8000/predictions?at=2026-11-30T18:50:00 (a Monday) -> study expected at 19:00.

## For your teammate (Pico W, MicroPython)
Same Wi-Fi as the laptop. Laptop IP: System Settings > Wi-Fi > Details (e.g. 192.168.1.20).
    import urequests, ujson
    URL = "http://192.168.1.20:8000"
    H = {"Content-Type": "application/json"}
    r = urequests.post(URL + "/sensors/readings", data=ujson.dumps({"room": "study", "type": "light", "value": light_percent}), headers=H)
    lamp = r.json()["lamp"]; r.close()          # "on" or "off" -> switch the LED
    if pir.value():                              # motion detected
        r = urequests.post(URL + "/sensors/motion", data=ujson.dumps({"room": "study"}), headers=H)
        lamp = r.json()["lamp"]; r.close()
Send light every few seconds, and motion whenever the PIR triggers.

## Test without hardware
    npm run simulate              (or: node sensors/simulator.js --dark)

## Settings (environment variables)
DARK_LEVEL (30), EMPTY_AFTER_MIN (5), PORT (8000), TICK_SECONDS (10), DB_FILE
