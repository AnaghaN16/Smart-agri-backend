# Smart Agriculture Backend

## Run locally
    pip install -r requirements.txt
    DEVICE_KEY=mykey DASHBOARD_PASSWORD=mypass uvicorn app:app --port 8000
(Windows PowerShell: set $env:DEVICE_KEY and $env:DASHBOARD_PASSWORD first.)
Open http://localhost:8000 (any username, your password).

## Put it online (https, needed for Wokwi)
1. Push this folder to a GitHub repo.
2. On render.com: New > Blueprint > choose the repo.
3. Enter DEVICE_KEY and DASHBOARD_PASSWORD when asked (use long random values).
4. Your link is https://<service-name>.onrender.com
Free plan: the service sleeps when idle (first request is slow) and stored data is lost on restart.

## Device API (header: X-API-Key)
POST /api/telemetry  (every 3 s), see sample_telemetry.json
Reply: {"ok":true,"commands":[{"id":7,"name":"SET_PUMP","value":"ON"}]}
After running a command, send "ack":[7] in the next telemetry.
A command is repeated until acked, so run each id only once.

POST /api/leaf  (optional) Content-Type: image/jpeg, raw bytes, max 2 MB.

## Units
soil_moisture_pct, humidity_pct, lo, hi: %   temperature_c: deg C
rain: true/false   crop_sensors: N,P,K mg/kg, ph 0-14, rain mm

## Not included
No ML model (crop recommendation or leaf disease); photos are only stored and shown.
