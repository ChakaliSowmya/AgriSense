
from flask import Flask, render_template, request, jsonify
import sqlite3
import os
import random
from datetime import datetime

app = Flask(__name__)

DATABASE = "agrisense.db"


# ---------------- DATABASE ----------------

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def initialize():

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS crops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            area REAL NOT NULL,
            season TEXT,
            status TEXT DEFAULT 'Growing'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS soil_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nitrogen REAL,
            phosphorus REAL,
            potassium REAL,
            ph REAL,
            recommendation TEXT,
            created_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS irrigation_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            crop TEXT,
            moisture REAL,
            recommendation TEXT,
            created_at TEXT
        )
    """)

    cursor.execute("SELECT COUNT(*) FROM crops")

    if cursor.fetchone()[0] == 0:
        cursor.executemany("""
            INSERT INTO crops (name, area, season, status)
            VALUES (?, ?, ?, ?)
        """, [
            ("Rice", 2.5, "Kharif", "Growing"),
            ("Wheat", 1.5, "Rabi", "Growing"),
            ("Cotton", 3.0, "Kharif", "Harvesting")
        ])

    conn.commit()
    conn.close()


# ---------------- HOME ----------------

@app.route("/")
def home():
    return render_template("index.html")


# ---------------- DASHBOARD ----------------

@app.route("/api/summary")
def summary():

    conn = get_db()

    crop_count = conn.execute(
        "SELECT COUNT(*) FROM crops"
    ).fetchone()[0]

    total_area = conn.execute(
        "SELECT COALESCE(SUM(area), 0) FROM crops"
    ).fetchone()[0]

    soil_count = conn.execute(
        "SELECT COUNT(*) FROM soil_reports"
    ).fetchone()[0]

    conn.close()

    return jsonify({
        "total_crops": crop_count,
        "total_area": round(total_area, 2),
        "soil_reports": soil_count,
        "system_status": "Active"
    })


# ---------------- CROP MANAGEMENT ----------------

@app.route("/api/crops", methods=["GET"])
def get_crops():

    conn = get_db()
    crops = conn.execute(
        "SELECT * FROM crops ORDER BY id DESC"
    ).fetchall()
    conn.close()

    return jsonify([dict(crop) for crop in crops])


@app.route("/api/crops", methods=["POST"])
def add_crop():

    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()
    season = str(data.get("season", "")).strip()

    try:
        area = float(data.get("area", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Enter a valid crop area"}), 400

    if not name or area <= 0:
        return jsonify({"error": "Crop name and positive area are required"}), 400

    conn = get_db()
    cursor = conn.execute("""
        INSERT INTO crops (name, area, season)
        VALUES (?, ?, ?)
    """, (name, area, season))

    crop_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Crop added successfully",
        "id": crop_id
    }), 201


@app.route("/api/crops/<int:crop_id>", methods=["PUT", "DELETE"])
def manage_crop(crop_id):

    conn = get_db()

    if request.method == "DELETE":

        conn.execute(
            "DELETE FROM crops WHERE id = ?",
            (crop_id,)
        )
        conn.commit()
        conn.close()

        return jsonify({"message": "Crop deleted successfully"})

    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()
    season = str(data.get("season", "")).strip()

    try:
        area = float(data.get("area", 0))
    except (TypeError, ValueError):
        conn.close()
        return jsonify({"error": "Invalid crop area"}), 400

    if not name or area <= 0:
        conn.close()
        return jsonify({"error": "Valid crop name and area required"}), 400

    conn.execute("""
        UPDATE crops
        SET name = ?, area = ?, season = ?
        WHERE id = ?
    """, (name, area, season, crop_id))

    conn.commit()
    conn.close()

    return jsonify({"message": "Crop updated successfully"})


# ---------------- SOIL ANALYSIS ----------------

@app.route("/api/soil-analysis", methods=["POST"])
def soil_analysis():

    data = request.get_json(silent=True) or {}

    try:
        nitrogen = float(data.get("nitrogen", 0))
        phosphorus = float(data.get("phosphorus", 0))
        potassium = float(data.get("potassium", 0))
        ph = float(data.get("ph", 7))
    except (TypeError, ValueError):
        return jsonify({"error": "Enter valid soil values"}), 400

    if not all(0 <= v <= 2000 for v in
               [nitrogen, phosphorus, potassium]) or not 0 <= ph <= 14:
        return jsonify({"error": "Soil values are outside valid input limits"}), 400

    if ph < 5.5:
        recommendation = "Soil is acidic. Consider a soil-test-based lime application."
    elif ph > 7.5:
        recommendation = "Soil is alkaline. Check nutrient availability and consult a soil expert."
    else:
        recommendation = "Soil pH is in a generally suitable range for many crops."

    conn = get_db()
    conn.execute("""
        INSERT INTO soil_reports
        (nitrogen, phosphorus, potassium, ph, recommendation, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        nitrogen, phosphorus, potassium, ph,
        recommendation, datetime.now().isoformat()
    ))
    conn.commit()
    conn.close()

    return jsonify({
        "nitrogen": nitrogen,
        "phosphorus": phosphorus,
        "potassium": potassium,
        "ph": ph,
        "recommendation": recommendation
    })


