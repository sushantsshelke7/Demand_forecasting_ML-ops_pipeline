# Pipeline Flowchart

Visual guide to how a CSV travels through the **Bronze, Silver, Gold** pipeline into Azure Blob Storage and Cosmos DB. GitHub renders the diagrams below automatically.

## 1. End-to-end flow

```mermaid
flowchart TD
    USER["User / Swagger UI"]

    subgraph STEP1["Step 1: Ingest  (POST /upload)"]
        UP["FastAPI receives CSV"]
        CHECK{"Valid CSV?<br/>.csv file, not empty,<br/>all 13 columns present"}
        ERR["400 error<br/>nothing is stored"]
        BRONZE[("Blob: bronze<br/>raw CSV, untouched")]
    end

    subgraph STEP2["Step 2 and 3: Process  (POST /process, background job)"]
        JOB["202 Accepted + job_id"]
        READ["Read latest bronze blob"]
        SILVER["SILVER: clean and validate<br/>fix types, fill or drop missing,<br/>range checks, remove duplicates,<br/>add Year, Month, Net_Price"]
        SILVERBLOB[("Blob: silver<br/>cleaned CSV")]
        GOLD["GOLD: aggregate<br/>monthly business summary +<br/>daily ML features with lags"]
        GOLDBLOB[("Blob: gold<br/>summary CSV + ML features CSV")]
    end

    subgraph COSMOS["Azure Cosmos DB  (database day2_lab)"]
        CB[("bronze_demand<br/>optional: include_bronze=true")]
        CS[("silver_demand<br/>cleaned rows")]
        CG[("gold_demand_summary<br/>product x month")]
        CM[("gold_ml_features<br/>product x day")]
    end

    subgraph READBACK["Read back"]
        STATUS["GET /jobs/{job_id}<br/>status, step, silver_report"]
        LIST["GET /blobs<br/>files in each layer"]
        GSUM["GET /gold/summary"]
        GFEAT["GET /gold/features"]
    end

    USER -->|"upload file"| UP
    UP --> CHECK
    CHECK -- "No" --> ERR
    CHECK -- "Yes" --> BRONZE
    BRONZE -->|"returns blob_name"| USER

    USER -->|"start processing"| JOB
    JOB --> READ
    BRONZE --> READ
    READ --> SILVER
    SILVER --> SILVERBLOB
    SILVER --> GOLD
    GOLD --> GOLDBLOB

    READ -. "optional" .-> CB
    SILVER --> CS
    GOLD --> CG
    GOLD --> CM

    USER --> STATUS
    USER --> LIST
    CG --> GSUM
    CM --> GFEAT
    LIST -.-> BRONZE
    LIST -.-> SILVERBLOB
    LIST -.-> GOLDBLOB
```

## 2. What the Silver layer does to each row

```mermaid
flowchart LR
    A["Raw rows"] --> B["Trim column names<br/>keep 13 required columns"]
    B --> C["Standardize text<br/>Product_ID upper case<br/>blank campaign becomes None"]
    C --> D["Convert types<br/>dates and numbers<br/>bad values become NaN"]
    D --> E["Drop rows missing<br/>Date, Product_ID,<br/>Demand or Price"]
    E --> F["Fill the rest<br/>neutral 1.0 effects,<br/>per-product median"]
    F --> G["Range checks<br/>price above 0,<br/>discount 0 to 1,<br/>demand 0 or more"]
    G --> H["Remove duplicates"]
    H --> I["Add Year, Month,<br/>Net_Price"]
    I --> J["Clean Silver data"]
```

## 3. Background job lifecycle

```mermaid
stateDiagram-v2
    [*] --> running: POST /process
    running --> running: step changes
    running --> completed: all loads finished
    running --> failed: any exception
    completed --> [*]
    failed --> [*]
```

Poll `GET /jobs/{job_id}` to see the current step. A completed job returns `silver_report`, `cosmos_loaded` (document counts per container) and `blobs_written`.

## 4. Where each output lives

| Layer | Blob container | Cosmos container | Partition key | Document id |
|---|---|---|---|---|
| Bronze | `bronze` | `bronze_demand` (optional) | `/Product_ID` | `<file>-<row index>` |
| Silver | `silver` | `silver_demand` | `/Product_ID` | hash of the row |
| Gold: summary | `gold` | `gold_demand_summary` | `/Product_ID` | `<Product_ID>_<YYYY-MM>` |
| Gold: ML features | `gold` | `gold_ml_features` | `/Product_ID` | `<Product_ID>_<YYYY-MM-DD>` |
