# Demand Forecasting Upload API

FastAPI service that ingests a demand-forecasting CSV and stores it in Azure:

- **Azure Blob Storage** keeps every raw uploaded CSV (container `raw-uploads`).
- **Azure Cosmos DB** keeps one summary document per product (container `gold_demand_summary`, partition key `/product_id`).
- **CSV ingestion** validates the 13 required columns, converts types and computes per-product statistics.

Runs against the local **Azurite** and **Cosmos DB** emulators by default. Point the environment variables at real Azure resources to use those instead.

## Architecture

```
POST /upload -> validate CSV -> raw file -> Blob Storage
                             -> per-product summary -> Cosmos DB
GET /summary, /summary/{id} <- Cosmos DB
GET /files                  <- Blob Storage
GET /data                   <- latest CSV (cached, reloaded from Blob)
```

## Setup

### 1. Start the emulators (Docker Desktop must be running)
```powershell
docker volume create azurite_data
docker volume create cosmos_data

docker run -d --name azurite-blob -p 127.0.0.1:10000:10000 -v azurite_data:/data mcr.microsoft.com/azure-storage/azurite:latest azurite-blob --blobHost 0.0.0.0 --blobPort 10000 --location /data --disableTelemetry

docker run -d --name cosmos-emulator -p 127.0.0.1:8081:8081 -p 127.0.0.1:8080:8080 -p 127.0.0.1:1235:1234 -v cosmos_data:/data mcr.microsoft.com/cosmosdb/linux/azure-cosmos-emulator:vnext-latest --protocol http --data-path /data
```
After a reboot: `docker start azurite-blob cosmos-emulator`. Cosmos can take 10 to 30 seconds to become ready.

### 2. Python environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
If activation is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 3. Configuration (optional)
Defaults target the emulators. To override, copy `.env.example` to `.env` or set environment variables (`AZURE_STORAGE_CONNECTION_STRING`, `BLOB_CONTAINER`, `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE`, `COSMOS_CONTAINER`). The emulator keys are public, well-known dev keys, not secrets.

### 4. Run
```powershell
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/docs.

## Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Checks Blob Storage and Cosmos DB connectivity |
| POST | `/upload` | Upload a CSV: validate, save to Blob, write summaries to Cosmos |
| GET | `/files` | List raw CSVs stored in Blob Storage |
| GET | `/summary` | All per-product summaries (from Cosmos DB) |
| GET | `/summary/{product_id}` | One product summary (from Cosmos DB) |
| GET | `/data` | Rows of the latest upload. Filters: `product_id`, `start`, `end`, `limit`, `offset` |

Error handling: non-CSV, empty, malformed, missing-column or bad-value files return **400** before anything is stored. If Azure is unreachable the API returns **503**.

### Try it
```powershell
curl.exe -X POST -F "file=@sample_data/demand_forecasting_data.csv" http://127.0.0.1:8000/upload
curl.exe http://127.0.0.1:8000/summary
curl.exe http://127.0.0.1:8000/files
curl.exe "http://127.0.0.1:8000/data?product_id=P001&start=2023-01-01&end=2023-01-31&limit=5"
```

## Tests
```powershell
pip install -r requirements-dev.txt
pytest -v
```
The suite covers all endpoints, including invalid uploads, using in-memory fakes for Azure, so it runs without Docker.

## Emulator demo scripts
`azurite_crud.py` and `cosmos_crud.py` show create / read / update / delete against each emulator.

## Project layout
```
app/
  main.py            routes
  config.py          Azure configuration (env vars)
  blob_service.py    Blob Storage integration
  cosmos_service.py  Cosmos DB integration
  ingest.py          CSV validation and summary
tests/test_api.py    endpoint tests
sample_data/         demand_forecasting_data.csv
```
