"""R&D data for the innovation signal (SEC XBRL calendar-year frames from data.sec.gov).

  .venv/bin/python insider_founder/rnd.py fetch     download R&D expense and revenue frames, CY2021..last year
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sec_form4 as F  # noqa: E402  (shares the SEC User-Agent and rate limit)

OUT = HERE / "data" / "rnd_frames.pkl"
TAGS = ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
        "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]


def fetch(first=2021, last=None):
    last = last or pd.Timestamp.today().year - 1
    rows = []
    for tag in TAGS:
        for y in range(first, last + 1):
            body = F.get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/CY{y}.json")
            if not body:
                continue
            js = json.loads(body)
            rows += [{"tag": tag, "year": y, "cik": int(x["cik"]), "start": x.get("start"), "end": x["end"], "val": float(x["val"])}
                     for x in js["data"]]
    df = pd.DataFrame(rows)
    df.to_pickle(OUT)
    print(f"{len(df)} facts; by tag: {df.groupby('tag').size().to_dict()}")
    return df


if __name__ == "__main__":
    {"fetch": fetch}[sys.argv[1]]()
