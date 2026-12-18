import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle, ArrowUpRight, Clock3, Cloud,
  CloudRain, Compass, Crosshair, Gauge, MapPin, Navigation,
  RefreshCw, Search, ShieldCheck, Truck, Wind, Zap
} from 'lucide-react'
import {
  CircleMarker, MapContainer, Polyline, Popup, TileLayer, useMap
} from 'react-leaflet'
import L from 'leaflet'
import { HeatLayer } from 'leaflet.heat'
import 'leaflet/dist/leaflet.css'
import './App.css'

type Weather = {
  wind_mph: number
  rain_in_per_hour: number
  snow_in_per_hour: number
  forecast_time: string
  weather_provider?: string
}

type Risk = {
  overall_risk: string
  risk_score: number
  is_no_travel: boolean
  wind_risk: string
  rain_risk: string
  snow_risk: string
}

type HourlyForecast = Weather & {
  forecast_hour: number
  risk: Risk
}

type Checkpoint = {
  checkpoint_number: number
  distance_from_start_miles: number
  coordinates: [number, number]
  arrival_time: string
  estimated_travel_minutes: number
  weather: Weather
  risk: Risk
  hourly_forecasts?: HourlyForecast[]
}

type Route = {
  route_id: string
  route_name: string
  distance_miles: number
  duration_hours: number
  geometry?: { coordinates: [number, number][] }
  checkpoints: Checkpoint[]
  checkpoint_count: number
  summary: {
    severe_miles: number
    high_miles: number
    no_travel_miles: number
    average_risk_score: number
    travel_time_hours: number
    is_safe_to_travel: boolean
  }
  recommended: boolean
  safety_rank: number | null
  safety_status: string
  safety_warning: string | null
}

type ApiResponse = {
  success: boolean
  message?: string
  error?: string
  errors?: Record<string, string[]>
  data: {
    route_count: number
    requested_route_count: number
    has_three_routes: boolean
    recommended_route_id: string | null
    departure_time: string
    routes: Route[]
  }
}

type Place = {
  name: string
  coordinates: [number, number]
}

type Page = 'planner' | 'weather' | 'safety'

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL?.trim() || 'http://127.0.0.1:8000'
).replace(/\/+$/, '')

const API_URL = `${API_BASE_URL}/api/routes/`
const GEOCODE_URL = `${API_BASE_URL}/api/geocode/`

const routeColors = ['#61d6bd', '#8b9cf7', '#f3b66d']

function formatDuration(hours: number) {
  const total = Math.round(hours * 60)
  return `${Math.floor(total / 60)}h ${total % 60}m`
}

function riskClass(risk: string) {
  return risk.toLowerCase().replace('_', '-')
}

function getHighestRisk(checkpoints: Checkpoint[]) {
  const levels = ['NO_TRAVEL', 'SEVERE', 'HIGH', 'MODERATE', 'LOW']

  return levels.find(level =>
    checkpoints.some(cp => cp.risk.overall_risk === level)
  ) ?? 'UNKNOWN'
}

function MapBounds({
  routes,
  origin,
  destination
}: {
  routes: Route[]
  origin: Place | null
  destination: Place | null
}) {
  const map = useMap()

  useEffect(() => {
    const points: [number, number][] = []

    routes.forEach(route => {
      route.geometry?.coordinates.forEach(([lon, lat]) => {
        if (Number.isFinite(lon) && Number.isFinite(lat)) {
          points.push([lat, lon])
        }
      })
    })

    if (origin) {
      points.push([
        origin.coordinates[1],
        origin.coordinates[0]
      ])
    }

    if (destination) {
      points.push([
        destination.coordinates[1],
        destination.coordinates[0]
      ])
    }

    if (points.length) {
      map.fitBounds(
        L.latLngBounds(points),
        { padding: [35, 35], maxZoom: 12 }
      )
    }
  }, [map, routes, origin, destination])

  return null
}


/* WEATHER HEATMAP */

