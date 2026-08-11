# Taxi Price Prediction (NightFare)

End-to-end taxi fare prediction app: pick Point A and Point B, resolve the driving route, enrich live context with Groq + Serper, then score a trained XGBoost pipeline.

## Features

- **React frontend** (Vite) with a 70/30 map + search layout
- **Autosuggest** for pickup/dropoff (Google Places, after 3+ characters)
- **Route geometry** from Google Directions drawn on a Leaflet map
- **FastAPI backend** for places, routing, and prediction
- **Groq (`openai/gpt-oss-120b`)** uses **Serper** as a `web_search` tool to map weather, traffic, and fare rates into model features
- Trained **sklearn + XGBoost** model shipped under `backend/artifacts/`

## Folder structure (golden path)

```text
.
├── backend/                 # Python API + domain services
│   ├── app/
│   │   ├── main.py          # FastAPI entrypoint
│   │   ├── core/            # config, shared helpers
│   │   └── services/        # Google, Serper, Groq integrations
│   └── artifacts/           # trained model pickles
├── frontend/                # React + Vite client
├── notebooks/               # exploration / training notebooks
├── scripts/                 # train + local run helpers
├── legacy/                  # optional Streamlit UI
├── requirements.txt
├── .env.example
└── README.md
```

## Prerequisites

- Python 3.10+
- Node.js 18+
- Google Cloud APIs enabled for your key:
  - Places API
  - Directions API
- Serper API key
- Groq API key

## Setup

### 1. Environment variables

Copy `.env.example` to `.env` at the **repo root** and fill in:

```env
GOOGLE_MAPS_API_KEY=your_key
SERPER_API_KEY=your_key
GROQ_API_KEY=your_key
```

Do not commit `.env`.

### 2. Python backend

From the repo root:

```bash
pip install -r requirements.txt
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Or on Windows:

```bat
start-api.bat
```

### 3. React frontend

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Or:

```bat
start-frontend.bat
```

Open **http://127.0.0.1:5173**

The Vite dev server proxies `/api/*` to `http://127.0.0.1:8000`.

## API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | Health check |
| GET | `/api/config` | Public Maps key for clients (if needed) |
| GET | `/api/places/autocomplete?q=` | Place suggestions |
| GET | `/api/places/details?place_id=` | Place lat/lng + address |
| POST | `/api/route` | Driving distance / ETA / polyline |
| POST | `/api/predict` | Full fare prediction |

## Model inputs

The model predicts `Trip_Price` from:

- `Trip_Distance_km`, `Trip_Duration_Minutes`
- `Passenger_Count`
- `Time_of_Day`, `Day_of_Week`, `Traffic_Conditions`, `Weather`
- `Base_Fare`, `Per_Km_Rate`, `Per_Minute_Rate`
- Engineered: `Average_Speed_kmh`, `Distance_Band`, `Duration_Band`

Distance/duration come from Google Directions. Categorical fields and fare rates are produced by Groq after Serper web search.

## Retrain the model

From the repo root:

```bash
python scripts/train_model.py
```

This downloads the Kaggle taxi dataset, tunes XGBoost, and overwrites `backend/artifacts/taxi_price_model.pkl`.

## Optional Streamlit UI

```bash
streamlit run legacy/streamlit_app.py
```

## Branches

- `main` — stable
- `dev` — active development

## License

See `LICENSE`.
