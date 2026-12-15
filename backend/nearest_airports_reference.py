
import pandas as pd
import requests
from math import radians, sin, cos, sqrt, atan2
import os

# Load airport information
airports = pd.read_csv(os.path.join(os.path.dirname(_file_), "..", "data", "airports.csv"))

# Enter aircraft ICAO24
icao24 = input("Enter aircraft ICAO24 code: ").strip().lower()

# Get live aircraft data from OpenSky
url = "https://opensky-network.org/api/states/all"

try:
    response = requests.get(
        url,
        params={"icao24": icao24},
        timeout=20
    )
    response.raise_for_status()

    data = response.json()
    states = data.get("states")

    if not states:
        print("Aircraft not found or live position unavailable.")
        raise SystemExit

    flight = states[0]

    flight_lon = flight[5]
    flight_lat = flight[6]

    if flight_lat is None or flight_lon is None:
        print("Aircraft position is currently unavailable.")
        raise SystemExit

    print("\nLive Aircraft Information")
    print("ICAO24:", flight[0])
    print("Callsign:", flight[1])
    print("Latitude:", flight_lat)
    print("Longitude:", flight_lon)

    # Calculate distance using Haversine formula
    def calculate_distance(lat1, lon1, lat2, lon2):
        R = 6371

        lat1, lon1, lat2, lon2 = map(
            radians, [lat1, lon1, lat2, lon2]
        )

        dlat = lat2 - lat1
        dlon = lon2 - lon1

        a = (
            sin(dlat / 2)**2
            + cos(lat1) * cos(lat2) * sin(dlon / 2)**2
        )

        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        return R * c

    # Remove airports with missing coordinates
    airports = airports.dropna(
        subset=["latitude_deg", "longitude_deg"]
    ).copy()

    # Calculate distances
    airports["distance_km"] = airports.apply(
        lambda row: calculate_distance(
            flight_lat, flight_lon,
            row["latitude_deg"], row["longitude_deg"]
        ),
        axis=1
    )

    # Display five nearest airports
    nearest = airports.nsmallest(5, "distance_km")

    print("\n5 Nearest Airports:\n")

    print(
        nearest[["name", "ident", "distance_km"]]
        .to_string(index=False)
    )

except requests.exceptions.RequestException as error:
    print("Unable to retrieve live flight data:", error)
