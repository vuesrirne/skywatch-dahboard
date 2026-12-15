"""Local API smoke checks. Run with: python smoke_test.py"""
from app import app
from database import init_db

def main():
    init_db()
    client = app.test_client()
    paths = [
        "/api/health", "/api/config", "/api/analytics/summary?scope=world",
        "/api/analytics/countries?scope=world", "/api/aircraft?scope=world&limit=5",
        "/api/flights/search?scope=world&q=", "/api/anomalies?scope=world",
        "/api/airports/search?q=Hyderabad", "/api/reports/export?scope=world&kind=activity",
    ]
    for path in paths:
        response = client.get(path)
        print(response.status_code, path)
        assert response.status_code == 200, response.get_data(as_text=True)
    print("SkyWatch API smoke test passed. Live provider connectivity is checked separately by /api/health.")

if __name__ == "__main__":
    main()