# ---------------- CROP RECOMMENDATION ----------------

@app.route("/api/crop-recommendation", methods=["POST"])
def crop_recommendation():

    data = request.get_json(silent=True) or {}

    try:
        ph = float(data.get("ph", 7))
        rainfall = float(data.get("rainfall", 100))
        temperature = float(data.get("temperature", 25))
    except (TypeError, ValueError):
        return jsonify({"error": "Enter valid environmental values"}), 400

    if not 0 <= ph <= 14 or not 0 <= rainfall <= 10000 or not -20 <= temperature <= 60:
        return jsonify({"error": "Values are outside allowed limits"}), 400

    if rainfall >= 150 and 20 <= temperature <= 35:
        crops = ["Rice", "Sugarcane", "Maize"]
    elif rainfall >= 50 and temperature >= 20:
        crops = ["Cotton", "Groundnut", "Millets"]
    else:
        crops = ["Wheat", "Chickpea", "Mustard"]

    return jsonify({
        "recommended_crops": crops,
        "note": "Preliminary suggestions only. Confirm with local soil testing and agricultural experts."
    })


# ---------------- WEATHER DEMO ----------------

@app.route("/api/weather")
def weather():

    return jsonify({
        "temperature": 29,
        "humidity": 65,
        "rainfall": 12,
        "condition": "Partly Cloudy",
        "source": "Demo data - not a live weather feed"
    })


# ---------------- MARKET PRICES DEMO ----------------

@app.route("/api/market-prices")
def market_prices():

    prices = [
        {"crop": "Rice", "price": 2400, "unit": "per quintal"},
        {"crop": "Wheat", "price": 2275, "unit": "per quintal"},
        {"crop": "Cotton", "price": 7200, "unit": "per quintal"},
        {"crop": "Maize", "price": 2200, "unit": "per quintal"},
        {"crop": "Groundnut", "price": 5800, "unit": "per quintal"}
    ]

    return jsonify({
        "prices": prices,
        "source": "Illustrative demo prices - verify local mandi rates"
    })


# ---------------- SMART IRRIGATION ----------------

@app.route("/api/irrigation", methods=["POST"])
def irrigation():

    data = request.get_json(silent=True) or {}

    crop = str(data.get("crop", "Unknown")).strip()

    try:
        moisture = float(data.get("moisture", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Enter valid soil moisture"}), 400

    if not 0 <= moisture <= 100:
        return jsonify({"error": "Moisture must be between 0 and 100"}), 400

    if moisture < 30:
        recommendation = "Soil moisture is low. Irrigation may be needed."
    elif moisture < 60:
        recommendation = "Soil moisture is moderate. Monitor the crop."
    else:
        recommendation = "Soil moisture is high. Avoid unnecessary watering."

    conn = get_db()
    conn.execute("""
        INSERT INTO irrigation_reports
        (crop, moisture, recommendation, created_at)
        VALUES (?, ?, ?, ?)
    """, (crop, moisture, recommendation, datetime.now().isoformat()))

    conn.commit()
    conn.close()

    return jsonify({
        "crop": crop,
        "moisture": moisture,
        "recommendation": recommendation
    })


# ---------------- ANALYTICS ----------------

@app.route("/api/analytics")
def analytics():

    conn = get_db()

    crops = conn.execute("""
        SELECT name, SUM(area) AS area
        FROM crops
        GROUP BY name
    """).fetchall()

    reports = conn.execute("""
        SELECT COUNT(*) FROM soil_reports
    """).fetchone()[0]

    conn.close()

    return jsonify({
        "crop_distribution": [dict(c) for c in crops],
        "soil_reports": reports
    })


# ---------------- DISEASE DETECTION ----------------

@app.route("/api/disease-detection", methods=["POST"])
def disease_detection():

    if "image" not in request.files:
        return jsonify({"error": "Please upload a leaf image"}), 400

    image_file = request.files["image"]

    if not image_file.filename:
        return jsonify({"error": "No image selected"}), 400

    # This endpoint currently accepts the upload but does not
    # diagnose the plant. A trained image model must be connected.

    return jsonify({
        "status": "Image received",
        "message": "Image upload successful. Connect a trained plant disease detection model for diagnosis."
    })


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    initialize()
    app.run(debug=True)