function WeatherHeatLayer({
  checkpoints,
  enabled,
  forecastHour
}: {
  checkpoints: Checkpoint[]
  enabled: boolean
  forecastHour: number
}) {
  type HeatPoint = [number, number, number]
  type HeatLayerInstance = L.Layer & {
    setLatLngs: (latlngs: HeatPoint[]) => HeatLayerInstance
    setOptions: (options: Record<string, unknown>) => HeatLayerInstance
  }

  const map = useMap()
  const heatLayerRef = useRef<HeatLayerInstance | null>(null)
  const [zoom, setZoom] = useState(() => map.getZoom())

  useEffect(() => {
    const handleZoomEnd = () => {
      setZoom(map.getZoom())
    }

    map.on('zoomend', handleZoomEnd)
    return () => {
      map.off('zoomend', handleZoomEnd)
    }
  }, [map])

  useEffect(() => {
    return () => {
      if (heatLayerRef.current) {
        if (map.hasLayer(heatLayerRef.current)) {
          map.removeLayer(heatLayerRef.current)
        }
        heatLayerRef.current = null
      }
    }
  }, [map])

  useEffect(() => {
    const removeHeatLayer = () => {
      if (heatLayerRef.current) {
        if (map.hasLayer(heatLayerRef.current)) {
          map.removeLayer(heatLayerRef.current)
        }
        heatLayerRef.current = null
      }
    }

    if (!enabled || checkpoints.length === 0) {
      removeHeatLayer()
      return
    }

    const HEAT_RADIUS = 44
    const HEAT_BLUR = 24

    const riskRanges: Record<string, [number, number]> = {
      LOW: [0.38, 0.62],
      MODERATE: [0.68, 0.77],
      HIGH: [0.80, 0.87],
      SEVERE: [0.89, 0.94],
      NO_TRAVEL: [0.96, 1.0]
    }

    const tierBounds: Record<
      string,
      { wind: [number, number]; rain: [number, number]; snow: [number, number] }
    > = {
      LOW: { wind: [0, 25], rain: [0, 0.1], snow: [0, 0.5] },
      MODERATE: { wind: [25, 35], rain: [0.1, 0.25], snow: [0.5, 1.0] },
      HIGH: { wind: [35, 45], rain: [0.25, 0.5], snow: [1.0, 2.0] },
      SEVERE: { wind: [45, 55], rain: [0.5, 1.0], snow: [2.0, 3.0] },
      NO_TRAVEL: { wind: [55, 75], rain: [1.0, 2.0], snow: [3.0, 5.0] }
    }

    const scoreToRisk: Record<number, string> = {
      1: 'LOW',
      2: 'MODERATE',
      3: 'HIGH',
      4: 'SEVERE',
      5: 'NO_TRAVEL'
    }

    const clamp01 = (value: number) => Math.min(Math.max(value, 0), 1)

    const normalizeInBounds = (value: number, [min, max]: [number, number]) =>
      max <= min ? 0 : clamp01((value - min) / (max - min))

    const calculateIntensity = (cp: Checkpoint): number => {
      const wind = Math.max(
        0,
        Number.isFinite(cp.weather?.wind_mph) ? cp.weather.wind_mph : 0
      )
      const rain = Math.max(
        0,
        Number.isFinite(cp.weather?.rain_in_per_hour)
          ? cp.weather.rain_in_per_hour
          : 0
      )
      const snow = Math.max(
        0,
        Number.isFinite(cp.weather?.snow_in_per_hour)
          ? cp.weather.snow_in_per_hour
          : 0
      )

      const resolvedRisk = cp.risk?.is_no_travel
        ? 'NO_TRAVEL'
        : cp.risk?.overall_risk ||
          scoreToRisk[Math.round(cp.risk?.risk_score ?? 1)] ||
          'LOW'

      const bounds = tierBounds[resolvedRisk] ?? tierBounds.LOW
      const tierWind = normalizeInBounds(wind, bounds.wind)
      const tierRain = normalizeInBounds(rain, bounds.rain)
      const tierSnow = normalizeInBounds(snow, bounds.snow)
      const tierMax = Math.max(tierWind, tierRain, tierSnow)
      const tierOthers = (tierWind + tierRain + tierSnow - tierMax) / 2
      const combinedTier = clamp01(tierMax + tierOthers * 0.25 * (1 - tierMax))
      const weatherSeverity = clamp01(Math.pow(combinedTier, 0.65))

      const [minIntensity, maxIntensity] =
        riskRanges[resolvedRisk] ?? riskRanges.LOW

      return Number(
        (minIntensity + (maxIntensity - minIntensity) * weatherSeverity).toFixed(3)
      )
    }

    const validCheckpoints = checkpoints.filter(
      cp =>
        Array.isArray(cp.coordinates) &&
        cp.coordinates.length >= 2 &&
        Number.isFinite(cp.coordinates[0]) &&
        Number.isFinite(cp.coordinates[1]) &&
        cp.coordinates[0] >= -180 &&
        cp.coordinates[0] <= 180 &&
        cp.coordinates[1] >= -90 &&
        cp.coordinates[1] <= 90
    )

    if (validCheckpoints.length === 0) {
      removeHeatLayer()
      return
    }

    const cellSize = (HEAT_RADIUS + HEAT_BLUR) / 2
    const pixelOrigin = map.getPixelOrigin()
    const offsetX = pixelOrigin.x % cellSize
    const offsetY = pixelOrigin.y % cellSize
    const scale = map.getZoomScale(zoom, 0)

    const cellMap = new Map<
      string,
      { x: number; y: number; lat: number; lon: number; intensity: number }
    >()

    for (const cp of validCheckpoints) {
      const [longitude, latitude] = cp.coordinates
      const intensity = calculateIntensity(cp)

      console.info(
        `[WeatherHeatLayer] +${forecastHour}h CP${cp.checkpoint_number} (${cp.weather?.forecast_time}) wind=${cp.weather?.wind_mph} rain=${cp.weather?.rain_in_per_hour} snow=${cp.weather?.snow_in_per_hour} risk=${cp.risk?.overall_risk} intensity=${intensity}`
      )

      const p0 = map.project([latitude, longitude], 0)
      const px = p0.x * scale - pixelOrigin.x
      const py = p0.y * scale - pixelOrigin.y
      const cellX = Math.floor((px + offsetX) / cellSize)
      const cellY = Math.floor((py + offsetY) / cellSize)
      const key = `${cellX}:${cellY}`
      const existing = cellMap.get(key)

      if (!existing || intensity > existing.intensity) {
        cellMap.set(key, {
          x: px,
          y: py,
          lat: latitude,
          lon: longitude,
          intensity
        })
      }
    }

    const cellNodes = Array.from(cellMap.values())
    const coreThreshold = HEAT_RADIUS * 0.85
    const reachRadius = HEAT_RADIUS + HEAT_BLUR

    // Compensate for SimpleHeat's alpha stacking across adjacent cells so full-sized
    // circles remain visible without falsely pushing LOW into MODERATE/YELLOW.
    const points: HeatPoint[] = cellNodes.map((node, index) => {
      let overlapWeight = 0
      for (let j = 0; j < cellNodes.length; j++) {
        if (j === index) continue
        const dist = Math.hypot(node.x - cellNodes[j].x, node.y - cellNodes[j].y)
        const intensityRatio = Math.min(
          1,
          cellNodes[j].intensity / Math.max(node.intensity, 0.01)
        )
        if (dist <= coreThreshold) {
          overlapWeight += intensityRatio
        } else if (dist < reachRadius) {
          overlapWeight +=
            0.5 *
            ((reachRadius - dist) / (reachRadius - coreThreshold)) *
            intensityRatio
        }
      }

      const effectiveOverlap = 1 + overlapWeight
      const adjustedIntensity =
        effectiveOverlap > 1
          ? Number(
              (1 - Math.pow(1 - node.intensity, 1 / effectiveOverlap)).toFixed(3)
            )
          : node.intensity

      return [node.lat, node.lon, adjustedIntensity]
    })

    if (heatLayerRef.current) {
      heatLayerRef.current.setOptions({
        radius: HEAT_RADIUS,
        blur: HEAT_BLUR
      })
      heatLayerRef.current.setLatLngs(points)
      if (!map.hasLayer(heatLayerRef.current)) {
        heatLayerRef.current.addTo(map)
      }
    } else {
      const heatLayer = new HeatLayer(points, {
        radius: HEAT_RADIUS,
        blur: HEAT_BLUR,
        minOpacity: 0.20,
        maxZoom: 0,
        max: 1,
        gradient: {
          0.20: '#34d399',
          0.38: '#4ade80',
          0.47: '#10b981',
          0.55: '#059669',
          0.62: '#065f46',
          0.68: '#fde047',
          0.73: '#eab308',
          0.77: '#ca8a04',
          0.80: '#fb923c',
          0.84: '#f97316',
          0.87: '#ea580c',
          0.89: '#ef4444',
          0.94: '#dc2626',
          0.96: '#991b1b',
          1.0: '#6b0f1a'
        }
      }) as HeatLayerInstance

      heatLayer.addTo(map)
      heatLayerRef.current = heatLayer
    }
  }, [map, checkpoints, enabled, forecastHour, zoom])

  return null
}


