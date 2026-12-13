import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "dataset"
OUT = ROOT / "case_diagnostics.txt"

def connect(name):
    return sqlite3.connect(
        f"file:{DATA / name}?mode=ro", uri=True
    )

def show(title, rows):
    print(f"\n--- {title} ---")
    for row in rows:
        print(row)
    if not rows:
        print("(no records)")

with OUT.open("w", encoding="utf-8") as output:
    import sys
    old_stdout = sys.stdout
    sys.stdout = output

    with (DATA / "marketing_requests.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        requests = list(csv.DictReader(f))

    for request in requests:
        case_id = request["case_id"]
        campaign_id = request["campaign_id"]
        as_of = request["as_of"]

        print("\n" + "=" * 90)
        print("CASE:", case_id)
        print("REQUEST:", request)

        scopes_db = connect("case_scopes.sqlite")
        scopes = scopes_db.execute(
            "SELECT * FROM case_scopes WHERE case_id=?",
            (case_id,)
        ).fetchall()
        scope_ids = [r[0] for r in scopes]
        show("SCOPES", scopes)
        scopes_db.close()

        ads_db = connect("ads.sqlite")
        ads = ads_db.execute(
            "SELECT * FROM ads WHERE campaign_id=?",
            (campaign_id,)
        ).fetchall()
        ad_ids = [r[0] for r in ads]
        show("CAMPAIGN ADS", ads)
        ads_db.close()

        if not scope_ids or not ad_ids:
            continue

        marks_s = ",".join("?" for _ in scope_ids)
        marks_a = ",".join("?" for _ in ad_ids)

        delivery_db = connect("delivery_report.sqlite")
        deliveries = delivery_db.execute(
            f"""SELECT * FROM delivery_report
                WHERE scope_id IN ({marks_s})
                AND ad_id IN ({marks_a})
                AND delivery_date <= ?
                ORDER BY delivery_date""",
            (*scope_ids, *ad_ids, as_of)
        ).fetchall()
        delivery_ids = [r[0] for r in deliveries]
        show("DELIVERIES AVAILABLE BY AS_OF", deliveries)
        delivery_db.close()

        if not delivery_ids:
            continue

        marks_d = ",".join("?" for _ in delivery_ids)

        for db_name, table, date_column in [
            ("outcome_reports.sqlite", "outcome_reports", "reported_on"),
            ("secondary_reports.sqlite", "secondary_reports", "reported_on"),
        ]:
            db = connect(db_name)
            rows = db.execute(
                f"""SELECT * FROM {table}
                    WHERE delivery_id IN ({marks_d})
                    ORDER BY {date_column}""",
                delivery_ids
            ).fetchall()
            show(f"{table.upper()} (ALL REPORTS; CHECK DATES AGAINST AS_OF)", rows)
            db.close()

        db = connect("ad_limits.sqlite")
        limits = db.execute(
            f"""SELECT * FROM ad_limits
                WHERE scope_id IN ({marks_s})
                AND ad_id IN ({marks_a})
                ORDER BY effective_on""",
            (*scope_ids, *ad_ids)
        ).fetchall()
        show("AD LIMITS", limits)
        db.close()

        db = connect("ab_tests.sqlite")
        tests = db.execute(
            f"""SELECT * FROM ab_tests
                WHERE delivery_id IN ({marks_d})""",
            delivery_ids
        ).fetchall()
        show("A/B TEST RECORDS", tests)
        db.close()

        db = connect("video_segment_metrics.sqlite")
        video = db.execute(
            f"""SELECT * FROM video_segment_metrics
                WHERE delivery_id IN ({marks_d})""",
            delivery_ids
        ).fetchall()
        show("VIDEO SEGMENTS", video)
        db.close()

    print("\n" + "=" * 90)
    print("SAMPLE OUTPUT ROWS")
    with (DATA / "sample_output.csv").open(
        encoding="utf-8-sig"
    ) as f:
        for i, line in enumerate(f):
            print(line.rstrip())
            if i >= 3:
                break

    sys.stdout = old_stdout

print("Created:", OUT)
