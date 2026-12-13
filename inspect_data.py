import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "dataset"

print("\n========== REQUEST CSV ==========")
request_file = DATA / "marketing_requests.csv"

with request_file.open(encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    print("COLUMNS:", reader.fieldnames)
    for i, row in enumerate(reader):
        print(f"REQUEST {i+1}:", row)
        if i == 2:
            break

print("\n========== OUTPUT TEMPLATE ==========")
with (DATA / "output.csv").open(encoding="utf-8-sig") as f:
    print(f.read())

print("\n========== SQLITE SCHEMAS ==========")
for db_path in sorted(DATA.glob("*.sqlite")):
    print(f"\nDATABASE: {db_path.name}")
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)

    tables = con.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' ORDER BY name
    """).fetchall()

    for (table,) in tables:
        print(f"\nTABLE: {table}")
        columns = con.execute(
            f'PRAGMA table_info("{table}")'
        ).fetchall()

        print("COLUMNS:", [
            {"name": c[1], "type": c[2]} for c in columns
        ])

        count = con.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]
        print("ROW COUNT:", count)

        sample = con.execute(
            f'SELECT * FROM "{table}" LIMIT 2'
        ).fetchall()
        print("SAMPLE ROWS:", sample)

    con.close()

print("\n========== CAMPAIGN BRIEFS ==========")
brief_dir = DATA / "campaign_briefs"
for p in list(brief_dir.rglob("*"))[:30]:
    if p.is_file():
        print(p.relative_to(ROOT), p.stat().st_size, "bytes")

print("\n========== MEDIA ==========")
media_dir = DATA / "media"
for p in list(media_dir.rglob("*"))[:30]:
    if p.is_file():
        print(p.relative_to(ROOT), p.stat().st_size, "bytes")

print("\nINSPECTION COMPLETE")
