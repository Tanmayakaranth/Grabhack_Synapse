# app.py
from flask import Flask, request, jsonify
from flask_cors import CORS
import pandas as pd
import joblib
import os
from datetime import datetime

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

# --------- Load Model 1 (existing) ----------
model1_path = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../ml/final model-1/delivery_eta_clean.pkl")
)
model1 = None
try:
    model1 = joblib.load(model1_path)
    print("Loaded Model 1 from:", model1_path)
except Exception as e:
    print("⚠️ Could not load Model 1 (delivery_eta_clean.pkl). Falling back. Error:", e)

# --------- Load Model 2 (new) ----------
# We expect to have at least model2.pkl (which may include preprocessing),
# optionally preprocessor.pkl and features.pkl if you saved them separately.
model2 = None
preprocessor2 = None
model2_features = None

base_model2_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../ml/final model-2"))
model2_paths = {
    "model2": os.path.join(base_model2_dir, "model2.pkl"),
    "preprocessor": os.path.join(base_model2_dir, "preprocessor.pkl"),
    "features": os.path.join(base_model2_dir, "features.pkl"),
}

try:
    if os.path.exists(model2_paths["model2"]):
        model2 = joblib.load(model2_paths["model2"])
        print("Loaded model2 from:", model2_paths["model2"])
    else:
        # try local file name as fallback
        if os.path.exists(os.path.join(os.path.dirname(__file__), "model2.pkl")):
            model2 = joblib.load(os.path.join(os.path.dirname(__file__), "model2.pkl"))
            print("Loaded model2 from local model2.pkl")
except Exception as e:
    print("⚠️ Could not load model2.pkl:", e)

try:
    if os.path.exists(model2_paths["preprocessor"]):
        preprocessor2 = joblib.load(model2_paths["preprocessor"])
        print("Loaded preprocessor.pkl from:", model2_paths["preprocessor"])
except Exception:
    # not fatal - model2 pipeline might already contain preprocessor
    preprocessor2 = None

try:
    if os.path.exists(model2_paths["features"]):
        model2_features = joblib.load(model2_paths["features"])
        print("Loaded features.pkl from:", model2_paths["features"])
except Exception:
    model2_features = None

# ---------------- Dummy restaurants (same as you had) ----------------
restaurants = [
    {
        "id": 1,
        "name": "Spice Hub",
        "queue_length": 5,
        "preparation_time_min": 15,
        "distance_km": 2.5,
        "menu": ["Paneer Tikka", "Butter Naan", "Biryani"]
    },
    {
        "id": 2,
        "name": "Grill House",
        "queue_length": 3,
        "preparation_time_min": 10,
        "distance_km": 3.0,
        "menu": ["Burger", "Fries", "Coke", "Wrap"]
    },
    {
        "id": 3,
        "name": "Indian Delight",
        "queue_length": 2,
        "preparation_time_min": 12,
        "distance_km": 3.5,
        "menu": ["Paneer Tikka", "Butter Naan", "Biryani"]
    }
]

# ---------------- Model 1 ETA (existing) ----------------
def calculate_eta_model1(rest):
    """Existing model behavior used by /restaurant/<id> (Model 1)."""
    if model1:
        df = pd.DataFrame([{
            "weather": 1,
            "traffic_level": 2,
            "time_of_day": 1,
            "preparation_time_min": rest["preparation_time_min"],
            "queue_length": rest["queue_length"],
            "distance_km": rest["distance_km"]
        }])
        try:
            return float(model1.predict(df)[0])
        except Exception as e:
            print("Model1 predict error:", e)
    # fallback heuristic if model1 not available / fails
    return float(max(rest["queue_length"] - 1, 0) * rest["preparation_time_min"] + rest["distance_km"] * 2)


