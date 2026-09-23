"""특허 축 관측 수집기.

KIPRIS Plus 승인 전까지 공개 Google Patents 질의로 출원인별 공보 수를 센다.
이 출처는 KIPRIS 와 같은 값이 아니므로 관측마다 source 를 남기고, 산식 버전에
포함해 두 출처의 좌표를 같은 지도에서 비교하지 않게 한다.

이 수집기가 반드시 지키는 두 가지가 있다.

첫째, 존재하지 않는 출원인도 0건을 돌려준다. 따라서 주제 질의 전에 출원인만으로
조회해 별칭이 실재하는지 먼저 확인한다. 확인되지 않은 별칭의 0건은 EMPTY 가 아니라
ALIAS_UNVERIFIED 이며 좌표 입력이 되지 않는다.

둘째, 429/503 은 0건이 아니라 재시도 대상이다. 백오프 후에도 실패하면 RATE_LIMITED
로 보존하고, 관측 하나가 실패해도 나머지 수집은 계속한다.
"""

from __future__ import annotations

import argparse
import json
import random
import time
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEEDS_CONFIG = ROOT / "config" / "competitive-sets-v2.json"
PATENT_CONFIG = ROOT / "config" / "patent-axis-v1.json"
OUT_DIR = ROOT / "data" / "research" / "competitive-positioning"
ENDPOINT = "https://patents.google.com/xhr/query"

OK = "COLLECTED"
EMPTY = "EMPTY"
ALIAS_UNVERIFIED = "ALIAS_UNVERIFIED"
RATE_LIMITED = "RATE_LIMITED"
ACCESS_BLOCKED = "ACCESS_BLOCKED"
FAILED = "FAILED"


def now() -> str:
    return datetime.now(UTC).isoformat()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def build_query(terms: str, assignee: str, window: tuple[str, str] | None, field: str) -> str:
    parts = ["q=" + urllib.parse.quote_plus(terms), "assignee=" + urllib.parse.quote_plus(assignee)]
    if window:
        parts.append(f"after={field}:{window[0]}")
        parts.append(f"before={field}:{window[1]}")
    return "&".join(parts)


def request(query: str, *, timeout: int, attempts: int, pace: float) -> dict:
    """Return a status-tagged response; a throttled host is never counted as zero."""

    from curl_cffi import requests  # noqa: PLC0415

    url = ENDPOINT + "?url=" + urllib.parse.quote(query, safe="")
    last = {"status": FAILED, "detail": "not attempted"}
    for attempt in range(attempts):
        try:
            response = requests.get(url, impersonate="chrome", timeout=timeout)
        except Exception as error:  # noqa: BLE001 - an unreachable host is recorded, not scored as zero
            last = {"status": FAILED, "detail": type(error).__name__}
            time.sleep(pace * (2**attempt) + random.uniform(0, 0.4))  # noqa: S311 - jitter only
            continue
        if response.status_code in (429, 500, 502, 503, 504):
            last = {"status": RATE_LIMITED, "detail": f"http {response.status_code}"}
            time.sleep(pace * (2 ** (attempt + 1)) + random.uniform(0, 1.2))  # noqa: S311 - jitter only
            continue
        if response.status_code in (401, 403):
            return {"status": ACCESS_BLOCKED, "detail": f"http {response.status_code}"}
        if response.status_code != 200:
            return {"status": FAILED, "detail": f"http {response.status_code}"}
        try:
            results = json.loads(response.text).get("results")
        except Exception:  # noqa: BLE001 - a non-JSON body is a failure, not an empty result
            return {"status": FAILED, "detail": "unparseable body"}
        if not isinstance(results, dict) or "total_num_results" not in results:
            return {"status": FAILED, "detail": "unexpected payload shape"}
        total = int(results.get("total_num_results") or 0)
        return {"status": OK if total else EMPTY, "total": total, "detail": None}
    return last


def window_bounds(window_days: int) -> tuple[str, str]:
    end = datetime.now(UTC).date()
    start = end - timedelta(days=window_days)
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d")


def companies_in_scope(seeds: dict) -> dict[str, list[str]]:
    scope: dict[str, list[str]] = {}
    for seed in seeds["seeds"]:
        if seed.get("status") == "NOT_COMPARABLE":
            continue
        scope[seed["id"]] = ["LG전자", *seed["competitors"]]
    return scope


