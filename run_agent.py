"""Run a shared SQL draft and two independent reviews on BIRD development questions."""
import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dev_data import RAW, ROOT, DEV_IDS, FILES, verify
from model_api import Model, URLS
from sqlite_tool import preview, schema

SYSTEM = "Return one read-only SQLite query. Output only SQL."
REVIEW = "Review the draft for this question. Keep it if correct, or return a corrected query."
SMOKE_SQL = """SELECT s.MailStreet, s.School FROM schools AS s
JOIN satscores AS a ON s.CDSCode = a.cds
WHERE a.AvgScrMath IS NOT NULL
ORDER BY a.AvgScrMath DESC, s.CDSCode LIMIT 1 OFFSET 6"""


def inputs(ids):
    records = {}
    for line in (RAW / "mini_dev_sqlite.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["question_id"] in ids:
            records[row["question_id"]] = {k: row[k] for k in ("question_id", "db_id", "question", "evidence")}
    return [records[i] for i in ids]


def messages(content):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]


def run_question(question, ask):
    path = RAW / (question["db_id"] + ".sqlite")
    prompt = json.dumps({"question": question["question"], "evidence": question["evidence"],
                         "schema": schema(path)}, ensure_ascii=False)
    draft = ask(messages(prompt))
    calls = {"draft": draft}
    strategies = {}
    trace = {"question": question, "calls": calls, "strategies": strategies}
    if "sql" not in draft:
        for name in ("direct", "self_review", "feedback_review"):
            strategies[name] = {"status": "draft_failed", "call_ids": ["draft"]}
        return trace

    initial = preview(path, draft["sql"])
    strategies["direct"] = {"sql": draft["sql"], "result": initial, "call_ids": ["draft"]}
    base = prompt + "\nDraft SQL:\n" + draft["sql"] + "\n" + REVIEW
    feedback = {k: v for k, v in initial.items() if k != "seconds"}
    for name, prompt_text in (("self_review", base), ("feedback_review", base + "\nExecution feedback:\n" +
                                                       json.dumps(feedback, ensure_ascii=False))):
        call = ask(messages(prompt_text))
        calls[name] = call
        branch = {"call_ids": ["draft", name]}
        if "sql" in call:
            branch.update(sql=call["sql"], result=preview(path, call["sql"]))
        else:
            branch["status"] = "review_failed"
        strategies[name] = branch
    return trace


def save_trace(folder, qid, trace):
    trace["utc"] = datetime.now(timezone.utc).isoformat()
    trace["input_sha256"] = {k: v[1] for k, v in FILES.items()}
    output = folder / f"{qid}.json"
    pending = output.with_suffix(".tmp")
    pending.write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
    pending.replace(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--question-id", type=int, choices=DEV_IDS, default=4)
    group.add_argument("--dev", action="store_true", help="Run all ten development questions")
    parser.add_argument("--smoke", action="store_true", help="Run a hand-written check on question 4")
    parser.add_argument("--provider", choices=URLS)
    parser.add_argument("--model")
    args = parser.parse_args()
    if args.smoke and (args.dev or args.question_id != 4 or args.provider or args.model):
        parser.error("Smoke mode uses question 4 and no model")
    if not args.smoke and not (args.provider and args.model):
        parser.error("Supply --provider and --model for a live run, or use --smoke")
    ids = DEV_IDS if args.dev else [args.question_id]
    for name, (_, digest) in FILES.items():
        verify(RAW / name, digest)
    questions = inputs(ids)
    if not args.smoke:
        try:
            ask = Model(args.provider, args.model)
        except ValueError as exc:
            parser.error(str(exc))
    folder = ROOT / "runs" / uuid.uuid4().hex
    folder.mkdir(parents=True)
    print("Run directory:", folder, flush=True)
    failed = False
    for q in questions:
        if args.smoke:
            result = preview(RAW / "california_schools.sqlite", SMOKE_SQL)
            trace = {"mode": "handwritten_smoke", "question": q, "sql": SMOKE_SQL, "result": result}
            print(json.dumps(result, ensure_ascii=False))
            failed = result["status"] != "ok"
        else:
            trace = run_question(q, ask)
            trace.update(mode="live", provider=args.provider, requested_model=args.model)
            errors = [c["error"] for c in trace["calls"].values() if "error" in c]
            failed |= bool(errors)
            print(q["question_id"], {n: b.get("result", {}).get("status", b.get("status"))
                  for n, b in trace["strategies"].items()}, errors, flush=True)
        save_trace(folder, q["question_id"], trace)
        if not args.smoke and any(e in ("HTTP 401", "HTTP 402", "HTTP 403", "HTTP 429") for e in errors):
            print("Stopped batch after a provider access, balance or rate-limit error.")
            break
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