# ---------------- Model 2 ETA (new) ----------------
def build_model2_input(payload: dict, rest: dict = None):
    """
    Build a single-row DataFrame with columns expected by model2.
    If payload contains keys, use them; otherwise fall back to restaurant info or defaults.
    Expected features (from your training): 
      ["distance_km", "Delivery_person_Ratings", "Order_picked_hour", 
       "Road_traffic_density", "Type_of_vehicle", "multiple_deliveries", "City"]
    """
    # defaults
    now_hour = datetime.now().hour
    vals = {
        "distance_km": None,
        "Delivery_person_Ratings": payload.get("Delivery_person_Ratings", 4.5),
        "Order_picked_hour": payload.get("Order_picked_hour", now_hour),
        "Road_traffic_density": payload.get("Road_traffic_density", "Medium"),
        "Type_of_vehicle": payload.get("Type_of_vehicle", "motorcycle"),
        "multiple_deliveries": payload.get("multiple_deliveries", 1),
        "City": payload.get("City", "Urban")
    }

    # distance: prefer explicit payload, then restaurant distance, else fallback 2.5
    if "distance_km" in payload and payload["distance_km"] is not None:
        vals["distance_km"] = float(payload["distance_km"])
    elif rest is not None and rest.get("distance_km") is not None:
        vals["distance_km"] = float(rest["distance_km"])
    else:
        vals["distance_km"] = float(payload.get("estimated_distance_km", 2.5))

    # ensure numeric types
    try:
        vals["Delivery_person_Ratings"] = float(vals["Delivery_person_Ratings"])
    except Exception:
        vals["Delivery_person_Ratings"] = 4.5

    try:
        vals["Order_picked_hour"] = int(vals["Order_picked_hour"])
    except Exception:
        vals["Order_picked_hour"] = now_hour

    # multiple_deliveries could be 'NaN' or string - make numeric or categorical string as used in training
    # if model expects numeric for multiple_deliveries, convert; otherwise keep as-is
    try:
        # try convert to numeric
        vals["multiple_deliveries"] = float(vals["multiple_deliveries"])
    except Exception:
        # leave as string (the encoder in training used OneHotEncoder on string form)
        vals["multiple_deliveries"] = vals["multiple_deliveries"]

    # Build DataFrame in the right order if features list exists
    if model2_features and isinstance(model2_features, (list, tuple)):
        row = {}
        for f in model2_features:
            # use case-insensitive match (just in case)
            if f in vals:
                row[f] = vals[f]
            else:
                # if missing feature, try lower-cased mapping
                row[f] = vals.get(f, vals.get(f.lower(), None))
        df = pd.DataFrame([row])
    else:
        # fallback: create DataFrame with expected keys
        df = pd.DataFrame([vals])

    return df


def calculate_eta_model2(payload):
    """
    payload: dict, may include restaurant_id and/or explicit feature values.
    Returns float ETA predicted by model2 or fallback heuristic.
    """
    rest = None
    if "restaurant_id" in payload:
        rest = next((r for r in restaurants if r["id"] == int(payload["restaurant_id"])), None)

    df = build_model2_input(payload, rest)

    if model2:
        try:
            # If model2 is a pipeline expecting the raw DataFrame, pass it directly
            pred = model2.predict(df)
            if hasattr(pred, "__len__"):
                return float(pred[0])
            else:
                return float(pred)
        except Exception as e:
            print("Model2 predict error:", e)

    # fallback if model2 missing/fails: simple heuristic (similar to previous fallback)
    try:
        # Use queue_length only if restaurant present
        q = (rest.get("queue_length") if rest else payload.get("queue_length", 1))
        prep = (rest.get("preparation_time_min") if rest else payload.get("preparation_time_min", 10))
        dist = float(df.iloc[0].get("distance_km", 2.5))
        return float(max(int(q) - 1, 0) * float(prep) + dist * 2)
    except Exception:
        return float(25.0)  # last resort


# ---------------- Routes ----------------

@app.route("/restaurants", methods=["GET"])
def get_restaurants():
    return jsonify([
        {"id": r["id"], "name": r["name"], "distance_km": r["distance_km"]}
        for r in restaurants
    ])


@app.route("/restaurant/<int:rest_id>", methods=["GET"])
def get_restaurant(rest_id):
    selected = next((r for r in restaurants if r["id"] == rest_id), None)
    if not selected:
        return jsonify({"error": "Restaurant not found"}), 404

    selected_eta = calculate_eta_model1(selected)

    # Check for a faster option
    better_option = None
    for r in restaurants:
        if r["id"] != rest_id:
            other_eta = calculate_eta_model1(r)
            if other_eta < selected_eta:
                better_option = {
                    "id": r["id"],
                    "name": r["name"],
                    "eta": other_eta
                }

    return jsonify({
        "id": selected["id"],
        "name": selected["name"],
        "eta": selected_eta,
        "better_option": better_option,
        "menu": selected["menu"]
    })


@app.route("/similar-restaurants", methods=["GET"])
def get_similar_restaurants():
    result = []
    for r in restaurants:
        eta = calculate_eta_model1(r)
        result.append({"id": r["id"], "name": r["name"], "prepTime": eta})
    return jsonify(result)


