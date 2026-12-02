# Demand Forecasting Medallion Pipeline

FastAPI service that ingests a demand-forecasting CSV into **Azure Blob Storage** and loads cleaned and aggregated data into **Azure Cosmos DB**, using the Bronze, Silver, Gold (medallion) pattern.

See [PIPELINE_FLOWCHART.md](PIPELINE_FLOWCHART.md) for the diagrams.

| Layer | Meaning | Stored in |
|---|---|---|
| **Bronze** | Raw CSV exactly as uploaded | Blob `bronze` (and optionally Cosmos `bronze_demand`) |
| **Silver** | Cleaned, validated, de-duplicated rows | Blob `silver`, Cosmos `silver_demand` |
| **Gold** | Monthly business summary and daily ML features | Blob `gold`, Cosmos `gold_demand_summary` and `gold_ml_features` |

Runs against the local **Azurite** and **Cosmos DB** emulators by default. Set the environment variables listed below to use real Azure resources.

## Setup

**1. Start the emulators** (Docker Desktop must be running)
```powershell
docker volume create azurite_data
docker volume create cosmos_data

docker run -d --name azurite-blob -p 127.0.0.1:10000:10000 -v azurite_data:/data mcr.microsoft.com/azure-storage/azurite:latest azurite-blob --blobHost 0.0.0.0 --blobPort 10000 --location /data --disableTelemetry

docker run -d --name cosmos-emulator -p 127.0.0.1:8081:8081 -p 127.0.0.1:8080:8080 -p 127.0.0.1:1235:1234 -v cosmos_data:/data mcr.microsoft.com/cosmosdb/linux/azure-cosmos-emulator:vnext-latest --protocol http --data-path /data
```
After a reboot: `docker start azurite-blob cosmos-emulator`. Cosmos needs 10 to 30 seconds to become ready.

**2. Python environment**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements_pipeline.txt
```

**3. Run the API**
```powershell
uvicorn pipeline_api:app --reload
```
Open http://127.0.0.1:8000/docs

## Usage

1. `POST /upload` with `demand_forecasting_data.csv`. The raw file is saved to Bronze.
2. `POST /process` starts the background job and returns a `job_id`. Add `?include_bronze=true` to also load raw rows into Cosmos (slower).
3. `GET /jobs/{job_id}` until `status` is `completed`. Loading about 35,000 Silver documents into the emulator takes a few minutes.
4. `GET /blobs` to see files in each layer, and `GET /gold/summary` or `GET /gold/features` to read results from Cosmos.

You can also view the data in the Cosmos Data Explorer at http://localhost:1235.

## Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/` | Health check |
| POST | `/upload` | Validate and save the raw CSV to Bronze |
| POST | `/process` | Start Silver, Gold and Cosmos load as a background job (202) |
| GET | `/jobs/{job_id}` | Job status, current step, data-quality report |
| GET | `/blobs` | List files in the bronze, silver and gold containers |
| GET | `/gold/summary` | Monthly summary from Cosmos (`product_id`, `limit` filters) |
| GET | `/gold/features` | ML feature table from Cosmos (`product_id`, `limit` filters) |

Non-CSV, empty, or missing-column uploads return **400**. An unreachable blob store returns **503**. Pipeline failures are reported in the job status (`failed` plus `error`).

## Configuration

All optional; defaults target the emulators (their keys are the public, documented dev keys, not secrets).

`AZURE_STORAGE_CONNECTION_STRING`, `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE`, `COSMOS_CONTAINER` (gold summary), `COSMOS_ML_CONTAINER`, `COSMOS_BRONZE_CONTAINER`, `COSMOS_SILVER_CONTAINER`.

## Notes

- Job status is kept in memory, so it resets when the server restarts. Blob and Cosmos data persist in the Docker volumes.
- Writes use upserts, so re-processing the same file does not create duplicates.
