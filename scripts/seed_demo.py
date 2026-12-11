"""Load the sample patients (web/demo-data.json) into the local patient history.

The same five patients and six consultations the live preview shows, with
their transcripts, treatments and printable acts, so the Mac app can be tried
before the first real consultation. Run once:

    python scripts/seed_demo.py            # refuses if patients already exist
    python scripts/seed_demo.py --force    # add them anyway

Documents are rendered from the stored records with the app's own templates.
Delete data/ to start clean again.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import store  # noqa: E402
from src.acts import ACT_BY_KEY  # noqa: E402
from src.consult import rerender  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="add the samples even if patients exist")
    args = ap.parse_args()

    if store.list_patients() and not args.force:
        print("Există deja pacienți în istoric. Folosiți --force pentru a adăuga totuși pacienții de probă.")
        return 1

    data = json.loads((ROOT / "web" / "demo-data.json").read_text(encoding="utf-8"))

    profile = store.get_profile()
    if not profile.get("nume_medic"):
        store.save_profile({**data["profile"], **{k: v for k, v in profile.items() if v}})

    ids = {}
    for p in data["patients"]:
        found = store.find_patient(p)
        ids[p["id"]] = found["id"] if found else store.create_patient(p)["id"]

    today = datetime.now().astimezone()
    for c in sorted(data["consultations"], key=lambda c: (-c["days_ago"], c["time"])):
        h, m = map(int, c["time"].split(":"))
        when = (today - timedelta(days=c["days_ago"])).replace(hour=h, minute=m, second=0, microsecond=0)
        meta = store.new_consultation(ids[c["patient_id"]], source="text")
        cid = meta["id"]
        d = store.consult_dir(cid)
        (d / "transcript.txt").write_text(c["transcript"], encoding="utf-8")
        (d / "record.json").write_text(json.dumps(c["record"], ensure_ascii=False, indent=2), encoding="utf-8")
        (d / "docs").mkdir(exist_ok=True)
        documents = [{"key": k, "label": ACT_BY_KEY[k]["label"], "hint": ACT_BY_KEY[k]["hint"]} for k in c["documents"]]
        store.set_status(cid, "gata", created_at=when.isoformat(timespec="seconds"), duration_s=c["duration_s"],
                         summary=c["summary"], documents=documents, demo=True)
        rerender(cid)
        store.attach_consultation(ids[c["patient_id"]], cid)
        print(f"  {when:%d.%m %H:%M}  {c['record']['pacient'].get('nume', '')} {c['record']['pacient'].get('prenume', '')}: "
              f"{', '.join(x['label'] for x in documents)}")

    # Most recently seen first in the list, as after real consultations.
    for pid in set(ids.values()):
        patient = store.get_patient(pid)
        last = store.get_meta(patient["consultations"][0]) if patient.get("consultations") else None
        if last:
            patient["updated_at"] = last["created_at"]
            store._write(store._patient_path(pid), patient)

    print(f"Gata: {len(ids)} pacienți de probă în {store.ROOT}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
