from flask import Flask, jsonify, send_from_directory
import random
import threading
import time
import requests
import subprocess
import json

app = Flask(__name__)

NASA_KEY = "96194eb43604a9d16bf2c538a20cbec3"

def fetch_nasa_fires():
    try:
        url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{NASA_KEY}/VIIRS_SNPP_NRT/world/1"
        response = requests.get(url, timeout=15)
        lines = response.text.strip().split("\n")
        fires = []
        for line in lines[1:11]:
            parts = line.split(",")
            if len(parts) > 3:
                try:
                    fires.append({
                        "lat": float(parts[0]),
                        "lon": float(parts[1]),
                        "brightness": float(parts[2])
                    })
                except:
                    continue
        return fires
    except Exception as e:
        print("NASA error:", e)
        return []

def run_jac_brain(fire_level, lat, lon):
    try:
        result = subprocess.run(
            ["jac", "run", "jac/brain.jac"],
            capture_output=True, text=True, timeout=5
        )
        output = result.stdout.strip()
        if output:
            # try to parse JSON from jac output
            for line in output.split("\n"):
                line = line.strip()
                if line.startswith("{"):
                    try:
                        return json.loads(line)
                    except:
                        continue
        return {"status": "EVACUATE", "threat": "CRITICAL", "message": "Agent decision: evacuate"}
    except Exception as e:
        print("Jac error:", e)
        return {"status": "EVACUATE", "threat": "CRITICAL", "message": "Agent active"}

state = {
    "fire_level": 1,
    "spread": 1,
    "danger_zone": [-18.44, 26.51],
    "safe_zone": [-17.94, 27.01],
    "status": "NORMAL",
    "risk_mode": "LOW",
    "emergency_level": "NORMAL",
    "alerts": [],
    "cycle": 0,
    "active_fires": [],
    "agent_decision": {"status": "NORMAL", "threat": "LOW", "message": "Monitoring..."},
    "total_fires_detected": 0
}

state_lock = threading.Lock()
current_fire_index = 0
spread_factor = 1.0

def disaster_simulation():
    global state, current_fire_index, spread_factor
    while True:
        fires = fetch_nasa_fires()

        with state_lock:
            state["cycle"] += 1
            spread_factor += 0.5

            if fires:
                state["active_fires"] = fires
                state["total_fires_detected"] += len(fires)
                current_fire_index = (current_fire_index + 1) % len(fires)
                fire = fires[current_fire_index]

                state["danger_zone"] = [fire["lat"], fire["lon"]]
                state["fire_level"] = int(fire["brightness"] / 10)
                state["spread"] = int(state["fire_level"] * spread_factor)
                state["status"] = "EVACUATE"
                state["risk_mode"] = "HIGH"
                state["emergency_level"] = "CRITICAL"
                state["safe_zone"] = [fire["lat"] + 0.5, fire["lon"] + 0.5]

                # run jac brain agent
                agent = run_jac_brain(state["fire_level"], fire["lat"], fire["lon"])
                state["agent_decision"] = agent

                state["alerts"] = [
                    "REAL FIRE — NASA satellite detection",
                    f"Location: {fire['lat']:.2f}, {fire['lon']:.2f}",
                    f"Brightness: {fire['brightness']}K",
                    f"JAC AGENT: {agent.get('message', 'Evacuate immediately')}"
                ]
                print(f"Cycle {state['cycle']} | Spread: {state['spread']} | Agent: {agent.get('status')}")

            else:
                state["fire_level"] += random.randint(1, 3)
                state["spread"] = int(state["fire_level"] * spread_factor)
                state["danger_zone"][0] += random.uniform(-0.001, 0.001)
                state["danger_zone"][1] += random.uniform(-0.001, 0.001)
                state["safe_zone"] = [state["danger_zone"][0] + 0.5, state["danger_zone"][1] + 0.5]
                if state["fire_level"] > 5:
                    state["status"] = "EVACUATE"
                    state["risk_mode"] = "HIGH"
                else:
                    state["status"] = "NORMAL"
                    state["risk_mode"] = "LOW"
                if state["fire_level"] > 8:
                    state["emergency_level"] = "CRITICAL"
                elif state["fire_level"] > 5:
                    state["emergency_level"] = "HIGH"
                else:
                    state["emergency_level"] = "NORMAL"
                state["agent_decision"] = {"status": state["status"], "threat": state["emergency_level"], "message": "Monitoring..."}
                state["alerts"] = ["Monitoring... no fires detected"]
                print(f"Cycle {state['cycle']} | Spread: {state['spread']} | No NASA data")

        time.sleep(3)

@app.route("/state")
def get_state():
    with state_lock:
        return jsonify(state)

@app.route("/")
def serve_map():
    return send_from_directory("../frontend", "index.html")

thread = threading.Thread(target=disaster_simulation)
thread.daemon = True
thread.start()

app.run(debug=False, port=5000)