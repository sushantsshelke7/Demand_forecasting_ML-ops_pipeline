import io
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile

app = FastAPI(title="Demand Forecasting Upload API")

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

REQUIRED_COLUMNS = [
    "Date",
    "Product_ID",
    "Base_Sales",
    "Marketing_Campaign",
    "Marketing_Effect",
    "Seasonal_Trend",
    "Seasonal_Effect",
    "Price",
    "Discount",
    "Competitor_Price",
    "Stock_Availability",
    "Public_Holiday",
    "Demand",
]
NUMERIC_COLUMNS = [
    "Base_Sales",
    "Marketing_Effect",
    "Seasonal_Effect",
    "Price",
    "Discount",
    "Competitor_Price",
    "Stock_Availability",
    "Demand",
]

# The most recently uploaded dataset is kept in memory.
state = {"df": None, "filename": None}


def get_df() -> pd.DataFrame:
    if state["df"] is None:
        raise HTTPException(404, "No data uploaded yet. Use POST /upload first.")
    return state["df"]


def product_summary(df: pd.DataFrame) -> list[dict]:
    grouped = df.groupby("Product_ID").agg(
        rows=("Demand", "size"),
        total_demand=("Demand", "sum"),
        avg_demand=("Demand", "mean"),
        avg_price=("Price", "mean"),
        avg_discount=("Discount", "mean"),
    )
    return grouped.round(2).reset_index().to_dict(orient="records")


@app.get("/")
def health():
    return {"status": "ok", "data_loaded": state["df"] is not None, "file": state["filename"]}


@app.post("/upload")
async def upload_csv(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Please upload a .csv file.")

    content = await file.read()
    if not content:
        raise HTTPException(400, "The file is empty.")

    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        raise HTTPException(400, f"Could not read CSV: {exc}")

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise HTTPException(400, f"Missing required columns: {missing}")

    try:
        df["Date"] = pd.to_datetime(df["Date"])
        for col in NUMERIC_COLUMNS:
            df[col] = pd.to_numeric(df[col])
    except Exception as exc:
        raise HTTPException(400, f"Invalid values in file: {exc}")

    df["Public_Holiday"] = df["Public_Holiday"].astype(str).str.lower().eq("true")
    # Blank Marketing_Campaign means no campaign ran that day.
    df["Marketing_Campaign"] = df["Marketing_Campaign"].fillna("None")

    # Keep a copy of the raw upload on disk.
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_path = UPLOAD_DIR / f"{stamp}_{Path(file.filename).name}"
    saved_path.write_bytes(content)

    state["df"] = df
    state["filename"] = file.filename

    return {
        "message": "Upload successful",
        "filename": file.filename,
        "saved_to": str(saved_path),
        "rows": len(df),
        "date_range": [df["Date"].min().date().isoformat(), df["Date"].max().date().isoformat()],
        "products": sorted(df["Product_ID"].unique().tolist()),
        "summary": product_summary(df),
    }


@app.get("/summary")
def summary():
    return product_summary(get_df())


@app.get("/data")
def data(
    product_id: Optional[str] = None,
    start: Optional[str] = Query(None, description="YYYY-MM-DD"),
    end: Optional[str] = Query(None, description="YYYY-MM-DD"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    df = get_df()
    if product_id:
        df = df[df["Product_ID"] == product_id]
    if start:
        df = df[df["Date"] >= pd.to_datetime(start)]
    if end:
        df = df[df["Date"] <= pd.to_datetime(end)]

    page = df.iloc[offset : offset + limit].copy()
    page["Date"] = page["Date"].dt.strftime("%Y-%m-%d")
    return {"total_matches": len(df), "returned": len(page), "rows": page.to_dict(orient="records")}
