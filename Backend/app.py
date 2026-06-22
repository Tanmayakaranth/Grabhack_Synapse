# app.py
from flask import Flask, request, jsonify
from flask_cors import CORS
import pandas as pd
import joblib
import os
import requests
from datetime import datetime
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

# ─────────────────────────────────────────
# MongoDB — single persistent client
# ─────────────────────────────────────────
MONGO_URI        = os.getenv("MONGO_URI", "")
MONGO_DB         = os.getenv("MONGO_DB", "grabfood")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION", "restaurants")

# Created once at startup, reused for every request (no reconnect overhead)
_mongo_client = MongoClient(
    MONGO_URI,
    serverSelectionTimeoutMS=5000,
    connectTimeoutMS=5000,
    socketTimeoutMS=5000,
    maxPoolSize=10,
    retryWrites=True,
)
_db = _mongo_client[MONGO_DB]

def load_restaurants():
    try:
        docs = list(_db[MONGO_COLLECTION].find({}, {"_id": 0}))
        print(f"✅ Loaded {len(docs)} restaurants from MongoDB.")
        return docs
    except Exception as e:
        print(f"⚠️ Could not load restaurants from MongoDB: {e}")
        return []

# Loaded once at startup, cached in memory — routes never hit MongoDB directly
restaurants = load_restaurants()

# ─────────────────────────────────────────
# Load Models
# ─────────────────────────────────────────
BASE_DIR   = os.path.dirname(__file__)
MODEL1_DIR = os.path.abspath(os.path.join(BASE_DIR, "../ml/final model-1"))
MODEL2_DIR = os.path.abspath(os.path.join(BASE_DIR, "../ml/final model-2"))

model1          = None
model1_defaults = None

try:
    model1          = joblib.load(os.path.join(MODEL1_DIR, "delivery_eta_clean.pkl"))
    model1_defaults = joblib.load(os.path.join(MODEL1_DIR, "defaults_clean.pkl"))
    print("✅ Model 1 loaded")
except Exception as e:
    print("⚠️ Model 1 failed:", e)

model2          = None
model2_features = None

try:
    model2          = joblib.load(os.path.join(MODEL2_DIR, "model2.pkl"))
    model2_features = joblib.load(os.path.join(MODEL2_DIR, "features.pkl"))
    print("✅ Model 2 loaded")
except Exception as e:
    print("⚠️ Model 2 failed:", e)

# ─────────────────────────────────────────
# Weather — cached for 10 minutes
# ─────────────────────────────────────────
WEATHER_API_KEY  = os.getenv("WEATHER_API_KEY", "")
WEATHER_CITY     = os.getenv("WEATHER_CITY", "Chennai")
WEATHER_LABELS   = {0: "Clear", 1: "Cloudy", 2: "Rainy", 3: "Snowy"}

_weather_cache        = {"value": 1, "fetched_at": None}
WEATHER_CACHE_SECONDS = 600  # re-fetch every 10 minutes

def get_weather() -> int:
    """
    Returns numeric weather: 0=Clear, 1=Cloudy, 2=Rainy, 3=Snowy.
    Result is cached for 10 minutes so every API call doesn't trigger a fetch.
    Falls back to 1 (Cloudy) if key missing or call fails.
    """
    now = datetime.now()
    fetched_at = _weather_cache["fetched_at"]

    # Return cached value if still fresh
    if fetched_at and (now - fetched_at).seconds < WEATHER_CACHE_SECONDS:
        return _weather_cache["value"]

    if not WEATHER_API_KEY:
        return 1

    try:
        url  = (
            f"http://api.openweathermap.org/data/2.5/weather"
            f"?q={WEATHER_CITY}&appid={WEATHER_API_KEY}&units=metric"
        )
        data = requests.get(url, timeout=3).json()
        desc = data["weather"][0]["main"].lower()
        if "clear" in desc:
            val = 0
        elif "cloud" in desc:
            val = 1
        elif "rain" in desc or "drizzle" in desc:
            val = 2
        elif "snow" in desc:
            val = 3
        else:
            val = 1
        _weather_cache["value"]      = val
        _weather_cache["fetched_at"] = now
        return val
    except Exception as e:
        print("⚠️ Weather API failed, using cached/default:", e)
        return _weather_cache["value"]