function App() {
  const [activePage, setActivePage] = useState<Page>('planner')

  const [originText, setOriginText] = useState('Coimbatore, Tamil Nadu')
  const [destinationText, setDestinationText] = useState('Pollachi, Tamil Nadu')

  const [departure, setDeparture] = useState(() => {
    const date = new Date(Date.now() + 15 * 60000)

    return new Date(
      date.getTime() - date.getTimezoneOffset() * 60000
    ).toISOString().slice(0, 16)
  })

  const [loadWeight, setLoadWeight] = useState('25000')
  const [interval, setInterval] = useState('25')

  const [result, setResult] = useState<ApiResponse | null>(null)
  const [selectedRouteId, setSelectedRouteId] = useState('')

  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [forecastHour, setForecastHour] = useState(48)
  const [showHeat, setShowHeat] = useState(true)

  const routes = result?.data?.routes ?? []

  const selectedRoute =
    routes.find(route => route.route_id === selectedRouteId) ?? routes[0]

  // Select the actual hourly forecast for every checkpoint.
  // The original ETA weather is not modified.

  const visibleCheckpoints = useMemo(() => {
    if (!selectedRoute) return []

    return selectedRoute.checkpoints.flatMap(checkpoint => {
      const selectedForecast = checkpoint.hourly_forecasts?.find(
        forecast => Number(forecast.forecast_hour) === forecastHour
      )

      if (!selectedForecast) {
        return []
      }

      return [{
        ...checkpoint,
        weather: selectedForecast,
        risk: selectedForecast.risk
      }]
    })
  }, [selectedRoute, forecastHour])

  // Weather dashboard metrics use the selected forecast hour.
  const allCheckpoints = visibleCheckpoints

  const unavailableForecastCount = selectedRoute
    ? selectedRoute.checkpoints.length - visibleCheckpoints.length
    : 0

  const selectedForecastTime = visibleCheckpoints[0]?.weather.forecast_time

  const averageWind = allCheckpoints.length
    ? allCheckpoints.reduce(
        (sum, cp) => sum + cp.weather.wind_mph,
        0
      ) / allCheckpoints.length
    : null

  const averageRain = allCheckpoints.length
    ? allCheckpoints.reduce(
        (sum, cp) => sum + cp.weather.rain_in_per_hour,
        0
      ) / allCheckpoints.length
    : null

  const averageSnow = allCheckpoints.length
    ? allCheckpoints.reduce(
        (sum, cp) => sum + cp.weather.snow_in_per_hour,
        0
      ) / allCheckpoints.length
    : null

  const totalDistance = selectedRoute?.distance_miles ?? 0

  const riskCounts = useMemo(() => {
    const counts: Record<string, number> = {
      LOW: 0,
      MODERATE: 0,
      HIGH: 0,
      SEVERE: 0,
      NO_TRAVEL: 0
    }

    allCheckpoints.forEach(cp => {
      const risk = cp.risk.overall_risk

      if (risk in counts) {
        counts[risk] += 1
      }
    })

    return counts
  }, [allCheckpoints])

  const safeRouteCount = routes.filter(
    route => route.summary.is_safe_to_travel
  ).length

  const unsafeRouteCount = routes.length - safeRouteCount

  // Geocode through the Django backend instead of calling Photon directly.
  async function geocode(query: string): Promise<Place> {
    const trimmedQuery = query.trim()

    if (!trimmedQuery) {
      throw new Error('Please enter a location.')
    }

    let response: Response

    try {
      response = await fetch(
        `${GEOCODE_URL}?q=${encodeURIComponent(trimmedQuery)}`
      )
    } catch {
      throw new Error(
        'Cannot connect to the backend location service. Please check that Django is running.'
      )
    }

    let payload

    try {
      payload = await response.json()
    } catch {
      throw new Error(
        'The backend returned an invalid location response.'
      )
    }

    if (!response.ok || !payload.success || !payload.place) {
      throw new Error(
        payload.error || `Could not find "${trimmedQuery}".`
      )
    }

    return payload.place as Place
  }

  async function generateRoutes(
    event: React.FormEvent<HTMLFormElement>
  ) {
    event.preventDefault()

    setLoading(true)
    setError('')
    setResult(null)
    setSelectedRouteId('')

    try {
      const [start, end] = await Promise.all([
        geocode(originText),
        geocode(destinationText)
      ])

      setOrigin(start)
      setDestination(end)

      const response = await fetch(API_URL, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          origin: start.coordinates,
          destination: end.coordinates,
          departure_time: new Date(departure).toISOString(),
          load_weight_lb: Number(loadWeight),
          checkpoint_interval_miles: Number(interval)
        })
      })

      const payload = await response.json()

      if (!response.ok || !payload.success) {
        const detail =
          payload.error ??
          payload.message ??
          Object.values(payload.errors ?? {}).flat().join(' ')

        throw new Error(
          detail || 'Unable to generate routes.'
        )
      }

      setResult(payload)

      setSelectedRouteId(
        payload.data.recommended_route_id ??
        payload.data.routes[0]?.route_id ??
        ''
      )

      setForecastHour(48)
      setActivePage('planner')
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Something went wrong.'
      )
    } finally {
      setLoading(false)
    }
  }

  function openPlanner() {
    setActivePage('planner')
  }

  const pageTitle = activePage === 'planner'
    ? 'Route planner'
    : activePage === 'weather'
      ? 'Weather intelligence'
      : 'Safety overview'

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Navigation size={20} />
          </div>
          <div>
            <strong>SPOTTER</strong>
            <span>ROUTE INTELLIGENCE</span>
          </div>
        </div>

        <div className="sidebar-label">WORKSPACE</div>

        <button
          type="button"
          className={`nav-item ${activePage === 'planner' ? 'active' : ''}`}
          onClick={() => setActivePage('planner')}
        >
          <Compass size={17} />
          Route planner
          {activePage === 'planner' && <span className="nav-dot" />}
        </button>

        <button
          type="button"
          className={`nav-item ${activePage === 'weather' ? 'active' : ''}`}
          onClick={() => setActivePage('weather')}
        >
          <Cloud size={17} />
          Weather intelligence
          {activePage === 'weather' && <span className="nav-dot" />}
        </button>

        <button
          type="button"
          className={`nav-item ${activePage === 'safety' ? 'active' : ''}`}
          onClick={() => setActivePage('safety')}
        >
          <ShieldCheck size={17} />
          Safety overview
          {activePage === 'safety' && <span className="nav-dot" />}
        </button>

        <div className="sidebar-bottom">
          <div className="status-card">
            <span className="status-light" />
            <div>
              <strong>Systems operational</strong>
              <small>Routing services connected</small>
            </div>
          </div>

          <div className="sidebar-foot">
            SPOTTER ROUTING PLATFORM <span>v1.0.0</span>
          </div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span> <strong>{pageTitle}</strong>
          </div>

          <div className="topbar-right">
            <span className="live-dot" />
            LIVE WEATHER DATA
            <div className="avatar">SP</div>
          </div>
        </header>

        <div className="page-content">

          {/* ROUTE PLANNER */}
          {activePage === 'planner' && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">
                    <span /> WEATHER-AWARE LOGISTICS
                  </div>

                  <h1>
                    Plan smarter.<br />
                    <em>Drive safer.</em>
                  </h1>

                  <p>
                    Compare truck routes with live weather intelligence
                    and risk-aware recommendations.
                  </p>
                </div>

                <div className="heading-art">
                  <div className="art-ring ring-one" />
                  <div className="art-ring ring-two" />
                  <Truck size={53} strokeWidth={1.15} />
                </div>
              </section>

              <section className="planner-card">
                <div className="section-top">
                  <div>
                    <span className="section-index">01</span>
                    <div>
                      <h2>Trip configuration</h2>
                      <p>
                        Enter your journey details to analyze route conditions.
                      </p>
                    </div>
                  </div>

                  <span className="provider-tag">
                    <span /> OPENROUTESERVICE
                  </span>
                </div>

                <form onSubmit={generateRoutes}>
                  <div className="location-fields">
                    <label className="field">
                      <span>ORIGIN</span>

                      <div className="input-wrap">
                        <MapPin size={17} />

                        <input
                          value={originText}
                          onChange={e => setOriginText(e.target.value)}
                          required
                          placeholder="Enter starting location"
                        />
                      </div>
                    </label>

                    <div className="swap-icon">
                      <ArrowUpRight size={17} />
                    </div>

                    <label className="field">
                      <span>DESTINATION</span>

                      <div className="input-wrap">
                        <Navigation size={17} />

                        <input
                          value={destinationText}
                          onChange={e => setDestinationText(e.target.value)}
                          required
                          placeholder="Enter destination"
                        />
                      </div>
                    </label>
                  </div>

                  <div className="trip-options">
                    <label className="field">
                      <span>DEPARTURE DATE & TIME</span>

                      <div className="input-wrap">
                        <Clock3 size={17} />

                        <input
                          type="datetime-local"
                          value={departure}
                          onChange={e => setDeparture(e.target.value)}
                          required
                        />
                      </div>
                    </label>

                    <label className="field">
                      <span>LOAD WEIGHT (LB)</span>

                      <div className="input-wrap">
                        <Truck size={17} />

                        <input
                          type="number"
                          min="0"
                          step="1"
                          value={loadWeight}
                          onChange={e => setLoadWeight(e.target.value)}
                          required
                        />
                      </div>
                    </label>

                    <label className="field">
                      <span>WEATHER CHECKPOINTS</span>

                      <div className="input-wrap">
                        <Crosshair size={17} />

                        <select
                          value={interval}
                          onChange={e => setInterval(e.target.value)}
                        >
                          <option value="10">Every 10 miles</option>
                          <option value="25">Every 25 miles</option>
                          <option value="50">Every 50 miles</option>
                        </select>
                      </div>
                    </label>
                  </div>

                  <div className="form-footer">
                    <span>
                      <ShieldCheck size={15} />
                      Safety rules applied automatically
                    </span>

                    <button
                      className="primary-button"
                      type="submit"
                      disabled={loading}
                    >
                      {loading
                        ? (
                          <>
                            <RefreshCw className="spin" size={16} />
                            Analyzing routes...
                          </>
                        )
                        : (
                          <>
                            <Search size={16} />
                            Generate route options
                            <ArrowUpRight size={16} />
                          </>
                        )}
                    </button>
                  </div>

                  {error && (
                    <div className="error-message">
                      <AlertTriangle size={17} />
                      {error}
                    </div>
                  )}
                </form>
              </section>

              {result && (
                <>
                  <section className="results-heading">
                    <div>
                      <div className="eyebrow">
                        <span /> ANALYSIS COMPLETE
                      </div>

                      <h2>Your route options</h2>

                      <p>
                        {origin?.name}
                        {' '}
                        <ArrowUpRight size={13} />
                        {' '}
                        {destination?.name}
                      </p>
                    </div>

                    <div className="result-count">
                      <strong>{result.data.route_count}</strong>
                      <span>ROUTES FOUND</span>
                    </div>
                  </section>

                  {!result.data.recommended_route_id && (
                    <div className="warning-banner">
                      <AlertTriangle size={19} />

                      <div>
                        <strong>
                          No route is safe to recommend.
                        </strong>

                        <span>
                          Review the route warnings before planning this journey.
                        </span>
                      </div>
                    </div>
                  )}

                  <div className="route-grid">
                    {routes.map((route, index) => (
                      <button
                        key={route.route_id}
                        className={`route-card ${selectedRoute?.route_id === route.route_id ? 'selected' : ''} ${route.recommended ? 'recommended' : ''}`}
                        onClick={() => setSelectedRouteId(route.route_id)}
                      >
                        <div className="route-card-top">
                          <span
                            className="route-number"
                            style={{
                              color: routeColors[index % 3]
                            }}
                          >
                            0{index + 1}
                          </span>

                          {route.recommended
                            ? (
                              <span className="recommended-tag">
                                <Zap size={12} /> BEST MATCH
                              </span>
                            )
                            : (
                              <span className={`risk-pill ${riskClass(route.safety_status)}`}>
                                {route.safety_status.replace('_', ' ')}
                              </span>
                            )}
                        </div>

                        <h3>{route.route_name}</h3>

                        <div className="route-stats">
                          <div>
                            <strong>{route.distance_miles.toFixed(1)}</strong>
                            <small>MILES</small>
                          </div>

                          <div>
                            <strong>{formatDuration(route.duration_hours)}</strong>
                            <small>DRIVE TIME</small>
                          </div>

                          <div>
                            <strong>{route.checkpoint_count}</strong>
                            <small>CHECKPOINTS</small>
                          </div>
                        </div>

                        <div className="route-card-bottom">
                          <span className={`risk-pill ${riskClass(getHighestRisk(route.checkpoints))}`}>
                            {getHighestRisk(route.checkpoints)} RISK
                          </span>

                          <span className="view-route">
                            View route <ArrowUpRight size={14} />
                          </span>
                        </div>

                        {route.safety_warning && (
                          <p className="route-warning">
                            {route.safety_warning}
                          </p>
                        )}
                      </button>
                    ))}
                  </div>

                  <section className="map-section">
                    <div className="map-heading">
                      <div>
                        <span className="section-index">02</span>

                        <div>
                          <h2>Route intelligence map</h2>
                          <p>
                            Road geometry, weather checkpoints and route conditions.
                          </p>
                        </div>
                      </div>

                      <div className="map-actions">
                        <button
                          className={showHeat ? 'toggle active' : 'toggle'}
                          onClick={() => setShowHeat(!showHeat)}
                        >
                          <CloudRain size={14} />
                          Weather layer
                        </button>

                        <span className="map-provider">
                          © OpenStreetMap
                        </span>
                      </div>
                    </div>

                    <div className="map-layout">
                      <div className="map-canvas">
                        <MapContainer
                          center={[10.99, 76.96]}
                          zoom={10}
                          scrollWheelZoom
                          className="leaflet-map"
                        >
                          <TileLayer
                            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                          />

                          {routes.map((route, index) =>
                            route.geometry?.coordinates?.length
                              ? (
                                <Polyline
                                  key={route.route_id}
                                  positions={route.geometry.coordinates.map(
                                    ([lon, lat]) => [lat, lon] as [number, number]
                                  )}
                                  pathOptions={{
                                    color: routeColors[index % 3],
                                    weight:
                                      selectedRoute?.route_id === route.route_id
                                        ? 6
                                        : 3,
                                    opacity:
                                      selectedRoute?.route_id === route.route_id
                                        ? 0.95
                                        : 0.45
                                  }}
                                />
                              )
                              : null
                          )}

                          {origin && (
                            <CircleMarker
                              center={[
                                origin.coordinates[1],
                                origin.coordinates[0]
                              ]}
                              radius={8}
                              pathOptions={{
                                color: '#fff',
                                weight: 3,
                                fillColor: '#61d6bd',
                                fillOpacity: 1
                              }}
                            >
                              <Popup>
                                <strong>Origin</strong>
                                <br />
                                {origin.name}
                              </Popup>
                            </CircleMarker>
                          )}

                          {destination && (
                            <CircleMarker
                              center={[
                                destination.coordinates[1],
                                destination.coordinates[0]
                              ]}
                              radius={8}
                              pathOptions={{
                                color: '#fff',
                                weight: 3,
                                fillColor: '#f3b66d',
                                fillOpacity: 1
                              }}
                            >
                              <Popup>
                                <strong>Destination</strong>
                                <br />
                                {destination.name}
                              </Popup>
                            </CircleMarker>
                          )}

                          <WeatherHeatLayer
                            checkpoints={visibleCheckpoints}
                            enabled={showHeat}
                            forecastHour={forecastHour}
                          />

                          {visibleCheckpoints.map(cp => (
                            <CircleMarker
                              key={cp.checkpoint_number}
                              center={[
                                cp.coordinates[1],
                                cp.coordinates[0]
                              ]}
                              radius={6}
                              pathOptions={{
                                color: '#f8fafc',
                                weight: 2,
                                fillColor:
                                  cp.risk.overall_risk === 'LOW'
                                    ? '#61d6bd'
                                    : cp.risk.overall_risk === 'MODERATE'
                                      ? '#e8c46a'
                                      : cp.risk.overall_risk === 'HIGH'
                                        ? '#f39b52'
                                        : cp.risk.overall_risk === 'NO_TRAVEL'
                                          ? '#a71919'
                                          : '#ed806e',
                                fillOpacity: 1
                              }}
                            >
                              <Popup>
                                <strong>
                                  Checkpoint {cp.checkpoint_number}
                                </strong>

                                <br />
                                {cp.distance_from_start_miles} miles

                                <br />
                                Forecast: +{forecastHour} hours

                                <br />
                                Wind: {cp.weather.wind_mph} mph

                                <br />
                                Rain: {cp.weather.rain_in_per_hour} in/hr

                                <br />
                                Snow: {cp.weather.snow_in_per_hour} in/hr

                                <br />
                                Risk: {cp.risk.overall_risk}
                              </Popup>
                            </CircleMarker>
                          ))}

                          <MapBounds
                            routes={routes}
                            origin={origin}
                            destination={destination}
                          />
                        </MapContainer>

                        <div className="map-legend">
                          <span>
                            <i className="legend-origin" /> Start
                          </span>

                          <span>
                            <i className="legend-destination" /> Destination
                          </span>

                          <span>
                            <i className="legend-checkpoint" /> Checkpoint
                          </span>
                        </div>

                        <div className="weather-risk-legend">
                          <div className="weather-legend-title">
                            WEATHER RISK
                          </div>

                          <div className="weather-legend-items">
                            <span>
                              <i className="risk-low" /> LOW
                            </span>

                            <span>
                              <i className="risk-moderate" /> MODERATE
                            </span>

                            <span>
                              <i className="risk-high" /> HIGH
                            </span>

                            <span>
                              <i className="risk-severe" /> SEVERE
                            </span>

                            <span className="no-travel-legend">
                              <i className="risk-no-travel" /> NO TRAVEL
                            </span>
                          </div>
                        </div>
                      </div>

                      <aside className="map-side-panel">
                        <div className="selected-route-label">
                          SELECTED ROUTE
                        </div>

                        <h3>{selectedRoute?.route_name}</h3>

                        <div className="map-metric">
                          <span>Distance</span>
                          <strong>{totalDistance.toFixed(1)} mi</strong>
                        </div>

                        <div className="map-metric">
                          <span>Estimated travel</span>

                          <strong>
                            {selectedRoute
                              ? formatDuration(selectedRoute.duration_hours)
                              : '—'}
                          </strong>
                        </div>

                        <div className="map-metric">
                          <span>Average wind</span>
                          <strong>{averageWind?.toFixed(1) ?? '—'} mph</strong>
                        </div>

                        <div className="side-divider" />

                        <div className="selected-route-label">
                          CHECKPOINTS
                          <span>{visibleCheckpoints.length}</span>
                        </div>

                        <div className="checkpoint-list">
                          {visibleCheckpoints.map(cp => (
                            <div
                              className="checkpoint-row"
                              key={cp.checkpoint_number}
                            >
                              <div className="checkpoint-icon">
                                <Crosshair size={15} />
                              </div>

                              <div className="checkpoint-info">
                                <strong>
                                  Checkpoint {cp.checkpoint_number}
                                </strong>

                                <small>
                                  {cp.distance_from_start_miles} miles ·
                                  {' '}
                                  {new Date(
                                    cp.weather.forecast_time
                                  ).toLocaleTimeString([], {
                                    hour: '2-digit',
                                    minute: '2-digit'
                                  })}
                                </small>
                              </div>

                              <span
                                className={`risk-dot ${riskClass(cp.risk.overall_risk)}`}
                              />
                            </div>
                          ))}
                        </div>

                        {selectedRoute?.safety_warning && (
                          <div className="side-warning">
                            <AlertTriangle size={15} />
                            {selectedRoute.safety_warning}
                          </div>
                        )}
                      </aside>
                    </div>

                    <div className="forecast-control">
                      <div className="forecast-title">
                        <div>
                          <Clock3 size={16} />
                          <strong>Forecast window</strong>
                        </div>

                        <span>0–48 HOURS</span>
                      </div>

                      <input
                        type="range"
                        min="0"
                        max="48"
                        step="1"
                        value={forecastHour}
                        onChange={e => setForecastHour(Number(e.target.value))}
                      />

                      <div className="range-labels">
                        <span>Departure</span>

                        <strong>
                          {forecastHour === 0
                            ? 'Departure'
                            : `+${forecastHour} hours`}
                        </strong>

                        <span>48 hours</span>
                      </div>

                      <div className="forecast-status">
                        <span>
                          {visibleCheckpoints.length} / {selectedRoute?.checkpoints.length ?? 0}
                          {' '}checkpoints with forecast data
                        </span>

                        {selectedForecastTime && (
                          <span>
                            Forecast time:{' '}
                            {new Date(selectedForecastTime).toLocaleString()}
                          </span>
                        )}

                        {unavailableForecastCount > 0 && (
                          <span>
                            {unavailableForecastCount} checkpoints unavailable
                            for this hour
                          </span>
                        )}
                      </div>
                    </div>
                  </section>

                  <section className="weather-section">
                    <div className="map-heading">
                      <div>
                        <span className="section-index">03</span>

                        <div>
                          <h2>Weather checkpoint analysis</h2>
                          <p>
                            Forecast conditions along the selected route.
                          </p>
                        </div>
                      </div>

                      <span className="provider-tag">
                        <span /> WEATHERAPI
                      </span>
                    </div>

                    <div className="weather-grid">
                      {visibleCheckpoints.map(cp => (
                        <article
                          className="weather-card"
                          key={cp.checkpoint_number}
                        >
                          <div className="weather-card-head">
                            <span>
                              CHECKPOINT {String(cp.checkpoint_number).padStart(2, '0')}
                            </span>

                            <span className={`risk-pill ${riskClass(cp.risk.overall_risk)}`}>
                              {cp.risk.overall_risk}
                            </span>
                          </div>

                          <strong className="weather-distance">
                            {cp.distance_from_start_miles}
                            <small> MI</small>
                          </strong>

                          <div className="weather-time">
                            {new Date(cp.weather.forecast_time).toLocaleString()}
                          </div>

                          <div className="weather-values">
                            <div>
                              <Wind size={17} />
                              <strong>{cp.weather.wind_mph}</strong>
                              <small>MPH</small>
                            </div>

                            <div>
                              <CloudRain size={17} />
                              <strong>{cp.weather.rain_in_per_hour}</strong>
                              <small>IN/HR</small>
                            </div>

                            <div>
                              <Cloud size={17} />
                              <strong>{cp.weather.snow_in_per_hour}</strong>
                              <small>IN/HR</small>
                            </div>
                          </div>

                          <div className="weather-card-foot">
                            <span>Risk score</span>
                            <strong>{cp.risk.risk_score} / 5</strong>
                          </div>
                        </article>
                      ))}
                    </div>

                    {visibleCheckpoints.length === 0 && (
                      <p className="empty-state">
                        No hourly forecast data is available for hour {forecastHour}.
                        Try another forecast hour.
                      </p>
                    )}
                  </section>
                </>
              )}

              {!result && !loading && (
                <section className="empty-dashboard">
                  <div className="empty-icon">
                    <Gauge size={25} />
                  </div>

                  <h2>Your journey starts here</h2>

                  <p>
                    Enter your trip details above to compare up to three truck
                    routes, evaluate weather risks, and find the safest
                    available option.
                  </p>

                  <div className="empty-features">
                    <span>
                      <ShieldCheck size={15} /> Risk-aware ranking
                    </span>

                    <span>
                      <Cloud size={15} /> Weather checkpoints
                    </span>

                    <span>
                      <Navigation size={15} /> Route alternatives
                    </span>
                  </div>
                </section>
              )}
            </>
          )}

          {/* WEATHER INTELLIGENCE */}
          {activePage === 'weather' && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">
                    <span /> LIVE CONDITIONS
                  </div>

                  <h1>
                    Weather<br />
                    <em>intelligence.</em>
                  </h1>

                  <p>
                    Monitor wind, rainfall, snowfall and weather risk along
                    your selected truck route.
                  </p>
                </div>

                <div className="heading-art">
                  <div className="art-ring ring-one" />
                  <div className="art-ring ring-two" />
                  <CloudRain size={53} strokeWidth={1.15} />
                </div>
              </section>

              {!result || !selectedRoute ? (
                <section className="empty-dashboard">
                  <div className="empty-icon">
                    <Cloud size={25} />
                  </div>

                  <h2>No weather analysis yet</h2>

                  <p>
                    Generate a route first. Weather intelligence will appear
                    here using the route's weather checkpoints.
                  </p>

                  <button
                    className="primary-button"
                    onClick={openPlanner}
                  >
                    <Compass size={16} />
                    Open route planner
                    <ArrowUpRight size={16} />
                  </button>
                </section>
              ) : (
                <>
                  <section className="results-heading">
                    <div>
                      <div className="eyebrow">
                        <span /> WEATHER REPORT
                      </div>

                      <h2>{selectedRoute.route_name}</h2>

                      <p>
                        {visibleCheckpoints.length} forecast checkpoints ·
                        {' '}
                        {selectedRoute.distance_miles.toFixed(1)} miles
                      </p>

                      <p>
                        Selected forecast: {forecastHour} hours after departure
                      </p>
                    </div>

                    <span className={`risk-pill ${riskClass(getHighestRisk(allCheckpoints))}`}>
                      {allCheckpoints.length
                        ? `${getHighestRisk(allCheckpoints)} MAX RISK`
                        : 'NO FORECAST DATA'}
                    </span>
                  </section>

                  <div className="weather-metrics-grid">
                    <article className="weather-metric-card">
                      <div>
                        <Wind size={19} />
                        <span>AVERAGE WIND</span>
                      </div>

                      <strong>
                        {averageWind?.toFixed(1) ?? '—'}
                        <small> mph</small>
                      </strong>

                      <p>Across selected route checkpoints</p>
                    </article>

                    <article className="weather-metric-card">
                      <div>
                        <CloudRain size={19} />
                        <span>AVERAGE RAIN</span>
                      </div>

                      <strong>
                        {averageRain?.toFixed(3) ?? '—'}
                        <small> in/hr</small>
                      </strong>

                      <p>Hourly rainfall rate</p>
                    </article>

                    <article className="weather-metric-card">
                      <div>
                        <Cloud size={19} />
                        <span>AVERAGE SNOW</span>
                      </div>

                      <strong>
                        {averageSnow?.toFixed(3) ?? '—'}
                        <small> in/hr</small>
                      </strong>

                      <p>Hourly snowfall rate</p>
                    </article>

                    <article className="weather-metric-card">
                      <div>
                        <Crosshair size={19} />
                        <span>CHECKPOINTS</span>
                      </div>

                      <strong>{allCheckpoints.length}</strong>

                      <p>Forecast sampling locations</p>
                    </article>
                  </div>

                  <section className="weather-section">
                    <div className="map-heading">
                      <div>
                        <span className="section-index">01</span>

                        <div>
                          <h2>Weather risk distribution</h2>
                          <p>
                            Checkpoint count grouped by calculated overall risk.
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="risk-distribution">
                      {Object.entries(riskCounts).map(([risk, count]) => (
                        <div
                          className="risk-distribution-row"
                          key={risk}
                        >
                          <span className={`risk-pill ${riskClass(risk)}`}>
                            {risk.replace('_', ' ')}
                          </span>

                          <div className="risk-bar-track">
                            <div
                              className={`risk-bar-fill ${riskClass(risk)}`}
                              style={{
                                width: `${
                                  allCheckpoints.length
                                    ? count / allCheckpoints.length * 100
                                    : 0
                                }%`
                              }}
                            />
                          </div>

                          <strong>{count}</strong>
                        </div>
                      ))}
                    </div>
                  </section>

                  <section className="weather-section">
                    <div className="map-heading">
                      <div>
                        <span className="section-index">02</span>

                        <div>
                          <h2>Checkpoint conditions</h2>
                          <p>
                            Detailed forecast values and risk scores at each
                            checkpoint.
                          </p>
                        </div>
                      </div>

                      <button
                        className="toggle active"
                        onClick={() => setActivePage('planner')}
                      >
                        <Compass size={14} />
                        View route map
                      </button>
                    </div>

                    <div className="weather-grid">
                      {allCheckpoints.map(cp => (
                        <article
                          className="weather-card"
                          key={cp.checkpoint_number}
                        >
                          <div className="weather-card-head">
                            <span>
                              CHECKPOINT {String(cp.checkpoint_number).padStart(2, '0')}
                            </span>

                            <span className={`risk-pill ${riskClass(cp.risk.overall_risk)}`}>
                              {cp.risk.overall_risk}
                            </span>
                          </div>

                          <strong className="weather-distance">
                            {cp.distance_from_start_miles}
                            <small> MI</small>
                          </strong>

                          <div className="weather-time">
                            {new Date(cp.weather.forecast_time).toLocaleString()}
                          </div>

                          <div className="weather-values">
                            <div>
                              <Wind size={17} />
                              <strong>{cp.weather.wind_mph}</strong>
                              <small>MPH</small>
                            </div>

                            <div>
                              <CloudRain size={17} />
                              <strong>{cp.weather.rain_in_per_hour}</strong>
                              <small>IN/HR</small>
                            </div>

                            <div>
                              <Cloud size={17} />
                              <strong>{cp.weather.snow_in_per_hour}</strong>
                              <small>IN/HR</small>
                            </div>
                          </div>

                          <div className="weather-card-foot">
                            <span>Risk score</span>
                            <strong>{cp.risk.risk_score} / 5</strong>
                          </div>
                        </article>
                      ))}
                    </div>

                    {allCheckpoints.length === 0 && (
                      <p className="empty-state">
                        No hourly forecast data is available for hour {forecastHour}.
                        Return to the route planner to select another hour.
                      </p>
                    )}
                  </section>
                </>
              )}
            </>
          )}

          {/* SAFETY OVERVIEW */}
          {activePage === 'safety' && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">
                    <span /> SAFETY MONITORING
                  </div>

                  <h1>
                    Safety<br />
                    <em>overview.</em>
                  </h1>

                  <p>
                    Review route safety, weather hazards, risk scores and
                    travel recommendations.
                  </p>
                </div>

                <div className="heading-art">
                  <div className="art-ring ring-one" />
                  <div className="art-ring ring-two" />
                  <ShieldCheck size={53} strokeWidth={1.15} />
                </div>
              </section>

              {!result || !selectedRoute ? (
                <section className="empty-dashboard">
                  <div className="empty-icon">
                    <ShieldCheck size={25} />
                  </div>

                  <h2>No safety analysis yet</h2>

                  <p>
                    Generate route options first. The safety overview will
                    show safe routes, warnings and risk summaries.
                  </p>

                  <button
                    className="primary-button"
                    onClick={openPlanner}
                  >
                    <Compass size={16} />
                    Open route planner
                    <ArrowUpRight size={16} />
                  </button>
                </section>
              ) : (
                <>
                  <section className="results-heading">
                    <div>
                      <div className="eyebrow">
                        <span /> ROUTE SAFETY REPORT
                      </div>

                      <h2>Safety status</h2>

                      <p>
                        Based on {routes.length} generated route options.
                      </p>
                    </div>

                    <span className={`risk-pill ${selectedRoute.summary.is_safe_to_travel ? 'low' : 'no-travel'}`}>
                      {selectedRoute.summary.is_safe_to_travel
                        ? 'SAFE ROUTE'
                        : 'UNSAFE ROUTE'}
                    </span>
                  </section>

                  <div className="safety-metrics-grid">
                    <article className="safety-metric-card">
                      <div>
                        <ShieldCheck size={19} />
                        <span>SAFE ROUTES</span>
                      </div>

                      <strong>{safeRouteCount}</strong>
                      <p>Routes passing safety checks</p>
                    </article>

                    <article className="safety-metric-card">
                      <div>
                        <AlertTriangle size={19} />
                        <span>UNSAFE ROUTES</span>
                      </div>

                      <strong>{unsafeRouteCount}</strong>
                      <p>Routes with safety restrictions</p>
                    </article>

                    <article className="safety-metric-card">
                      <div>
                        <Crosshair size={19} />
                        <span>HIGH RISK MILES</span>
                      </div>

                      <strong>
                        {selectedRoute.summary.high_miles.toFixed(1)}
                      </strong>

                      <p>Selected route high-risk distance</p>
                    </article>

                    <article className="safety-metric-card">
                      <div>
                        <AlertTriangle size={19} />
                        <span>SEVERE RISK MILES</span>
                      </div>

                      <strong>
                        {selectedRoute.summary.severe_miles.toFixed(1)}
                      </strong>

                      <p>Selected route severe-risk distance</p>
                    </article>
                  </div>

                  {!selectedRoute.summary.is_safe_to_travel && (
                    <div className="warning-banner">
                      <AlertTriangle size={19} />

                      <div>
                        <strong>
                          This selected route is not safe to travel.
                        </strong>

                        <span>
                          Do not proceed based on this route. Review the safer
                          alternatives below.
                        </span>
                      </div>
                    </div>
                  )}

                  {selectedRoute.summary.no_travel_miles > 0 && (
                    <div className="warning-banner">
                      <AlertTriangle size={19} />

                      <div>
                        <strong>NO TRAVEL conditions detected.</strong>

                        <span>
                          {selectedRoute.summary.no_travel_miles.toFixed(1)}
                          {' '}miles are classified as no-travel conditions.
                        </span>
                      </div>
                    </div>
                  )}

                  <section className="weather-section">
                    <div className="map-heading">
                      <div>
                        <span className="section-index">01</span>

                        <div>
                          <h2>Route safety comparison</h2>
                          <p>
                            Select a route to inspect its safety information.
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="safety-route-list">
                      {routes.map((route, index) => (
                        <button
                          key={route.route_id}
                          className={`safety-route-row ${selectedRoute.route_id === route.route_id ? 'selected' : ''}`}
                          onClick={() => setSelectedRouteId(route.route_id)}
                        >
                          <span
                            className="route-number"
                            style={{
                              color: routeColors[index % 3]
                            }}
                          >
                            0{index + 1}
                          </span>

                          <div className="safety-route-info">
                            <strong>{route.route_name}</strong>

                            <small>
                              {route.distance_miles.toFixed(1)} miles ·
                              {' '}
                              {formatDuration(route.duration_hours)}
                              {route.safety_rank
                                ? ` · Safety rank #${route.safety_rank}`
                                : ''}
                            </small>
                          </div>

                          <span className={`risk-pill ${route.summary.is_safe_to_travel ? 'low' : 'no-travel'}`}>
                            {route.summary.is_safe_to_travel
                              ? 'SAFE'
                              : 'NO TRAVEL'}
                          </span>

                          {route.recommended && (
                            <span className="recommended-tag">
                              <Zap size={12} /> BEST MATCH
                            </span>
                          )}
                        </button>
                      ))}
                    </div>
                  </section>

                  <section className="weather-section">
                    <div className="map-heading">
                      <div>
                        <span className="section-index">02</span>

                        <div>
                          <h2>Selected route risk details</h2>

                          <p>
                            {selectedRoute.route_name} ·
                            {' '}
                            {selectedRoute.checkpoint_count} checkpoints
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="safety-detail-grid">
                      <div className="safety-detail">
                        <span>AVERAGE RISK SCORE</span>

                        <strong>
                          {selectedRoute.summary.average_risk_score.toFixed(2)}
                        </strong>
                      </div>

                      <div className="safety-detail">
                        <span>TRAVEL TIME</span>

                        <strong>
                          {formatDuration(selectedRoute.summary.travel_time_hours)}
                        </strong>
                      </div>

                      <div className="safety-detail">
                        <span>NO-TRAVEL DISTANCE</span>

                        <strong>
                          {selectedRoute.summary.no_travel_miles.toFixed(1)} mi
                        </strong>
                      </div>
                    </div>

                    {selectedRoute.safety_warning && (
                      <div className="warning-banner">
                        <AlertTriangle size={19} />

                        <div>
                          <strong>Route warning</strong>
                          <span>{selectedRoute.safety_warning}</span>
                        </div>
                      </div>
                    )}

                    <div className="safety-checkpoint-list">
                      {selectedRoute.checkpoints.map(cp => (
                        <div
                          className="safety-checkpoint-row"
                          key={cp.checkpoint_number}
                        >
                          <div>
                            <strong>
                              Checkpoint {cp.checkpoint_number}
                            </strong>

                            <small>
                              {cp.distance_from_start_miles} miles from start
                            </small>
                          </div>

                          <div className="safety-risk-values">
                            <span>Wind {cp.risk.wind_risk}</span>
                            <span>Rain {cp.risk.rain_risk}</span>
                            <span>Snow {cp.risk.snow_risk}</span>
                          </div>

                          <span className={`risk-pill ${riskClass(cp.risk.overall_risk)}`}>
                            {cp.risk.overall_risk.replace('_', ' ')}
                          </span>
                        </div>
                      ))}
                    </div>
                  </section>
                </>
              )}
            </>
          )}

          <footer className="page-footer">
            <span>
              SPOTTER <b>·</b> WEATHER-AWARE ROUTING
            </span>

            <span>
              BUILT FOR SAFER JOURNEYS <ArrowUpRight size={12} />
            </span>
          </footer>
        </div>
      </section>
    </main>
  )
}

export default App
