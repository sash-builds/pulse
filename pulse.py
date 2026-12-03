import requests
import os
import json
import csv
import io
import sqlite3
from dotenv import load_dotenv

load_dotenv()

fred_api_key = os.environ["FRED_API_KEY"]
bls_api_key = os.environ["BLS_API_KEY"]


def get_fred_series(series_id, units=None):
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": fred_api_key,
        "file_type": "json"
    }
    if units:
        params["units"] = units
    response = requests.get(url, params=params)
    data = response.json()
    
    fred_data = []
    for item in data["observations"]:
        entry = {"date": item["date"], "value": item["value"]}
        fred_data.append(entry)
    
    return fred_data


def get_bls_series(series_id, start_year, end_year):
    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    payload = {
        "seriesid": [series_id],
        "startyear": start_year,
        "endyear": end_year,
        "registrationkey": bls_api_key
    }
    response = requests.post(url, data=json.dumps(payload), headers={"Content-Type": "application/json"})
    data = response.json()
    
    results = data["Results"]["series"][0]["data"]
    
    bls_data = []
    for item in results:
        month = item["period"].replace("M", "")
        date = f"{item['year']}-{month}-01"
        entry = {"date": date, "value": item["value"]}
        bls_data.append(entry)
    
    return bls_data


def get_ons_series(url):
    response = requests.get(url)
    reader = csv.reader(io.StringIO(response.text))
    rows = list(reader)
    
    ons_data = []
    for row in rows:
        if "Q" in row[0] and len(row) == 2:
            ons_data.append({"date": row[0], "value": row[1]})
    
    return ons_data

def save_to_database(data, source, indicator_name, country):
    conn = sqlite3.connect("pulse.db")
    cursor = conn.cursor()
    
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS indicators (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT,
        indicator_name TEXT,
        date TEXT,
        value TEXT,
        country TEXT,
        UNIQUE (source, indicator_name, date)
    )
    
    """)
    
    for entry in data:
        if entry["value"] == ".":
            continue
        cursor.execute(
            "INSERT OR IGNORE INTO indicators (source, indicator_name, date, value, country) VALUES (?, ?, ?, ?, ?)",
            (source, indicator_name, entry["date"], entry["value"], country)
        )
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    save_to_database(get_fred_series("GDPC1", units="pch"), "FRED", "US GDP Growth", "US")
    save_to_database(get_fred_series("UNRATE"), "FRED", "US Unemployment Rate", "US")
    save_to_database(get_bls_series("LNS14000000", "2023", "2024"), "BLS", "US Unemployment Rate (BLS)", "US")
    save_to_database(get_ons_series("https://www.ons.gov.uk/generator?format=csv&uri=/economy/grossdomesticproductgdp/timeseries/ihyq/pn2"), "ONS", "UK GDP Growth", "UK")