# ─────────────────────────────────────────
# Simulation Helpers
# ─────────────────────────────────────────

def get_time_of_day(hour: int) -> str:
    if 6 <= hour < 12:
        return "Morning"
    elif 12 <= hour < 17:
        return "Afternoon"
    elif 17 <= hour < 21:
        return "Evening"
    else:
        return "Night"

def get_simulated_traffic(hour: int, road_density: str = None) -> str:
    if road_density:
        return road_density
    if hour in range(8, 11) or hour in range(17, 20):
        return "High"
    elif hour in range(11, 17):
        return "Medium"
    else:
        return "Low"

# ─────────────────────────────────────────
# ETA Calculators
# ─────────────────────────────────────────

def calculate_eta_model1(rest: dict, weather_val: int = None) -> float:
    now_hour = datetime.now().hour
    row = {
        "weather":              weather_val if weather_val is not None else get_weather(),
        "traffic_level":        get_simulated_traffic(now_hour, rest.get("Road_traffic_density")),
        "time_of_day":          get_time_of_day(now_hour),
        "preparation_time_min": float(rest.get("preparation_time_min", 15)),
        "queue_length":         float(rest.get("queue_length", 3)),
        "distance_km":          float(rest.get("distance_km", 2.5)),
    }
    if model1:
        try:
            df = pd.DataFrame([row])
            return float(model1.predict(df)[0])
        except Exception as e:
            print("Model1 predict error:", e)
    return float(
        max(row["queue_length"] - 1, 0) * row["preparation_time_min"]
        + row["distance_km"] * 2
    )


def calculate_eta_model2(rest: dict, overrides: dict = None) -> float:
    overrides = overrides or {}
    now_hour  = datetime.now().hour
    row = {
        "distance_km":             float(overrides.get("distance_km",             rest.get("distance_km", 2.5))),
        "Delivery_person_Ratings": float(overrides.get("Delivery_person_Ratings", rest.get("Delivery_person_Ratings", 4.5))),
        "Order_picked_hour":       int(overrides.get("Order_picked_hour",         now_hour)),
        "Road_traffic_density":    overrides.get("Road_traffic_density",           rest.get("Road_traffic_density", "Medium")),
        "Type_of_vehicle":         overrides.get("Type_of_vehicle",                rest.get("Type_of_vehicle", "motorcycle")),
        "multiple_deliveries":     float(overrides.get("multiple_deliveries",      rest.get("multiple_deliveries", 1))),
        "City":                    overrides.get("City",                            rest.get("City", "Urban")),
    }
    if model2:
        try:
            cols = model2_features if model2_features else list(row.keys())
            df   = pd.DataFrame([row])[cols]
            return float(model2.predict(df)[0])
        except Exception as e:
            print("Model2 predict error:", e)
    prep = float(rest.get("preparation_time_min", 10))
    return float(max(row["multiple_deliveries"] - 1, 0) * prep + row["distance_km"] * 2)


def combined_eta(rest: dict, overrides: dict = None) -> dict:
    now_hour    = datetime.now().hour
    weather_val = get_weather()
    traffic     = get_simulated_traffic(now_hour, rest.get("Road_traffic_density"))
    time_label  = get_time_of_day(now_hour)

    eta1 = calculate_eta_model1(rest, weather_val=weather_val)
    eta2 = calculate_eta_model2(rest, overrides=overrides)
    avg  = round((eta1 + eta2) / 2, 1)

    return {
        "eta_minutes":      avg,
        "eta_model1":       round(eta1, 1),
        "eta_model2":       round(eta2, 1),
        "simulated_at":     datetime.now().strftime("%H:%M"),
        "time_of_day":      time_label,
        "traffic":          traffic,
        "weather":          WEATHER_LABELS.get(weather_val, "Cloudy"),
        "distance_km":      rest.get("distance_km"),
        "queue_length":     rest.get("queue_length"),
        "preparation_time": rest.get("preparation_time_min"),
    }

# ─────────────────────────────────────────
# Routes
# ─────────────────────────────────────────

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message":            "GrabFood ETA API is running",
        "model1_loaded":      bool(model1),
        "model2_loaded":      bool(model2),
        "restaurants_loaded": len(restaurants),
        "weather_api":        bool(WEATHER_API_KEY),
    })


