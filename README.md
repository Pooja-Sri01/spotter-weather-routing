# SPOTTER – Weather-Aware Truck Routing

![Django](https://img.shields.io/badge/Django-5.2-092E20?style=flat-square&logo=django&logoColor=white)
![Django REST Framework](https://img.shields.io/badge/DRF-3.18-A30000?style=flat-square)
![React](https://img.shields.io/badge/React-19.3-61DAFB?style=flat-square&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-7.0-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8.4-646CFF?style=flat-square&logo=vite&logoColor=white)
![Leaflet](https://img.shields.io/badge/Leaflet-1.9-199900?style=flat-square&logo=leaflet&logoColor=white)

SPOTTER is a full-stack weather-aware truck routing and safety intelligence application. It evaluates up to three heavy-goods vehicle (HGV) route alternatives against hourly weather forecasts along distance-based checkpoints, applies truck-load-dependent hazard rules, excludes unsafe `NO_TRAVEL` corridors from recommendation, and visualizes checkpoint conditions on an interactive Leaflet map with a risk-colored weather heatmap and a 0–48-hour forecast slider.

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [How the Application Works](#how-the-application-works)
- [Weather Risk Calculation](#weather-risk-calculation)
- [Route Ranking](#route-ranking)
- [Weather Forecast and Heatmap](#weather-forecast-and-heatmap)
- [Project Folder Structure](#project-folder-structure)
- [Installation and Setup](#installation-and-setup)
- [Environment Variables](#environment-variables)
- [Deployment (Render & Vercel)](#deployment-render--vercel)
- [API Documentation](#api-documentation)
- [Testing and Verification](#testing-and-verification)
- [Screenshots / Demo](#screenshots--demo)
- [Limitations](#limitations)
- [Future Enhancements](#future-enhancements)
- [Author and Project Information](#author-and-project-information)

---

## Problem Statement

Conventional navigation and logistics planners optimize primarily for shortest distance or fastest travel time. For commercial freight trucks, however, weather conditions directly impact vehicle stability, braking distance, and road passability:

- **High crosswinds** increase rollover risk, particularly for heavier or high-profile loads.
- **Heavy rainfall** reduces tire traction, impairs visibility, and creates hydroplaning hazards.
- **Accumulating snowfall** degrades traction and can make mountain passes or corridors impassable.

A route that looks fastest on a dry-road map may pass through severe wind gusts or heavy precipitation, whereas a slightly longer alternative may avoid the hazard altogether. Weather-aware route selection integrates live forecast data at arrival checkpoints with truck-specific load rules before a driver departs.

---

## Project Objectives

- Recommend the **safest suitable truck route** rather than defaulting blindly to the fastest route.
- Perform **checkpoint-level weather risk analysis** along each candidate corridor using wind, rain, snow, and truck load weight.
- Compare **up to three HGV route alternatives** returned by a truck-routing provider.
- Surface **checkpoint weather metrics** (wind speed, rainfall rate, snowfall rate, arrival/forecast time, and risk category) on both an interactive map and dedicated analysis views.
- Support **0–48-hour forecast awareness** so dispatchers can inspect how conditions along a route evolve across departure windows.

---

## Key Features

- **Origin and Destination Search:** Free-text location search backed by the Django geocoding endpoint (`/api/geocode/`).
- **Trip Configuration:** Inputs for departure date and time (`datetime-local`), truck load weight (`lb`), and checkpoint sampling interval (`10`, `25`, or `50` miles).
- **Up to Three Route Alternatives:** Heavy-goods vehicle (`driving-hgv`) routing via OpenRouteService with up to three alternatives (with automatic fallback to a single route on routes exceeding the provider's alternative-route distance limit).
- **Weather-Aware Risk Engine:** Classifies wind, rain, and snow independently, applies truck load escalation rules, and assigns a 1–5 risk score (`LOW`, `MODERATE`, `HIGH`, `SEVERE`, `NO_TRAVEL`).
- **Safety-First Route Ranking & `NO_TRAVEL` Exclusion:** Ranks eligible routes by severe miles, high-risk miles, average risk score, and travel time; routes containing `NO_TRAVEL` segments are never recommended (`recommended: false`, `safety_rank: null`).
- **Interactive Map & Polylines:** Leaflet map displaying route polylines, origin/destination markers, and color-coded checkpoint markers with clickable weather/risk popups.
- **Weather Risk Heatmap:** `leaflet.heat` (`HeatLayer`) overlay rendered from actual checkpoint coordinates, weather measurements, and risk levels, with a toggle control (`Weather layer`).
- **0–48-Hour Forecast Slider:** Interactive slider updating checkpoint weather cards, map marker colors/popups, weather metrics, and heatmap intensities across hourly forecast snapshots.
- **Dedicated Workspace Views:** Three views in the React dashboard — **Route planner**, **Weather intelligence** (averages and risk distribution bars), and **Safety overview** (safe/unsafe route comparison and per-checkpoint hazard breakdown).

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React (`19.3.1`), TypeScript (`~7.0.2`), Vite (`8.4.3`), CSS3 (`App.css`, `index.css`), Lucide React (`1.92.0`) |
| **Backend** | Python (`3.11.9`), Django (`5.2.20`), Django REST Framework (`3.18.3`), `django-cors-headers` (`4.9.0`), `requests` (`2.34.2`), `python-dotenv` (`1.2.4`), SQLite (`db.sqlite3`) |
| **Mapping & Visualization** | Leaflet (`1.9.4`), React-Leaflet (`5.0.0`), `leaflet.heat` (`1.0.1` via named `HeatLayer` import), OpenStreetMap tiles |
| **External APIs** | OpenRouteService (`driving-hgv` directions), HeiGIT Pelias (location geocoding), WeatherAPI (3-day hourly forecast) |
| **Development Tools** | `oxlint` (`1.97.0`), TypeScript compiler (`tsc -b`), Django test runner (`APIClient`, `SimpleTestCase`, `TestCase`) |

---

## System Architecture

```mermaid
flowchart LR
    U[User Input<br/>Origin, Destination, Departure,<br/>Load Weight, Interval] --> G[Django Geocoding API<br/>GET /api/geocode/]
    G --> P[HeiGIT Pelias Geocoder]
    P --> R[Django Route API<br/>POST /api/routes/]
    R --> ORS[OpenRouteService<br/>driving-hgv Routes]
    ORS --> CP[Checkpoint Service<br/>10 / 25 / 50 mi Intervals + ETA]
    CP --> WA[WeatherAPI<br/>ETA + 0–48h Hourly Forecasts]
    WA --> RE[Risk Engine<br/>Wind, Rain, Snow + Load Rules]
    RE --> RK[Route Ranking Service<br/>NO_TRAVEL Exclusion & Sorting]
    RK --> FE[React + TypeScript Frontend<br/>Route Planner, Weather & Safety Views]
    FE --> MAP[Leaflet Map<br/>Polylines, Checkpoint Popups,<br/>WeatherHeatLayer, 0–48h Slider]
```

---

## How the Application Works

1. **Trip Input:** The user enters an origin, destination, departure date/time, load weight in pounds (`lb`), and checkpoint interval (`10`, `25`, or `50` miles) in the **Route planner** form.
2. **Location Geocoding:** The frontend sends parallel `GET /api/geocode/?q=...` requests to Django, which queries HeiGIT Pelias and returns `[longitude, latitude]` coordinates and display names.
3. **Truck Route Generation:** The frontend posts the coordinates, departure time, load weight, and interval to `POST /api/routes/`. Django calls OpenRouteService (`driving-hgv`) requesting up to 3 route alternatives.
4. **Checkpoint Sampling:** `checkpoint_service.py` walks each route's LineString geometry using cumulative haversine distance, placing checkpoints at the requested mile interval and always including the destination, along with each checkpoint's estimated `arrival_time`.
5. **Weather Retrieval:** `weather_service.py` batches all checkpoint requests, deduplicates nearby rounded coordinates (`2` decimal places), caches results in memory for 15 minutes (`900s`, max `512` entries), and fetches 3-day hourly forecasts from WeatherAPI concurrently (`ThreadPoolExecutor`, `max_workers=5`). It extracts:
   - The closest hourly forecast to the checkpoint's ETA (within 1 hour).
   - The `0–48`-hour `hourly_forecasts` array anchored to `departure_time`.
6. **Checkpoint Risk Evaluation:** `risk_engine.py` evaluates wind, rain, snow, and truck-load overrides for both the ETA weather (used for route ranking) and every hour in `hourly_forecasts`.
7. **Route Ranking & Safety Override:** `route_ranking_service.py` aggregates `severe_miles`, `high_miles`, `no_travel_miles`, and `average_risk_score` per route. Routes with `no_travel_miles > 0` are marked `NO_TRAVEL` and excluded from recommendation; remaining routes are ranked to select `recommended_route_id`.
8. **Visualization & Interactive Exploration:** The React app renders route cards, selects the recommended route, draws polylines and checkpoint markers on the Leaflet map, renders the `WeatherHeatLayer`, and allows inspecting forecast changes from `+0` to `+48` hours and switching between routes or views.

---

## Weather Risk Calculation

All threshold rules are implemented in [`backend/routing/services/risk_engine.py`](backend/routing/services/risk_engine.py). Every numeric input (`wind_mph`, `rain_in_per_hour`, `snow_in_per_hour`, `load_weight_lb`) is validated to be a finite, non-negative number (booleans, strings, `None`, negative values, `NaN`, and `±inf` raise `ValueError`).

### Hazard Thresholds

| Hazard | `LOW` (1) | `MODERATE` (2) | `HIGH` (3) | `SEVERE` (4) | `NO_TRAVEL` (5) |
| --- | --- | --- | --- | --- | --- |
| **Wind (mph)** | `< 25` | `25 – 34.99` | `35 – 44.99` | `45 – 54.99` | `>= 55` |
| **Rain (in/hr)** | `< 0.10` | `0.10 – 0.249` | `0.25 – 0.499` | `0.50 – 1.00` | `> 1.00` |
| **Snow (in/hr)** | `< 0.5` | `0.5 – 0.999` | `1.0 – 1.999` | `2.0 – 3.0` | `> 3.0` |

### Combined Hazard and Truck-Load Restrictions

1. The base `overall_risk` is the **highest** individual risk across wind, rain, and snow (`LOW < MODERATE < HIGH < SEVERE < NO_TRAVEL`).
2. Truck-load escalation rules are then applied:
   - **Wind `>= 55 mph`:** Always `NO_TRAVEL`, regardless of truck load weight.
   - **Wind `45 – 54.99 mph` and `load_weight_lb > 30,000`:** Escalated to `NO_TRAVEL` (at `<= 30,000 lb`, stays at least `SEVERE`).
   - **Wind `35 – 44.99 mph` and `load_weight_lb > 40,000`:** Escalated to at least `SEVERE` (if rain or snow already caused `NO_TRAVEL`, `NO_TRAVEL` is preserved).
3. Any route with at least one `NO_TRAVEL` checkpoint is flagged `is_safe_to_travel: false` and cannot be recommended.

---

## Route Ranking

Route summary calculation and ranking are implemented in [`backend/routing/services/route_ranking_service.py`](backend/routing/services/route_ranking_service.py).

1. **Per-Route Summary:** For each checkpoint along a route, segment distance (`distance_from_start_miles - previous_distance`) is accumulated into `no_travel_miles`, `severe_miles`, or `high_miles`, and `average_risk_score` is computed as the mean of checkpoint `risk_score` values (`1–5`).
2. **Safety Exclusion:** Only routes with `no_travel_miles == 0` (`is_safe_to_travel: true`) are eligible for recommendation (`safety_status: "ELIGIBLE"`). Unsafe routes receive `recommended: false`, `safety_rank: null`, `safety_status: "NO_TRAVEL"`, and a `safety_warning`.
3. **Sorting Criteria (in exact priority order):** Eligible routes are sorted ascending by:
   1. `severe_miles`
   2. `high_miles`
   3. `average_risk_score`
   4. `travel_time_hours`
4. **Recommendation:** Eligible routes are assigned `safety_rank` (`1, 2, ...`), the rank `#1` route is marked `recommended: true` (and returned as `recommended_route_id`), and eligible routes are ordered ahead of `NO_TRAVEL` alternatives. If all routes are unsafe, `recommended_route_id` is `null`.

---

## Weather Forecast and Heatmap

- **0–48-Hour Forecast Slider:** When a route is analyzed, each checkpoint carries an `hourly_forecasts` list covering hours `0` through `48` (matching WeatherAPI hourly records within 1 hour of `departure_time + h`). Moving the slider updates `forecastHour` in `App.tsx`, and `visibleCheckpoints` selects the checkpoint forecast matching `Number(forecast.forecast_hour) === forecastHour`. The backend's original ETA `weather` and `risk` fields remain untouched for route ranking.
- **Weather Heatmap (`WeatherHeatLayer`):** Uses `leaflet.heat`'s `HeatLayer` to plot `[latitude, longitude, intensity]` points derived directly from the currently selected forecast hour's checkpoint measurements (`wind_mph`, `rain_in_per_hour`, `snow_in_per_hour`) and calculated risk tier (`LOW` green, `MODERATE` yellow, `HIGH` orange, `SEVERE` red, `NO_TRAVEL` dark red). The heatmap does **not** predict weather independently — it visualizes the backend's WeatherAPI-sourced checkpoint data and recalculates intensities whenever the selected route, forecast hour, zoom level, or toggle state changes.

---

## Project Folder Structure

```text
spotter-weather-routing/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example
│   ├── manage.py
│   ├── requirements.txt
│   ├── config/
│   │   ├── __init__.py
│   │   ├── asgi.py
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── wsgi.py
│   └── routing/
│       ├── __init__.py
│       ├── admin.py
│       ├── apps.py
│       ├── models.py
│       ├── serializers.py
│       ├── urls.py
│       ├── views.py
│       ├── migrations/
│       │   └── __init__.py
│       ├── services/
│       │   ├── __init__.py
│       │   ├── checkpoint_service.py
│       │   ├── geocoding_service.py
│       │   ├── risk_engine.py
│       │   ├── route_analysis_service.py
│       │   ├── route_ranking_service.py
│       │   ├── routing_service.py
│       │   └── weather_service.py
│       ├── tests.py
│       ├── test_analysis.py
│       ├── test_assessment_verification.py
│       └── test_routing.py
└── frontend/
    ├── .env.example
    ├── .gitignore
    ├── .oxlintrc.json
    ├── README.md
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── tsconfig.json
    ├── tsconfig.app.json
    ├── tsconfig.node.json
    ├── vite.config.ts
    ├── public/
    │   ├── favicon.svg
    │   └── icons.svg
    └── src/
        ├── App.css
        ├── App.tsx
        ├── index.css
        ├── leaflet-heat.d.ts
        ├── main.tsx
        └── assets/
            ├── hero.png
            ├── react.svg
            └── vite.svg
```

*(Excluded from Git tracking: `.env`, `venv/`, `.venv/`, `node_modules/`, `__pycache__/`, `dist/`, and local `db.sqlite3`.)*

---

## Installation and Setup

### Prerequisites

- Python `3.11+`
- Node.js `20+` and `npm`
- API keys for [OpenRouteService](https://openrouteservice.org/) (directions + HeiGIT Pelias geocoding) and [WeatherAPI](https://www.weatherapi.com/)

### 1. Clone the Repository

```powershell
git clone https://github.com/Pooja-Sri01/spotter-weather-routing.git
cd spotter-weather-routing
```

### 2. Backend Setup (Django)

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `backend/.env` from `backend/.env.example`:

```powershell
Copy-Item .env.example .env
```

Edit `backend/.env` and provide your actual `ORS_API_KEY` and `WEATHERAPI_KEY` (and keep `DJANGO_DEBUG=True` for local development). Then run migrations and start the Django server:

```powershell
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

### 3. Frontend Setup (React + Vite)

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173/` in your browser.

> **API Base URL Note:** [`frontend/src/App.tsx`](frontend/src/App.tsx) reads `import.meta.env.VITE_API_BASE_URL` and falls back to `http://127.0.0.1:8000` for local development. Use [`frontend/.env.example`](frontend/.env.example) if you need to override the local backend URL.

---

## Environment Variables

### Backend (`backend/.env` or Render Environment)

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `ORS_API_KEY` | Yes | `""` | API key for OpenRouteService HGV routing and HeiGIT Pelias geocoding |
| `WEATHERAPI_KEY` | Yes | `None` | API key for WeatherAPI 3-day hourly forecast retrieval |
| `DJANGO_SECRET_KEY` | Yes (prod) / No (dev) | Local fallback (disabled on Render) | Django cryptographic signing secret key |
| `DJANGO_DEBUG` | No | `"False"` | Enables/disables Django debug mode (`"True"` for local dev, `"False"` in production) |
| `DJANGO_ALLOWED_HOSTS` | No (auto on Render) | `localhost,127.0.0.1` + `RENDER_EXTERNAL_HOSTNAME` | Comma-separated allowed hostnames |
| `CORS_ALLOWED_ORIGINS` | Yes (prod) | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated frontend origins allowed to call Django |
| `CSRF_TRUSTED_ORIGINS` | No (auto-includes CORS & Render) | Localhost + `CORS_ALLOWED_ORIGINS` + Render URL | Comma-separated trusted origins for CSRF |

### Frontend (`frontend/.env.local` or Vercel Environment)

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | Yes (prod) / No (dev) | `http://127.0.0.1:8000` | Base URL of the Django backend API (e.g., `https://your-service.onrender.com`) |

Use [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example) as reference templates; never commit real `.env` files.

---

## Deployment (Render & Vercel)

### 1. Deploy Backend on Render (Web Service)

- **Root Directory:** `backend`
- **Build Command:**
  ```bash
  pip install -r requirements.txt && python manage.py migrate
  ```
- **Start Command:**
  ```bash
  gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
  ```
- **Database Note:** SQLite is sufficient because `routing/models.py` defines no persistent application models and all route/weather queries are computed statelessly per request.
- **Render Environment Variables:**
  - `ORS_API_KEY` = your OpenRouteService API key
  - `WEATHERAPI_KEY` = your WeatherAPI key
  - `DJANGO_SECRET_KEY` = a strong random production secret key
  - `DJANGO_DEBUG` = `False`
  - `CORS_ALLOWED_ORIGINS` = `https://<your-vercel-domain>.vercel.app` (updated after Vercel deployment)

*(Render automatically sets `RENDER` and `RENDER_EXTERNAL_HOSTNAME`, which `settings.py` adds to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.)*

### 2. Deploy Frontend on Vercel

- **Root Directory:** `frontend`
- **Framework Preset:** `Vite`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **Vercel Environment Variables:**
  - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com` (no trailing slash needed)

### 3. Connect & Test the Deployed Application

1. Deploy the Django backend on Render first and copy its public `https://<your-render-service>.onrender.com` URL.
2. Set `VITE_API_BASE_URL` in Vercel to that Render URL and deploy the frontend.
3. Copy your Vercel URL (`https://<your-vercel-domain>.vercel.app`), set `CORS_ALLOWED_ORIGINS` (and optionally `CSRF_TRUSTED_ORIGINS`) on Render to that exact origin (no wildcard `*`), and redeploy Render if needed.
4. Open the Vercel site, enter an origin and destination (e.g., `Coimbatore, Tamil Nadu` to `Pollachi, Tamil Nadu`), submit the form, and confirm in browser DevTools Network tab that `/api/geocode/` and `/api/routes/` return HTTP `200` from Render and the map, heatmap, and forecast slider update normally.

---

## API Documentation

Base URL: `http://127.0.0.1:8000/api/`

### 1. Geocode Location

- **Endpoint:** `GET /api/geocode/?q=<query>`
- **Query Parameter:** `q` (required, non-empty location string)
- **Success Response (`200 OK`):**

```json
{
  "success": true,
  "place": {
    "name": "Coimbatore, TN, India",
    "coordinates": [76.9558, 11.0168]
  }
}
```

### 2. Generate and Analyze Truck Routes

- **Endpoint:** `POST /api/routes/` (`GenerateRoutesView` + `RouteRequestSerializer`)
- **Request Body (`application/json`):**

| Field | Type | Validation | Description |
| --- | --- | --- | --- |
| `origin` | `[number, number]` | `[longitude, latitude]`, `lon ∈ [-180, 180]`, `lat ∈ [-90, 90]` | Starting coordinates |
| `destination` | `[number, number]` | `[longitude, latitude]`, `lon ∈ [-180, 180]`, `lat ∈ [-90, 90]` | Destination coordinates |
| `departure_time` | `string` (ISO 8601) | Valid timezone-aware datetime | Planned departure timestamp |
| `load_weight_lb` | `number` | `>= 0` | Truck cargo weight in pounds |
| `checkpoint_interval_miles` | `number` | `10`, `25`, or `50` (default `25`) | Distance interval between checkpoints |

- **Example Request:**

```json
{
  "origin": [76.9558, 11.0168],
  "destination": [77.0082, 10.6618],
  "departure_time": "2026-12-18T10:00:00Z",
  "load_weight_lb": 30000,
  "checkpoint_interval_miles": 25
}
```

- **Success Response (`200 OK`, truncated structure):**

```json
{
  "success": true,
  "message": "Routes analyzed successfully.",
  "data": {
    "route_count": 3,
    "requested_route_count": 3,
    "has_three_routes": true,
    "provider": "OpenRouteService",
    "profile": "driving-hgv",
    "departure_time": "2026-12-18T10:00:00+00:00",
    "load_weight_lb": 30000.0,
    "checkpoint_interval_miles": 25,
    "recommended_route_id": "route_1",
    "routes": [
      {
        "route_id": "route_1",
        "route_name": "Route 1",
        "distance_miles": 30.49,
        "duration_hours": 0.84,
        "checkpoint_count": 2,
        "recommended": true,
        "safety_rank": 1,
        "safety_status": "ELIGIBLE",
        "safety_warning": null,
        "summary": {
          "severe_miles": 0.0,
          "high_miles": 0.0,
          "no_travel_miles": 0.0,
          "average_risk_score": 1.0,
          "travel_time_hours": 0.84,
          "is_safe_to_travel": true
        },
        "geometry": {
          "type": "LineString",
          "coordinates": [[76.9558, 11.0168], [77.0082, 10.6618]]
        },
        "checkpoints": [
          {
            "checkpoint_number": 1,
            "distance_from_start_miles": 25.0,
            "coordinates": [77.019714, 10.697183],
            "arrival_time": "2026-12-18T10:41:20+00:00",
            "estimated_travel_minutes": 41.33,
            "weather": {
              "wind_mph": 7.8,
              "rain_in_per_hour": 0.0,
              "snow_in_per_hour": 0.0,
              "forecast_time": "2026-12-18T10:30:00+00:00",
              "weather_provider": "WeatherAPI"
            },
            "risk": {
              "overall_risk": "LOW",
              "risk_score": 1,
              "is_no_travel": false,
              "wind_risk": "LOW",
              "rain_risk": "LOW",
              "snow_risk": "LOW"
            },
            "hourly_forecasts": [
              {
                "forecast_hour": 0,
                "forecast_time": "2026-12-18T10:30:00+00:00",
                "wind_mph": 7.8,
                "rain_in_per_hour": 0.0,
                "snow_in_per_hour": 0.0,
                "risk": { "overall_risk": "LOW", "risk_score": 1, "is_no_travel": false }
              }
            ]
          }
        ]
      }
    ]
  }
}
```

---

## Testing and Verification

### Backend Checks and Test Suite

```powershell
cd backend
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py test -v 2
```

- **Verified:** `manage.py check` reported `0` issues, and `manage.py test -v 2` passed **32/32 tests** across `routing.tests` (weather thresholds, load rules), `routing.test_analysis` (checkpoint generation, route ranking, `NO_TRAVEL` exclusion), `routing.test_routing` (OpenRouteService routing tests), and `routing.test_assessment_verification` (full boundary matrix, invalid/non-finite inputs, tie-breakers, and end-to-end `/api/routes/` ranking).

### Frontend Lint and Production Build

```powershell
cd frontend
npm run lint
npm run build
```

- **Verified:** `oxlint` passed with `0` warnings and `0` errors; `tsc -b && vite build` produced a clean production bundle.
- **Live End-to-End Smoke Verification:** Verified in headless Chrome against the running Django backend and Vite frontend across trip submission, up to 3 route alternatives, polylines, checkpoint popups, `Weather layer` toggle, `0–48h` forecast slider, route switching, `Weather intelligence` and `Safety overview` tabs, and desktop/mobile responsive layouts with zero console or page errors.

---

## Screenshots / Demo

Capture and attach the following screens when preparing an assessment demo or portfolio showcase:

1. **Route Planner & Trip Configuration** — Origin, destination, departure date/time, truck load weight, checkpoint interval selector, and ranked route cards (`BEST MATCH`).
2. **Interactive Route Map & Weather Heatmap** — Route polylines, origin/destination/checkpoint markers, active `WeatherHeatLayer` overlay, `WEATHER RISK` legend, and an open checkpoint weather popup.
3. **0–48-Hour Forecast Slider Comparison** — Two side-by-side views (e.g., `+0h` vs `+36h`/`+48h`) showing updated checkpoint wind/rain metrics and heatmap intensity.
4. **Weather Intelligence Dashboard** — Average wind, rain, snow metrics, risk distribution bars, and checkpoint forecast cards.
5. **Safety Overview** — Safe vs. unsafe route counts, severe/high/no-travel mile totals, and safety rank comparison (including a `NO_TRAVEL` warning state under extreme weather or heavy-load wind).

---

## Limitations

- **External API & Network Dependency:** Geocoding (HeiGIT Pelias), routing (OpenRouteService), and hourly forecasts (WeatherAPI) require active internet connectivity, valid API keys, and staying within provider rate limits.
- **Alternative-Route Distance Cap:** OpenRouteService restricts `alternative_routes` on journeys exceeding 100 km (returning error code `2004`); `routing_service.py` gracefully falls back to a single route in those cases.
- **Forecast Horizon:** WeatherAPI free/standard 3-day forecasts cover roughly 48–72 hours; departures scheduled beyond available forecast coverage omit unavailable hours or raise a forecast coverage error for ETA timestamps more than 1 hour outside available records.
- **In-Memory Weather Cache:** Weather responses are cached in a process-local dictionary (`WEATHER_CACHE`, 15-minute TTL, max `512` entries) rather than a persistent or distributed cache.
- **No Traffic or Elevation Modeling:** Route duration and risk rely on OpenRouteService HGV baseline durations and WeatherAPI surface forecasts without live traffic congestion or road-grade data.

---

## Future Enhancements

- Real-time traffic congestion and incident-aware ETA recalculation.
- Extended-range weather forecast providers and severe weather alert overlays (e.g., NWS/radar polygons).
- Configurable vehicle and cargo profiles (axle height, hazmat classes, trailer type).
- Historical weather-risk analytics across recurring freight corridors.
- Persistent trip history, saved routes, and user authentication backed by PostgreSQL.

---

## Author and Project Information

- **Project:** SPOTTER – Weather-Aware Truck Routing
- **Repository:** [github.com/Pooja-Sri01/spotter-weather-routing](https://github.com/Pooja-Sri01/spotter-weather-routing)
- **Author:** Pooja Sri
- **LinkedIn / Portfolio:** https://www.linkedin.com/in/pooja-sri-s-31b252328/
