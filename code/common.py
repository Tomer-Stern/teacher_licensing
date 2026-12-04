"""Small I/O helpers shared by the build and analysis scripts."""
import io
import zipfile

import numpy as np
import pandas as pd

from config import ANALYSIS, INTERMEDIATE, IPEDS_FILES, RAW_IPEDS

TEXT_COLS = {"instnm", "city", "stabbr", "addr", "zip", "chfnm", "chftitle", "webaddr"}


def read_ipeds(component: str, year: int, usecols=None) -> pd.DataFrame:
    """Read one IPEDS survey CSV straight from its NCES zip.

    Column names are lower-cased. `usecols` (lower-case) is optional; requested
    columns absent from that year's file are created as missing.
    """
    stem, member = IPEDS_FILES[component][year]
    with zipfile.ZipFile(RAW_IPEDS / f"{stem}_Data_Stata.zip") as zf:
        raw = zf.read(member)
    df = pd.read_csv(io.BytesIO(raw), encoding="latin-1", low_memory=False)
    df.columns = df.columns.str.lower().str.strip()
    if usecols is not None:
        for c in usecols:
            if c not in df.columns:
                df[c] = np.nan
        df = df[list(usecols)].copy()
    # Blank/whitespace cells in numeric fields -> missing (as Stata's import does).
    for c in df.columns:
        if c not in TEXT_COLS and df[c].dtype == object:
            df[c] = pd.to_numeric(df[c].astype(str).str.strip(), errors="coerce")
    df["year"] = year
    return df


def save(df: pd.DataFrame, name: str, where=INTERMEDIATE) -> None:
    df.to_parquet(where / f"{name}.parquet", index=False)


def load(name: str, where=INTERMEDIATE) -> pd.DataFrame:
    return pd.read_parquet(where / f"{name}.parquet")


def load_analysis(name: str) -> pd.DataFrame:
    return load(name, where=ANALYSIS)


def save_analysis(df: pd.DataFrame, name: str) -> None:
    save(df, name, where=ANALYSIS)


def in_ranges(x: pd.Series, ranges) -> pd.Series:
    """Boolean mask: integer series falls in any closed [lo, hi] range."""
    mask = pd.Series(False, index=x.index)
    for lo, hi in ranges:
        mask |= x.between(lo, hi)
    return mask
