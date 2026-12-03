"""Compare complete results for a ten-question development run, without API calls."""
import argparse
import csv
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from time import monotonic

from dev_data import DEV_IDS, RAW
from sqlite_tool import connect


def execute(path, sql):
    with closing(connect(path)) as db:
        deadline = monotonic() + 30
        db.set_progress_handler(lambda: monotonic() >= deadline, 1000)
        cursor = db.execute(sql)
        return len(cursor.description), cursor.fetchall()


def rounded_rows(rows):
    return Counter(tuple(round(value, 9) if isinstance(value, float) else value for value in row)
                   for row in rows)


def score(folder):
    references = {}
    for line in (RAW / "mini_dev_sqlite.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["question_id"] in DEV_IDS:
            references[row["question_id"]] = row
    records = []
    for qid in DEV_IDS:
        ref = references[qid]
        trace = json.loads((folder / f"{qid}.json").read_text(encoding="utf-8"))
        if trace["mode"] != "live" or trace["question"]["question_id"] != qid or trace["question"]["db_id"] != ref["db_id"]:
            raise ValueError(f"Unexpected trace for question {qid}")
        path = RAW / (ref["db_id"] + ".sqlite")
        width, gold = execute(path, ref["SQL"])
        branches = trace["strategies"]
        for name in ("direct", "self_review", "feedback_review"):
            branch = branches[name]
            calls = [trace["calls"][key] for key in branch["call_ids"]]
            seconds = sum(call["seconds"] for call in calls) + branch.get("result", {}).get("seconds", 0)
            if name == "feedback_review":
                seconds += branches["direct"].get("result", {}).get("seconds", 0)
            usage = [call.get("usage") or {} for call in calls]
            tokens = sum(u["total_tokens"] for u in usage) if all("total_tokens" in u for u in usage) else None
            record = dict(question_id=qid, strategy=name, match=False, match_rounded_9dp=False, reference_rows=len(gold),
                          prediction_rows=None, tokens=tokens, seconds=round(seconds, 4),
                          status=branch.get("status", "ok"))
            if "sql" in branch:
                try:
                    cols, predicted = execute(path, branch["sql"])
                    record["prediction_rows"] = len(predicted)
                    record["match"] = cols == width and Counter(predicted) == Counter(gold)
                    record["match_rounded_9dp"] = cols == width and rounded_rows(predicted) == rounded_rows(gold)
                except sqlite3.Error as exc:
                    record["status"] = str(exc)
            records.append(record)
    with (folder / "comparison.csv").open("w", newline="", encoding="utf-8-sig") as output:
        writer = csv.DictWriter(output, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    score(parser.parse_args().run_directory)
