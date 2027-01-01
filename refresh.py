"""Publish a matched pair of public CSV exports. Uses only Python's standard library."""
import csv
import io
from http.client import HTTPException
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "https://aikillswhat.com"
FILES = {"jobs": "aikillswhat-occupations.csv", "models": "aikillswhat-models.csv"}
HEADERS = {
    "jobs": "slug,title,soc_code,category,industry,ai_exposure_score,score_delta,evidence_count,"
            "core_task_count,task_coverage,employment_bls,median_wage_usd_bls,bls_oews_year,"
            "score_calculated_at_utc,detail_url",
    "models": "slug,name,provider,provider_slug,release_date,modality,source_url,provenance,"
              "detected_at_utc,detail_url",
}
STAMP = re.compile(r"^# Generated (\S+) - (\d+) rows$", re.MULTILINE)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def utc(value):
    require(value.endswith("Z"), "UTC timestamp required")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def recent(value, now):
    require(-timedelta(minutes=5) <= now - utc(value) <= timedelta(minutes=30),
            "stale or future response")


def download(path, content_type):
    request = Request(BASE + path, headers={
        "User-Agent": "AIKillsWhat-OpenData/1.0 (+https://github.com/Aboodseada1/ai-exposure-dataset)",
        "Cache-Control": "no-cache",
    })
    with urlopen(request, timeout=30) as response:
        require(response.status == 200 and response.geturl() == request.full_url, "unexpected response")
        require(response.headers.get_content_type() == content_type, "wrong content type")
        raw = response.read(8_000_001)
        require(0 < len(raw) <= 8_000_000, "empty or oversized response")
        return raw.decode("utf-8")


def parse_export(kind, text, now):
    stamp = STAMP.search(text)
    require(stamp and text.startswith("# aikillswhat.com ") and text.endswith("\n"), "invalid CSV envelope")
    recent(stamp[1], now)
    data = io.StringIO(text[stamp.end():].lstrip("\r\n"), newline="")
    reader = csv.DictReader(data, strict=True)
    require(reader.fieldnames == HEADERS[kind].split(","), f"unexpected {kind} columns")
    rows = {}
    for row in reader:
        require(None not in row and None not in row.values(), "incomplete CSV row")
        slug = row["slug"]
        require(slug and slug not in rows and row["detail_url"] == f"{BASE}/{kind}/{slug}",
                "missing or duplicate identifier, or wrong detail link")
        rows[slug] = row
    require(rows and len(rows) == int(stamp[2]), "incomplete CSV")
    return rows


def validate(exports, stats, now):
    recent(stats["meta"]["generatedAt"], now)
    coverage = stats["data"]["coverage"]
    jobs = parse_export("jobs", exports["jobs"], now)
    models = parse_export("models", exports["models"], now)
    require(len(jobs) == coverage["occupations"] and len(models) == coverage["models"],
            "counts differ from the live index")
    score_times = []
    for job in jobs.values():
        ratio = float(job["task_coverage"])
        require(job["title"] and 0 <= ratio <= 1, "bad occupation or coverage")
        require(int(job["core_task_count"]) >= 0, "invalid task count")
        for field in ("employment_bls", "median_wage_usd_bls"):
            if job[field]:
                require(int(job[field]) > 0 and int(job["bls_oews_year"]) <= now.year,
                        "invalid employment or wage context")
        if job["ai_exposure_score"] != "":
            require(ratio == 1 and 0 <= float(job["ai_exposure_score"]) <= 100 and
                    int(job["evidence_count"]) >= 0 and -100 <= float(job["score_delta"]) <= 100,
                    "invalid or partially assessed score")
            score_times.append(utc(job["score_calculated_at_utc"]))
        else:
            require(not any(job[k] for k in ("score_calculated_at_utc", "evidence_count", "score_delta")),
                    "score fields on unrated occupation")
    require(score_times and len(score_times) == coverage["scored"] and
            max(score_times) == utc(coverage["lastCalculatedAt"]), "score snapshot mismatch")
    for model in models.values():
        require(model["name"] and model["provider"] and model["modality"] and model["provenance"]
                and model["source_url"].startswith("https://"), "missing model provenance")
        if model["release_date"]:
            utc(model["release_date"])
    require(max(utc(m["detected_at_utc"]) for m in models.values()) == utc(coverage["lastModelAt"]),
            "model snapshot mismatch")
    print(f"Verified {len(jobs)} occupations, {len(score_times)} scores and {len(models)} models")


def snapshot():
    exports = {k: download(f"/data/{k}.csv", "text/csv") for k in FILES}
    stats = json.loads(download("/api/stats", "application/json"))
    validate(exports, stats, datetime.now(timezone.utc))
    return exports


def publish(exports, directory):
    # A Git commit always contains both files from one validated fetch. On the
    # same UTC day, do not commit just to change two generation timestamps.
    old = {k: (directory / name).read_text(encoding="utf-8") for k, name in FILES.items()}
    for k in FILES:
        previous = STAMP.search(old[k])
        if previous:
            require(utc(STAMP.search(exports[k])[1]) >= utc(previous[1]), "snapshot would move backwards")
    def daily(text):
        return STAMP.sub(lambda m: m[1][:10], text)
    if all(daily(old[k]) == daily(exports[k]) for k in FILES):
        print("Already current for this UTC day")
        return
    for k, name in FILES.items():
        (directory / name).write_text(exports[k], encoding="utf-8")


if __name__ == "__main__":
    for delay in (0, 15, 60, 120):
        time.sleep(delay)
        try:
            pair = snapshot()
            break
        except (OSError, HTTPException, ValueError, TypeError, KeyError, csv.Error) as exc:
            print(f"Snapshot unavailable: {exc}", file=sys.stderr)
    else:
        sys.exit("Kept the previous snapshot after four unsuccessful attempts")
    publish(pair, Path("data"))
