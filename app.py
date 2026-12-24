import json, os, secrets, sqlite3, time
from typing import Any, Optional
from fastapi import FastAPI, Header, HTTPException, Request, Depends
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict

DEVICE_KEY = os.environ["DEVICE_KEY"]
PASSWORD = os.environ["DASHBOARD_PASSWORD"]
DATA = os.getenv("DATA_DIR", "data")
os.makedirs(DATA, exist_ok=True)

db = sqlite3.connect(f"{DATA}/agri.db", check_same_thread=False, isolation_level=None)
db.execute("CREATE TABLE IF NOT EXISTS readings(id INTEGER PRIMARY KEY, device TEXT, ts REAL, body TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS commands(id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT, name TEXT, value TEXT, ts REAL, done REAL)")

app = FastAPI(title="Smart Agriculture Backend")
basic = HTTPBasic()

def device_auth(x_api_key: str = Header("")):
    if not secrets.compare_digest(x_api_key.encode(), DEVICE_KEY.encode()):
        raise HTTPException(401, "bad API key")

def user_auth(c: HTTPBasicCredentials = Depends(basic)):
    if not secrets.compare_digest(c.password.encode(), PASSWORD.encode()):
        raise HTTPException(401, "bad password", {"WWW-Authenticate": "Basic"})

class Telemetry(BaseModel):
    model_config = ConfigDict(extra="allow")
    device_id: str
    sample: Optional[int] = None
    soil_moisture_pct: Optional[float] = None
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    rain: Any = None
    pump_state: Any = None
    mode: Optional[str] = None
    reason: Optional[str] = None
    lo: Optional[float] = None
    hi: Optional[float] = None
    sensor_ok: Any = None
    cam_ok: Any = None
    simulated: Any = None
    crop_sensors: Optional[dict] = None
    ack: Any = None   # command id, or list of ids

def ack_ids(ack):
    for a in ack if isinstance(ack, list) else [ack]:
        if isinstance(a, dict):
            a = a.get("id")
        try:
            yield int(a)
        except (TypeError, ValueError):
            pass

@app.post("/api/telemetry", dependencies=[Depends(device_auth)])
async def telemetry(t: Telemetry):
    now = time.time()
    for i in ack_ids(t.ack):
        db.execute("UPDATE commands SET done=? WHERE id=? AND device=? AND done IS NULL", (now, i, t.device_id))
    db.execute("INSERT INTO readings(device,ts,body) VALUES(?,?,?)", (t.device_id, now, t.model_dump_json()))
    db.execute("DELETE FROM readings WHERE ts<?", (now - 7 * 86400,))
    rows = db.execute("SELECT id,name,value FROM commands WHERE device=? AND done IS NULL ORDER BY id", (t.device_id,))
    return {"ok": True, "commands": [{"id": i, "name": n, "value": v} for i, n, v in rows]}

class Command(BaseModel):
    device_id: str
    name: str
    value: str = ""

ALLOWED = {"SET_PUMP": {"AUTO", "ON", "OFF"}, "SET_RAIN": {"ON", "OFF"}, "RESET_ALARM": {""}, "CAPTURE": {""}}

@app.post("/api/commands", dependencies=[Depends(user_auth)])
async def add_command(c: Command, request: Request):
    # JSON only, so another website cannot submit a form using your saved login
    if not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(415, "send JSON")
    if c.name == "SET_CROP":
        try:
            lo, hi = (float(x) for x in c.value.split(","))
            assert 0 <= lo < hi <= 100
        except (ValueError, AssertionError):
            raise HTTPException(422, 'SET_CROP needs "lo,hi" with 0<=lo<hi<=100')
    elif c.name not in ALLOWED or c.value not in ALLOWED[c.name]:
        raise HTTPException(422, "unknown command or value")
    # a newer command of the same name replaces the pending one
    db.execute("DELETE FROM commands WHERE device=? AND name=? AND done IS NULL", (c.device_id, c.name))
    cur = db.execute("INSERT INTO commands(device,name,value,ts) VALUES(?,?,?,?)", (c.device_id, c.name, c.value, time.time()))
    return {"ok": True, "id": cur.lastrowid}

@app.post("/api/leaf", dependencies=[Depends(device_auth)])
async def leaf(request: Request):
    img = bytearray()
    async for chunk in request.stream():
        img += chunk
        if len(img) > 2_000_000:
            raise HTTPException(413, "max 2 MB")
    if not img.startswith(b"\xff\xd8\xff"):
        raise HTTPException(415, "send raw JPEG bytes")
    with open(f"{DATA}/leaf.jpg", "wb") as f:
        f.write(img)
    return {"ok": True, "bytes": len(img)}

@app.get("/api/state", dependencies=[Depends(user_auth)])
async def state():
    row = db.execute("SELECT ts,body FROM readings ORDER BY id DESC LIMIT 1").fetchone()
    cmds = db.execute("SELECT id,name,value,done FROM commands ORDER BY id DESC LIMIT 8").fetchall()
    return {"age_s": round(time.time() - row[0]) if row else None,
            "reading": json.loads(row[1]) if row else None,
            "commands": [dict(zip(("id", "name", "value", "done"), c)) for c in cmds],
            "has_leaf": os.path.exists(f"{DATA}/leaf.jpg")}

@app.get("/api/leaf.jpg", dependencies=[Depends(user_auth)])
async def leaf_image():
    if not os.path.exists(f"{DATA}/leaf.jpg"):
        raise HTTPException(404)
    return FileResponse(f"{DATA}/leaf.jpg")

@app.get("/", dependencies=[Depends(user_auth)])
async def home():
    return FileResponse("dashboard.html")