def verify_aliases(patent_config: dict, needed: set[str], args) -> dict[str, dict]:
    """Probe assignee-only so a wrong alias cannot masquerade as a genuine zero."""

    verdicts: dict[str, dict] = {}
    for company in sorted(needed):
        aliases = patent_config["assignees"].get(company)
        if not aliases:
            verdicts[company] = {"status": ALIAS_UNVERIFIED, "alias": None, "detail": "no configured alias"}
            print(f"{company:14} ALIAS_UNVERIFIED  (미설정)", flush=True)
            continue
        chosen = None
        detail = None
        for alias in aliases:
            outcome = request(
                build_query("", alias, None, patent_config["window_field"]),
                timeout=args.timeout,
                attempts=args.attempts,
                pace=args.pace,
            )
            if outcome["status"] == OK:
                chosen = alias
                detail = f"{outcome['total']} publications on record"
                break
            detail = outcome.get("detail") or outcome["status"]
            if outcome["status"] in (RATE_LIMITED, ACCESS_BLOCKED, FAILED):
                break
            time.sleep(args.pace)
        if chosen:
            verdicts[company] = {"status": OK, "alias": chosen, "detail": detail}
        else:
            verdicts[company] = {"status": ALIAS_UNVERIFIED, "alias": None, "detail": detail}
        print(f"{company:14} {verdicts[company]['status']:17} {verdicts[company].get('alias') or ''}", flush=True)
        time.sleep(args.pace)
    return verdicts


def stage_collect(args) -> int:
    seeds = load(SEEDS_CONFIG)
    patent_config = load(PATENT_CONFIG)
    scope = companies_in_scope(seeds)
    needed = {company for members in scope.values() for company in members}
    start, end = window_bounds(patent_config["window_days"])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = args.out or OUT_DIR / f"patent-axis-v1-{datetime.now(UTC).strftime('%Y%m%d')}.json"
    existing = load(out_path) if out_path.exists() else {}
    observations: dict[str, dict] = existing.get("observations", {})
    aliases: dict[str, dict] = existing.get("alias_verdicts", {})

    def snapshot() -> dict:
        return {
            "config_version": patent_config["version"],
            "source": patent_config["source"],
            "count_unit": patent_config["count_unit"],
            "is_approximation": True,
            "dedup_method": "none_publication_count",
            "window_field": patent_config["window_field"],
            "window_start": start,
            "window_end": end,
            "collected_at": now(),
            "alias_verdicts": aliases,
            "observations": observations,
        }

    # Alias verification costs one call per company and must survive an
    # interrupted run; otherwise every resume re-probes the same assignees.
    unresolved = {company for company in needed if aliases.get(company, {}).get("status") != OK}
    if unresolved:
        aliases.update(verify_aliases(patent_config, unresolved, args))
        out_path.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")

    calls = 0
    for seed_id, members in scope.items():
        terms = patent_config["seed_queries"].get(seed_id)
        for company in members:
            key = f"{seed_id}|{company}"
            if observations.get(key, {}).get("status") in (OK, EMPTY, ALIAS_UNVERIFIED):
                continue
            if calls >= args.budget:
                break
            verdict = aliases.get(company, {})
            if verdict.get("status") != OK:
                observations[key] = {
                    "seed_id": seed_id,
                    "company": company,
                    "metric": "PATENT",
                    "value": None,
                    "status": ALIAS_UNVERIFIED,
                    "query_string": None,
                    "alias": None,
                    "detail": verdict.get("detail"),
                    "observed_utc": now(),
                }
                continue
            if not terms:
                observations[key] = {
                    "seed_id": seed_id,
                    "company": company,
                    "metric": "PATENT",
                    "value": None,
                    "status": FAILED,
                    "query_string": None,
                    "alias": verdict["alias"],
                    "detail": "seed has no configured patent query",
                    "observed_utc": now(),
                }
                continue
            calls += 1
            query = build_query(terms, verdict["alias"], (start, end), patent_config["window_field"])
            outcome = request(query, timeout=args.timeout, attempts=args.attempts, pace=args.pace)
            observations[key] = {
                "seed_id": seed_id,
                "company": company,
                "metric": "PATENT",
                "value": outcome.get("total") if outcome["status"] in (OK, EMPTY) else None,
                "status": outcome["status"],
                "query_string": query,
                "alias": verdict["alias"],
                "detail": outcome.get("detail"),
                "observed_utc": now(),
            }
            print(
                f"{seed_id:26} {company:14} {outcome['status']:16} {observations[key]['value']}",
                flush=True,
            )
            out_path.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")
            time.sleep(args.pace + random.uniform(0, 0.6))  # noqa: S311 - jitter only

    out_path.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")
    counts: dict[str, int] = {}
    for row in observations.values():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(
        json.dumps(
            {
                "stage": "collect",
                "calls": calls,
                "observations": len(observations),
                "expected": sum(len(v) for v in scope.values()),
                "by_status": counts,
                "out": str(out_path),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=int, default=200, help="이번 실행에서 허용할 주제 질의 수")
    parser.add_argument("--pace", type=float, default=2.5, help="호출 간 기본 대기 초")
    parser.add_argument("--attempts", type=int, default=4, help="429/503 재시도 횟수")
    parser.add_argument("--timeout", type=int, default=25)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    if args.budget < 0 or args.pace < 0:
        parser.error("budget and pace must be nonnegative")
    return stage_collect(args)


if __name__ == "__main__":
    raise SystemExit(main())