@app.route("/predict_model2", methods=["POST"])
def predict_model2():
    """
    POST /predict_model2
    JSON payload examples:
    1) minimal: {"restaurant_id": 2}
    2) with explicit features:
       {
         "restaurant_id": 1,
         "distance_km": 2.8,
         "Delivery_person_Ratings": 4.7,
         "Order_picked_hour": 18,
         "Road_traffic_density": "High",
         "Type_of_vehicle": "motorcycle",
         "multiple_deliveries": 1,
         "City": "Urban"
       }
    Response: {"eta": 28.3}
    """
    try:
        payload = request.get_json(force=True) or {}
    except Exception:
        return jsonify({"error": "Invalid JSON"}), 400

    try:
        eta_val = calculate_eta_model2(payload)
        return jsonify({"eta": float(eta_val)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/", methods=["GET"])
def home():
    return jsonify({"message": "API is running", "model1_loaded": bool(model1), "model2_loaded": bool(model2)})


# ---------------- Run ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)

    '''# app.py
from flask import Flask, request, jsonify
from flask_cors import CORS
import pandas as pd
import joblib
import os
from datetime import datetime
import requests

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

# ---------------- WEATHER SETTINGS ----------------
WEATHER_API_KEY = "YOUR_OPENWEATHERMAP_KEY"  # 🔹 Replace with your key

def map_weather_to_model(weather_desc):
    """
    Map weather description to numeric feature expected by your model.
    Example:
      Clear -> 0
      Clouds -> 1
      Rain/Drizzle -> 2
      Snow -> 3
      Default -> 1
    """
    weather_desc = weather_desc.lower()
    if "clear" in weather_desc:
        return 0
    elif "cloud" in weather_desc:
        return 1
    elif "rain" in weather_desc or "drizzle" in weather_desc:
        return 2
    elif "snow" in weather_desc:
        return 3
    else:
        return 1

def get_weather_feature(city="Bangalore"):
    """Fetch real-time weather and convert to model feature."""
    try:
        url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={WEATHER_API_KEY}&units=metric"
        res = requests.get(url)
        data = res.json()
        if res.status_code != 200:
            return 1  # default fallback
        return map_weather_to_model(data["weather"][0]["main"])
    except Exception as e:
        print("Weather fetch failed:", e)
        return 1  # fallback


# --------- Load Model 1 (existing) ----------
model1_path = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../ml/final model-1/delivery_eta_clean.pkl")
)
model1 = None
try:
    model1 = joblib.load(model1_path)
    print("Loaded Model 1 from:", model1_path)
except Exception as e:
    print("⚠️ Could not load Model 1 (delivery_eta_clean.pkl). Error:", e)

# --------- Load Model 2 (new) ----------
model2 = None
preprocessor2 = None
model2_features = None

base_model2_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../ml/final model-2"))
model2_paths = {
    "model2": os.path.join(base_model2_dir, "model2.pkl"),
    "preprocessor": os.path.join(base_model2_dir, "preprocessor.pkl"),
    "features": os.path.join(base_model2_dir, "features.pkl"),
}

try:
    if os.path.exists(model2_paths["model2"]):
        model2 = joblib.load(model2_paths["model2"])
        print("Loaded model2 from:", model2_paths["model2"])
except Exception as e:
    print("⚠️ Could not load model2.pkl:", e)

try:
    if os.path.exists(model2_paths["preprocessor"]):
        preprocessor2 = joblib.load(model2_paths["preprocessor"])
        print("Loaded preprocessor.pkl from:", model2_paths["preprocessor"])
except Exception:
    preprocessor2 = None

try:
    if os.path.exists(model2_paths["features"]):
        model2_features = joblib.load(model2_paths["features"])
        print("Loaded features.pkl from:", model2_paths["features"])
except Exception:
    model2_features = None


# ---------------- Dummy restaurants ----------------
restaurants = [
    {"id": 1, "name": "Spice Hub", "queue_length": 5, "preparation_time_min": 15, "distance_km": 2.5,
     "menu": ["Paneer Tikka", "Butter Naan", "Biryani"]},
    {"id": 2, "name": "Grill House", "queue_length": 3, "preparation_time_min": 10, "distance_km": 3.0,
     "menu": ["Burger", "Fries", "Coke", "Wrap"]},
    {"id": 3, "name": "Indian Delight", "queue_length": 2, "preparation_time_min": 12, "distance_km": 3.5,
     "menu": ["Paneer Tikka", "Butter Naan", "Biryani"]}
]


# ---------------- Model 1 ETA ----------------
def calculate_eta_model1(rest):
    """Existing model behavior with real-time weather."""
    weather_value = get_weather_feature()
    if model1:
        df = pd.DataFrame([{
            "weather": weather_value,
            "traffic_level": 2,
            "time_of_day": 1,
            "preparation_time_min": rest["preparation_time_min"],
            "queue_length": rest["queue_length"],
            "distance_km": rest["distance_km"]
        }])
        try:
            return float(model1.predict(df)[0])
        except Exception as e:
            print("Model1 predict error:", e)
    # fallback heuristic
    return float(max(rest["queue_length"] - 1, 0) * rest["preparation_time_min"] + rest["distance_km"] * 2)


# ---------------- Model 2 ETA ----------------
def build_model2_input(payload: dict, rest: dict = None):
    now_hour = datetime.now().hour
    vals = {
        "distance_km": payload.get("distance_km") or (rest["distance_km"] if rest else 2.5),
        "Delivery_person_Ratings": payload.get("Delivery_person_Ratings", 4.5),
        "Order_picked_hour": payload.get("Order_picked_hour", now_hour),
        "Road_traffic_density": payload.get("Road_traffic_density", "Medium"),
        "Type_of_vehicle": payload.get("Type_of_vehicle", "motorcycle"),
        "multiple_deliveries": payload.get("multiple_deliveries", 1),
        "City": payload.get("City", "Urban"),
        "weather": get_weather_feature(payload.get("City", "Bangalore"))
    }

    # Ensure numeric types
    vals["Delivery_person_Ratings"] = float(vals["Delivery_person_Ratings"])
    vals["Order_picked_hour"] = int(vals["Order_picked_hour"])
    try:
        vals["multiple_deliveries"] = float(vals["multiple_deliveries"])
    except Exception:
        vals["multiple_deliveries"] = vals["multiple_deliveries"]

    # Build DataFrame
    if model2_features and isinstance(model2_features, (list, tuple)):
        row = {f: vals.get(f, None) for f in model2_features}
        df = pd.DataFrame([row])
    else:
        df = pd.DataFrame([vals])
    return df


def calculate_eta_model2(payload):
    rest = None
    if "restaurant_id" in payload:
        rest = next((r for r in restaurants if r["id"] == int(payload["restaurant_id"])), None)
    df = build_model2_input(payload, rest)
    if model2:
        try:
            pred = model2.predict(df)
            return float(pred[0]) if hasattr(pred, "__len__") else float(pred)
        except Exception as e:
            print("Model2 predict error:", e)
    # fallback heuristic
    q = rest.get("queue_length") if rest else payload.get("queue_length", 1)
    prep = rest.get("preparation_time_min") if rest else payload.get("preparation_time_min", 10)
    dist = float(df.iloc[0].get("distance_km", 2.5))
    return float(max(int(q) - 1, 0) * float(prep) + dist * 2)


# ---------------- ROUTES ----------------
@app.route("/restaurants", methods=["GET"])
def get_restaurants():
    return jsonify([{"id": r["id"], "name": r["name"], "distance_km": r["distance_km"]} for r in restaurants])


@app.route("/restaurant/<int:rest_id>", methods=["GET"])
def get_restaurant(rest_id):
    selected = next((r for r in restaurants if r["id"] == rest_id), None)
    if not selected:
        return jsonify({"error": "Restaurant not found"}), 404
    selected_eta = calculate_eta_model1(selected)
    # Check for a faster option
    better_option = None
    for r in restaurants:
        if r["id"] != rest_id:
            other_eta = calculate_eta_model1(r)
            if other_eta < selected_eta:
                better_option = {"id": r["id"], "name": r["name"], "eta": other_eta}
    return jsonify({
        "id": selected["id"],
        "name": selected["name"],
        "eta": selected_eta,
        "better_option": better_option,
        "menu": selected["menu"]
    })


@app.route("/similar-restaurants", methods=["GET"])
def get_similar_restaurants():
    result = [{"id": r["id"], "name": r["name"], "prepTime": calculate_eta_model1(r)} for r in restaurants]
    return jsonify(result)


@app.route("/predict_model2", methods=["POST"])
def predict_model2():
    try:
        payload = request.get_json(force=True) or {}
    except Exception:
        return jsonify({"error": "Invalid JSON"}), 400
    try:
        eta_val = calculate_eta_model2(payload)
        return jsonify({"eta": float(eta_val)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/real_weather/<city>", methods=["GET"])
def real_weather(city):
    try:
        url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={WEATHER_API_KEY}&units=metric"
        res = requests.get(url)
        data = res.json()
        if res.status_code != 200:
            return jsonify({"error": data.get("message", "Failed to fetch weather")}), 400
        weather_value = map_weather_to_model(data["weather"][0]["main"])
        return jsonify({
            "city": data["name"],
            "weather_value": weather_value,
            "temperature": data["main"]["temp"],
            "description": data["weather"][0]["description"]
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/", methods=["GET"])
def home():
    return jsonify({"message": "API is running", "model1_loaded": bool(model1), "model2_loaded": bool(model2)})


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
'''

