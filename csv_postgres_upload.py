import re
from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, URL

csv_file = Path(__file__).parent / "data" /"clean" / "listings_clean.csv"

engine =  create_engine(URL.create(
    "postgresql+psycopg2",
    username="postgres", 
    password="odoo", 
    host="localhost", 
    port=5432, 
    database="postgres")
                        )


def clean(name):
    name = re.sub(r"\W+","_", str(name).strip().lower()).strip("_")
    return f"c_{name}" if not name or name[0].isdigit() else name

df = pd.read_csv(csv_file)
df.columns = [clean(c) for c in df.columns]
table = clean(csv_file.stem)

# Convert "True"/"False" string columns → proper PostgreSQL BOOLEAN
for col in df.columns:
    uniq = set(df[col].dropna().unique())
    if uniq <= {"True", "False"}:
        df[col] = df[col].map({"True": True, "False": False})

df.to_sql(table, engine,if_exists="fail", index=False,chunksize=5000)
print(f"created {table}: {len(df)} rows, columns: {list(df.columns)}")