@app.route("/restaurants", methods=["GET"])
def get_restaurants():
    return jsonify([
        {
            "id":          r["id"],
            "name":        r["name"],
            "cuisine":     r.get("cuisine", ""),
            "distance_km": r.get("distance_km"),
        }
        for r in restaurants
    ])


@app.route("/restaurant/<int:rest_id>", methods=["GET"])
def get_restaurant(rest_id):
    rest = next((r for r in restaurants if r["id"] == rest_id), None)
    if not rest:
        return jsonify({"error": "Restaurant not found"}), 404

    eta_info = combined_eta(rest)

    better_option = None
    for r in restaurants:
        if r["id"] != rest_id:
            other_eta = round(
                (calculate_eta_model1(r) + calculate_eta_model2(r)) / 2, 1
            )
            if other_eta < eta_info["eta_minutes"]:
                if better_option is None or other_eta < better_option["eta_minutes"]:
                    better_option = {
                        "id":          r["id"],
                        "name":        r["name"],
                        "eta_minutes": other_eta,
                    }

    return jsonify({
        "id":            rest["id"],
        "name":          rest["name"],
        "cuisine":       rest.get("cuisine", ""),
        "menu":          rest.get("menu", []),
        **eta_info,
        "better_option": better_option,
    })


@app.route("/eta", methods=["POST"])
def predict_eta():
    """
    Minimal:  { "restaurant_id": 1 }

    With overrides:
    {
      "restaurant_id": 1,
      "Road_traffic_density": "High",
      "Type_of_vehicle": "scooter",
      "Delivery_person_Ratings": 4.9,
      "multiple_deliveries": 0
    }
    """
    payload = request.get_json(force=True) or {}

    if "restaurant_id" not in payload:
        return jsonify({"error": "restaurant_id is required"}), 400

    rest = next((r for r in restaurants if r["id"] == int(payload["restaurant_id"])), None)
    if not rest:
        return jsonify({"error": "Restaurant not found"}), 404

    overrides = {k: v for k, v in payload.items() if k != "restaurant_id"}
    result    = combined_eta(rest, overrides)

    return jsonify({
        "restaurant_id":   rest["id"],
        "restaurant_name": rest["name"],
        **result,
    })


@app.route("/similar-restaurants", methods=["GET"])
def get_similar_restaurants():
    result = []
    for r in restaurants:
        eta = round(
            (calculate_eta_model1(r) + calculate_eta_model2(r)) / 2, 1
        )
        result.append({
            "id":          r["id"],
            "name":        r["name"],
            "cuisine":     r.get("cuisine", ""),
            "distance_km": r.get("distance_km"),
            "eta_minutes": eta,
        })
    result.sort(key=lambda x: x["eta_minutes"])
    return jsonify(result)


@app.route("/reload-restaurants", methods=["POST"])
def reload_restaurants():
    global restaurants
    restaurants = load_restaurants()
    return jsonify({"message": f"Reloaded {len(restaurants)} restaurants from MongoDB."})

@app.route("/debug", methods=["GET"])
def debug():
    now_hour    = datetime.now().hour
    weather_val = get_weather()
    return jsonify({
        "current_time":     datetime.now().strftime("%H:%M:%S"),
        "current_hour":     now_hour,
        "time_of_day":      get_time_of_day(now_hour),
        "traffic_simulated": get_simulated_traffic(now_hour),
        "weather_value":    weather_val,
        "weather_label":    WEATHER_LABELS.get(weather_val, "Unknown"),
        "weather_api_active": bool(WEATHER_API_KEY),
        "weather_city":     WEATHER_CITY,
        "model1_loaded":    bool(model1),
        "model2_loaded":    bool(model2),
        "restaurants":      [
            {
                "id":               r["id"],
                "name":             r["name"],
                "distance_km":      r.get("distance_km"),
                "queue_length":     r.get("queue_length"),
                "preparation_time": r.get("preparation_time_min"),
                "traffic_from_db":  r.get("Road_traffic_density"),
                "city":             r.get("City"),
                "vehicle":          r.get("Type_of_vehicle"),
                "rating":           r.get("Delivery_person_Ratings"),
            }
            for r in restaurants
        ]
    })

# ─────────────────────────────────────────
# Run
# ─────────────────────────────────────────
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)