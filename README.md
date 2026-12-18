# SPOTTER – Weather-Aware Truck Routing

Full-stack weather-aware truck routing platform built with a Django REST backend and a React + TypeScript + Leaflet frontend.

## Structure

- `backend/` — Django + Django REST Framework API (`/api/geocode/`, `/api/routes/`), OpenRouteService routing, WeatherAPI hourly forecasts, checkpoint generation, weather risk engine, and route safety ranking.
- `frontend/` — React + TypeScript + Vite dashboard with Leaflet route map, `leaflet.heat` weather risk heatmap, 0–48h forecast slider, weather intelligence summary, and safety overview.

## Setup

### Backend

1. Create and activate a Python virtual environment inside `backend/`.
2. Install dependencies (`django`, `djangorestframework`, `django-cors-headers`, `requests`, `python-dotenv`).
3. Copy `backend/.env.example` to `backend/.env` and add your `ORS_API_KEY` and `WEATHERAPI_KEY`.
4. Run migrations and tests:
   ```powershell
   cd backend
   python manage.py migrate
   python manage.py test -v 2
   python manage.py runserver 127.0.0.1:8000
   ```

### Frontend

```powershell
cd frontend
npm install
npm run lint
npm run build
npm run dev
```
