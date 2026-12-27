"""수집·첨부 추출·2차 가공 CLI.

  python -m edu_data sources                                  # 등록된 게시판 보기
  python -m edu_data collect --source cbe_welfare --pages 1 --attachments 3 --out ../web/data/programs.json
  python -m edu_data collect --source all --pages 1 --limit 30 --out ../web/data/programs.json
  python -m edu_data collect --include-closed                # 마감된 글까지(기본은 신청 기간이 지난 글 제외)
  python -m edu_data enrich --in ../web/data/programs.json --out ../web/data/programs.json --limit 10
  python -m edu_data extract downloads/지침.hwpx              # 첨부 텍스트 확인
  python -m edu_data fetch-attachment <url> --name 지침.hwpx   # 받아서 텍스트까지

  2차 가공(대기열 → 가공 → 반영):
  python -m edu_data export-pending --in ../web/data/programs.json --limit 20 --out pending_refine.json
  python -m edu_data refine --in pending_refine.json --out refined.json
  python -m edu_data apply-refined --in refined.json            # SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 필요
  python -m edu_data apply-refined --in refined.json --dry-run   # 키 없이 payload 확인
  python -m edu_data apply-refined --in refined.json --no-expire # 마감 지난 글 내림(status=expired) 생략
  python -m edu_data retire-sources --dry-run                     # 수집 목록에서 빠진 소스 글 내리기 확인(비공개 처리)
  python -m edu_data retire-sources                                # 실제로 내린다(status=retired)
  python -m edu_data source-refill --limit 10                      # 옛 한도로 잘린 글의 첨부를 다시 받아 전문으로 채운다
  python -m edu_data ai-export --limit 20 --budget-chars 300000    # AI 가공 대기열(원문 조각 포함) — docs/ai-refine.md
  python -m edu_data indexnow --in refined.json --dry-run        # 새·바뀐 주소만 확인 (INDEXNOW_KEY 필요)

  스냅샷에 바로 해설까지 넣기(웹이 읽는 파일):
  python -m edu_data refine --in ../web/data/programs.json --out ../web/data/programs.json --flat

  계산기 기준값(맞춤형복지 배정 점수 → DB 004):
  python -m edu_data collect --source all --calc-out data/calc_rules.json --out data/programs.json
  python -m edu_data calc-rules --in data/calc_rules.json          # SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 필요
  python -m edu_data calc-rules --in data/calc_rules.json --dry-run  # 후보·판정만 본다

환경변수: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY (2차 가공 반영에만 쓴다).
수집은 인증키가 필요 없다 — 공개 게시판만 읽는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from . import ai_refine, attachments, calc_rules, collect_guard, enrich, http, indexnow, pipeline, quality, refine, reviews
from . import noise
from .models import MAX_ATTACHMENT_CHARS
from .sources import SOURCES, adapter, list_sources, list_url_of
from .supabase import Supabase, SupabaseError


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _github_output(name: str, value: str) -> None:
    """GitHub Actions 스텝 출력($GITHUB_OUTPUT)에 판정을 남긴다 — 로컬 실행이면 아무 일도 안 한다."""
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")
    except OSError:
        pass


def _progress(program, meta) -> None:
    if meta.get("chars"):
        print(f"  · {program.source_id} {str(meta.get('name', ''))[:40]} → {meta.get('method')} {meta['chars']:,}자", flush=True)
    else:
        print(f"  ! {program.source_id} {str(meta.get('name', ''))[:40]} → {str(meta.get('warning', '실패'))[:80]}", flush=True)


def _optional_db() -> Supabase | None:
    """환경변수가 있을 때만 DB 를 연다 — 없으면 기록만 건너뛰고 수집은 그대로 돈다."""
    try:
        return Supabase.from_env()
    except Exception:  # noqa: BLE001
        return None


def _log_collect_run(db: object | None, row: dict[str, Any]) -> None:
    """edu_collect_runs 한 줄 — /admin '최근 수집 기록'이 이 표를 읽는다 (2026-12-20)."""
    log = getattr(db, "log_run", None)
    if not callable(log):
        return
    try:
        log(row)
    except Exception:  # noqa: BLE001 - 실행 기록이 없어도 수집·반영을 막지 않는다
        pass


def _record_source_status(
    db: object | None,
    source: str,
    *,
    status: str,
    ok: bool,
    count: int = 0,
    failures: int = 0,
    min_expected: int = 0,
    note: str = "",
) -> None:
    """소스별 수집 상태를 edu_source_status 에 남긴다 — /admin·/api/stats 의 source_status (2026-12-20).

    실패할 때는 last_success·last_count 를 지우지 않으려고 기존 행을 먼저 읽는다.
    006 SQL 전이라 표가 없으면 upsert 가 오류를 삼키므로 수집을 막지 않는다.

    2026-12-22: consecutive_failures 는 실행 횟수가 아니라 **연속 실패 일수(KST)** 다.
    예전에는 실패할 때마다 +1 해서 하루 두 번(오전 수동 + 지연 예약) 돌면 두 배로 늘었다
    (전북 jbe_budget: 실제 16일인데 6으로 표시). 이제 같은 날 재시도는 값을 그대로 두고,
    이전 last_attempt 의 KST 날짜가 오늘과 다를 때만 +1 한다.
    """
    upsert = getattr(db, "upsert_source_status", None)
    if not callable(upsert):
        return
    now = dt.datetime.now(dt.timezone.utc)
    previous: dict[str, Any] = {}
    getter = getattr(db, "source_status_of", None)
    if callable(getter):
        try:
            previous = getter(source) or {}
        except Exception:  # noqa: BLE001
            previous = {}
    if ok:
        consecutive = 0
    else:
        prev_days = max(int(previous.get("consecutive_failures") or 0), 0)
        prev_day = collect_guard.kst_date(previous.get("last_attempt"))
        today = collect_guard.kst_date(now)
        if prev_day is not None and prev_day == today:
            # 같은 날 재시도(예: 수동 실행 뒤 지연 예약) — 날짜 수는 늘리지 않는다
            consecutive = max(prev_days, 1)
        else:
            consecutive = prev_days + 1
    row = {
        "source": source,
        "status": status,
        "last_attempt": now.isoformat(timespec="seconds"),
        "last_success": now.isoformat(timespec="seconds") if ok else previous.get("last_success"),
        "last_count": int(count) if ok else previous.get("last_count"),
        "consecutive_failures": consecutive,
        "min_expected": int(min_expected) if min_expected else None,
        "note": (note or "")[:300],
        "updated_at": now.isoformat(timespec="seconds"),
    }
    try:
        upsert(row)
    except Exception:  # noqa: BLE001
        pass


def _sync_source_status_from_state(
    db: object | None,
    state_file: str | Path,
    *,
    today: dt.date,
    started: dt.datetime | None = None,
    log_collect_summary: bool = False,
) -> int:
    """수집 스텝이 남긴 `.collect-state.json` 으로 edu_source_status 를 맞춘다 (2026-12-20).

    워크플로 수집 스텝에는 Supabase 키가 없다(API 키 노출 범위를 넓히지 않으려고). 같은 작업의
    apply-refined 스텝은 키가 있고 첨부 캐시(tmp/attachments)의 상태 파일을 그대로 볼 수 있어,
    거기서 오늘(KST) 건드린 소스만 반영한다 — 어제 실패만 남은 소스까지 덮지 않는다.
    """
    state = collect_guard.load(state_file)
    entries = state.get("sources") or {}
    if not entries:
        return 0
    synced = 0
    ok_count = 0
    fail_count = 0
    total_count = 0
    for code, entry in entries.items():
        if not isinstance(entry, dict):
            continue
        success_date = collect_guard.kst_date(entry.get("last_success"))
        attempt_date = collect_guard.kst_date(entry.get("last_attempt"))
        if success_date != today and attempt_date != today:
            continue
        error = str(entry.get("last_error") or "").strip()
        min_expected = int(getattr(SOURCES.get(code), "min_expected", 0) or 0)
        if error:
            status = "blocked" if "BlockedError" in error else "failed"
            _record_source_status(
                db,
                code,
                status=status,
                ok=False,
                failures=int(entry.get("fail_count") or 1),
                min_expected=min_expected,
                note=error,
            )
            fail_count += 1
        else:
            count = int(entry.get("last_count") or 0)
            short = bool(min_expected and count < min_expected)
            _record_source_status(
                db,
                code,
                status="warn" if short else "ok",
                ok=True,
                count=count,
                failures=0,
                min_expected=min_expected,
                note=f"수집 {count}건" + (f" · 기대 최소 {min_expected}건 미달" if short else ""),
            )
            ok_count += 1
            total_count += count
        synced += 1
    if log_collect_summary and synced:
        now = dt.datetime.now(dt.timezone.utc)
        _log_collect_run(
            db,
            {
                "source": "collect",
                "started_at": (started or now).isoformat(timespec="seconds"),
                "finished_at": now.isoformat(timespec="seconds"),
                "inserted": total_count,
                "updated": 0,
                "unchanged": 0,
                "errors": fail_count,
                "note": f"소스 {synced}곳 · 정상 {ok_count} · 실패 {fail_count}",
            },
        )
    return synced


def _attach_config(args: argparse.Namespace) -> enrich.AttachConfig:
    return enrich.AttachConfig(
        max_files=args.attachment_files,
        max_file_bytes=args.attachment_bytes,
        max_chars=args.attachment_chars,
        budget_seconds=args.budget,
        cache_dir=Path(args.cache_dir) if getattr(args, "cache_dir", None) else None,
    )


# ── 오래된 글 다시 읽기 ──────────────────────────────────────
def cmd_refresh(args: argparse.Namespace) -> int:
    """이미 공개된 글을 게시판에서 다시 읽어 첨부·해설을 새로 만든다.

    매일 수집은 게시판 1쪽(최신 20건)만 본다. 그때 지침 본문을 제대로 못 읽어
    실무 체크포인트가 빈 글은, 글이 1쪽에서 밀려나면 규칙을 고쳐도 영원히 안 채워진다
    (2026-12-06 공개 14건). `source:source_id` 로 지정해 다시 읽고 `apply-refined` 로 반영한다.
    """
    wanted: dict[str, set[str]] = {}
    for item in args.ids.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" not in item:
            raise SystemExit(f"--ids 는 source:source_id 형식입니다 — {item}")
        code, source_id = item.split(":", 1)
        wanted.setdefault(code.strip(), set()).add(source_id.strip())

    rows: list[dict] = []
    missing: list[str] = []
    for code, ids in wanted.items():
        board = adapter(code, timeout=args.timeout)
        print(f"[{code}] {board.source.label} — 찾을 글 {len(ids)}건", flush=True)
        found: set[str] = set()
        for page in range(1, max(1, args.pages) + 1):
            try:
                entries = board.entries(page)
            except Exception as error:  # noqa: BLE001 - 게시판이 죽어도 나머지 소스는 계속
                print(f"  ! {page}쪽 목록 실패: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
                break
            if not entries:
                break
            for entry in entries:
                if entry.ntt_sn not in ids or entry.ntt_sn in found:
                    continue
                try:
                    detail = board.detail(entry.ntt_sn)
                except Exception as error:  # noqa: BLE001
                    print(f"  ! {entry.ntt_sn} 상세 실패: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
                    continue
                program = board.to_program(entry, detail)
                enrich.enrich([program], config=_refresh_attach_config(args), limit=1, progress=_progress)
                guide = refine.build_guide(program.to_dict())
                guide["attachment_hash"] = program.attachment_hash()
                rows.append(pipeline.program_to_row(program, guide=guide))
                found.add(entry.ntt_sn)
        for source_id in sorted(ids - found):
            missing.append(f"{code}:{source_id}")
    if missing:
        print(f"  ! {args.pages}쪽까지 찾지 못한 글 {len(missing)}건: {', '.join(missing)}", file=sys.stderr, flush=True)
    _write(Path(args.out), rows)
    print(f"{len(rows)}건 → {args.out}")
    return 0 if rows else 1


def _refresh_attach_config(args: argparse.Namespace) -> enrich.AttachConfig:
    return enrich.AttachConfig(
        max_files=args.attachment_files,
        max_file_bytes=args.attachment_bytes,
        max_chars=args.attachment_chars,
        budget_seconds=args.budget,
        cache_dir=Path(args.cache_dir) if args.cache_dir else None,
    )


# ── sources ─────────────────────────────────────────────────
def cmd_sources(_args: argparse.Namespace) -> int:
    for source in list_sources():
        print(f"{source.code:14} {source.region:2} {source.label}")
        print(f"{'':14} {list_url_of(source)}")
    return 0


# ── 수집 ────────────────────────────────────────────────────
def cmd_collect(args: argparse.Namespace) -> int:
    codes = list(SOURCES) if args.source in ("all", "전체") else [code.strip() for code in args.source.split(",") if code.strip()]
    today = dt.date.fromisoformat(args.today) if args.today else pipeline.today_kst()
    # 하루 한 번만 수집한다 — 오늘(KST) 이미 정상 수집한 소스는 게시판을 다시 두드리지 않는다.
    # (수동 실행 뒤 예약 크론이 또 돌던 일, 2026-12-06)
    state_file = collect_guard.state_path(args.cache_dir, args.state)
    state = collect_guard.load(state_file)
    db = _optional_db()
    programs = []
    skipped: list[str] = []
    failed: list[str] = []
    attempted = 0
    for code in codes:
        if not args.force and collect_guard.already_collected_today(state, code, today):
            print(f"[{code}] 오늘({today}) 이미 수집을 마쳤습니다 — 건너뜁니다 (--force 로 다시 받기)", flush=True)
            skipped.append(code)
            continue
        board = adapter(code, timeout=args.timeout)
        print(f"[{code}] {board.source.label}", flush=True)
        attempted += 1
        started = dt.datetime.now(dt.timezone.utc)
        min_expected = int(getattr(board.source, "min_expected", 0) or 0)
        try:
            collected = board.collect(pages=args.pages, limit=args.limit, with_detail=not args.no_detail)
            # 2026-12-20: 기대 최소 건수가 있는 소스가 0건이면 조용히 '성공'으로 넘기지 않는다
            if min_expected and len(collected) == 0:
                raise http.BlockedError(f"0건 — 기대 최소 {min_expected}건인데 아무것도 받지 못했습니다")
        except Exception as error:  # noqa: BLE001 - 한 게시판이 죽어도 나머지는 수집한다
            detail = f"{type(error).__name__}: {error}"
            collect_guard.mark(state, code, ok=False, error=detail)
            print(f"  ! 수집 실패: {detail}", file=sys.stderr, flush=True)
            failed.append(code)
            entry = (state.get("sources") or {}).get(code) or {}
            status = "blocked" if isinstance(error, http.BlockedError) else "failed"
            _record_source_status(
                db,
                code,
                status=status,
                ok=False,
                failures=int(entry.get("fail_count") or 1),
                min_expected=min_expected,
                note=detail,
            )
            _log_collect_run(
                db,
                {
                    "source": code,
                    "started_at": started.isoformat(timespec="seconds"),
                    "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    "inserted": 0,
                    "updated": 0,
                    "unchanged": 0,
                    "errors": 1,
                    "note": detail[:500],
                },
            )
            continue
        collect_guard.mark(state, code, ok=True, count=len(collected))
        # 행사·보도자료(성료·축제·수상…)는 교직원 복지·복무 자료가 아니다 — 제목으로 거른다 (src/edu_data/noise.py)
        kept = [program for program in collected if not noise.is_noise(program.name)]
        dropped = len(collected) - len(kept)
        print(f"  → {len(kept)}건" + (f" (행사·보도 {dropped}건 제외)" if dropped else ""), flush=True)
        programs.extend(kept)
        short = bool(min_expected and len(collected) < min_expected)
        note = f"수집 {len(collected)}건" + (f" (행사·보도 {dropped}건 제외)" if dropped else "")
        if short:
            note += f" · 기대 최소 {min_expected}건 미달"
        _record_source_status(
            db,
            code,
            status="warn" if short else "ok",
            ok=True,
            count=len(kept),
            failures=0,
            min_expected=min_expected,
            note=note,
        )
        _log_collect_run(
            db,
            {
                "source": code,
                "started_at": started.isoformat(timespec="seconds"),
                "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "inserted": len(kept),
                "updated": 0,
                "unchanged": 0,
                "errors": 0,
                "note": note[:500],
            },
        )

    # 이미 신청이 끝난 글은 여기서 뺀다 — 어차피 목록·검색에 뜨지 않는 글이
    # 첨부 다운로드·최신순 자리(--limit·--per-source)·2차 가공 대기열을 쓰지 않게(2026-12-04)
    if not collect_guard.save(state_file, state):
        print(f"  ! 수집 이력을 남기지 못했습니다({state_file}) — 다음 실행이 다시 받습니다", file=sys.stderr, flush=True)
    if skipped and not programs:
        print(f"오늘({today})은 이미 수집을 마친 소스뿐입니다 — 원본 게시판을 다시 두드리지 않고 비웠습니다", flush=True)
    if not args.include_closed:
        programs, closed = pipeline.filter_closed(programs, today=today)
        if closed:
            print(f"  이미 마감된 글 {closed}건 제외 — 첨부·자리를 쓰지 않습니다", flush=True)

    # 남길 글을 먼저 정하고 첨부를 받는다.
    # (예전에는 수집 직후 앞쪽 12건에서 첨부를 받은 뒤 정렬·절단해서, 버려질 글에 첨부 비용을 쓰고
    #  실제로 저장되는 글은 본문 없이 남았다 — 2026-12-01 실측 6/20건)
    # 소스마다 최소 --per-source 건은 남긴다 — 신규 게시판이 최신순 컷에서 0건이 되지 않게.
    # 지침처럼 몇 달에 1건씩만 올라오는 게시판은 소스 정의의 min_per_run 으로 자리를 더 잡는다
    # (예: 제주 총무과 자료실은 복무·휴가 지침이 공지 4건뿐이라 한 번에 모아야 목록이 5건을 넘는다).
    guarantees = {
        code: int(getattr(SOURCES.get(code), "min_per_run", 0) or args.per_source)
        for code in codes
        if code in SOURCES
    }
    programs = pipeline.pick_balanced(programs, args.limit, per_source=args.per_source, per_source_map=guarantees)

    if args.attachments:
        stats = enrich.enrich(
            programs,
            config=_attach_config(args),
            limit=args.attachments,
            progress=_progress,
        )
        print(f"첨부: 시도 {stats.tried} · 성공 {stats.ok} · 실패 {stats.failed} · {stats.chars:,}자", flush=True)
        for warning in stats.warnings[:5]:
            print(f"  ! {warning}", flush=True)

    rows: list[dict] = []
    for program in programs:
        guide = None
        if not args.no_refine:
            guide = refine.build_guide(program.to_dict())
            guide["attachment_hash"] = program.attachment_hash()
        # 첨부 본문은 자르지 않고 그대로 저장한다(전문) — AI 가 조각으로 나눠 끝까지 읽는다
        rows.append(pipeline.program_to_row(program, guide=guide))

    # 계산기 기준값(맞춤형복지 배정 점수) 후보. 반영은 `calc-rules --in … --db` 가 한다(같은 규칙·같은 결과).
    if args.calc_out:
        candidates = calc_rules.detect_rows(rows)
        _write(Path(args.calc_out), {"version": 1, "count": len(candidates), "items": candidates})
        print(f"계산기 기준값 후보 {len(candidates)}건 → {args.calc_out}", flush=True)

    if args.out:
        _write(Path(args.out), rows)
        print(f"{len(rows)}건 → {args.out}", flush=True)
    else:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    # 받으려던 게시판이 전부 실패했으면 실패로 끝낸다 — 예전에는 0건을 성공으로 넘겨 Actions 가 초록으로 남았다.
    # 일부만 실패한 날은 성공이다(한 게시판이 죽는 일은 흔하고, 나머지 글은 그대로 반영해야 한다).
    #
    # 2026-12-17: 하루 한 번 가드로 **오늘 이미 수집한 소스를 건너뛰고 남은 한두 소스만 다시 받은 실행**
    # (예: 중복 예약 실행에서 jbe_budget 만 재시도 → RemoteDisconnected)은 전부 실패해도 전체 실행의
    # 실패가 아니다. 그날 수집은 이미 끝났으므로 0 으로 끝내고, 워크플로가 warning 만 남기게 한다.
    failed_all = bool(attempted and len(failed) == attempted)
    if failed_all and skipped:
        print(
            f"  ! 다시 시도한 게시판 {attempted}곳이 실패했습니다({', '.join(failed)}) — "
            f"오늘 이미 수집을 마친 소스 {len(skipped)}곳이 있어 전체 실패로 처리하지 않습니다",
            flush=True,
        )
        _github_output("collect_result", "skipped_retry_failed")
        return 0
    if failed_all:
        print(f"! 받으려던 게시판 {attempted}곳이 모두 실패했습니다: {', '.join(failed)}", file=sys.stderr, flush=True)
        _github_output("collect_result", "failed")
        return 1
    _github_output("collect_result", "ok")
    return 0


# ── 첨부 ────────────────────────────────────────────────────
def cmd_extract(args: argparse.Namespace) -> int:
    path = Path(args.file)
    data = path.read_bytes()
    extraction = attachments.extract_text(path.name, data, max_chars=args.chars)
    print(f"{path.name} — {attachments.kind_of(path.name, data)} · {extraction.method} · {len(extraction.text):,}자 · 표 {extraction.tables}")
    if extraction.warnings:
        print("주의: " + " / ".join(extraction.warnings[:3]))
    print(extraction.text[: args.chars])
    return 0


def cmd_fetch_attachment(args: argparse.Namespace) -> int:
    downloaded = attachments.fetch_attachment(args.url, timeout=args.timeout)
    name = args.name or downloaded.name or "attachment"
    extraction = attachments.extract_text(name, downloaded.data, max_chars=args.chars)
    print(f"{name} — {len(downloaded.data):,}바이트 · {extraction.method} · {len(extraction.text):,}자")
    print(extraction.text[: args.chars])
    return 0


def cmd_enrich(args: argparse.Namespace) -> int:
    rows = pipeline.load_rows(args.input)
    programs = [pipeline.row_to_program(row) for row in rows]
    stats = enrich.enrich(
        programs,
        config=_attach_config(args),
        limit=args.limit,
        only_missing=not args.force,
        progress=_progress,
    )
    by_id = {program.id: program for program in programs}
    for row in rows:
        program = by_id.get(str(row.get("id")))
        if not program:
            continue
        row["attachment_text"] = program.attachment_text
        row["practice_text"] = program.practice_text
        row["attachment_meta"] = program.attachment_meta
        row["attachment_hash"] = program.attachment_hash()
    _write(Path(args.out or args.input), rows)
    print(f"첨부: 시도 {stats.tried} · 성공 {stats.ok} · 실패 {stats.failed} · {stats.chars:,}자 → {args.out or args.input}")
    return 0


# ── 2차 가공 ────────────────────────────────────────────────
def cmd_export_pending(args: argparse.Namespace) -> int:
    if args.db:
        db = Supabase.from_env()
        if db is None:
            raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다.")
        items = db.pending(limit=args.limit)
    else:
        rows = pipeline.load_rows(args.input)
        items = pipeline.export_pending(rows, limit=args.limit, skip_closed=not args.include_closed)
    _write(Path(args.out), {"version": pipeline.QUEUE_VERSION, "count": len(items), "items": items})
    print(f"{len(items)}건 → {args.out}")
    return 0


def cmd_refine(args: argparse.Namespace) -> int:
    rows = pipeline.load_rows(args.input)
    # 운영자 규칙(edu_refine_rules)을 DB 에서 읽어 스위치로 쓴다 — 본문 전체는 AI 2차 가공 지침이다.
    rules = None
    if args.db_rules:
        db = Supabase.from_env()
        if db is None:
            print("! SUPABASE 키가 없어 DB 규칙을 읽지 못했습니다 — 기본 규칙으로 가공합니다.", file=sys.stderr)
        else:
            current = db.refine_rules()
            body = str(current.get("body") or "")
            rules = refine.parse_rules(body, version=str(current.get("version") or ""))
            print(f"규칙 v{rules.version} — 제목 다듬기 {rules.plain_titles}, 함정 {rules.pitfall_max}개")
    refined = pipeline.refine_items(rows, rules=rules)
    if args.flat:
        merged, changed = pipeline.merge_rows(rows, refined)
        _write(Path(args.out or args.input), merged)
        print(f"{len(rows)}건 중 {changed}건 갱신 → {args.out or args.input}")
    else:
        _write(Path(args.out), refined)
        print(f"{len(refined)}건 → {args.out}")
    return 0


def cmd_apply_refined(args: argparse.Namespace) -> int:
    rows = pipeline.load_rows(args.input)
    started = dt.datetime.now(dt.timezone.utc)
    db = None if args.dry_run else Supabase.from_env()
    if db is None and not args.dry_run:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다. --dry-run 으로 payload 만 확인할 수 있습니다.")
    expired_count = 0
    def _report_error(row_id: str, stage: str, error: Exception) -> None:
        # 조용히 삼키면 왜 안 올라갔는지 알 수 없다 — 어느 글의 어느 단계에서 무엇이 났는지 남긴다
        print(f"  ! 실패 {row_id or '(id 없음)'} · {stage}: {type(error).__name__}: {error}", file=sys.stderr)

    counts = pipeline.apply_refined(rows, db, dry_run=args.dry_run, on_error=_report_error)
    print(" ".join(f"{key}={value}" for key, value in counts.items()))
    # 수집 스텝의 상태 파일(.collect-state.json)을 source_status 표에 반영한다 (2026-12-20)
    if db is not None and not args.dry_run:
        try:
            _sync_source_status_from_state(
                db,
                collect_guard.state_path(explicit=getattr(args, "state", None)),
                today=dt.date.fromisoformat(args.today) if args.today else pipeline.today_kst(),
                started=started,
                log_collect_summary=Path(args.input).name == "programs.json",
            )
        except Exception as error:  # noqa: BLE001 - 상태 기록이 없어도 반영 결과는 버린다
            print(f"  ! 소스 상태 기록 생략: {error}", file=sys.stderr)
    # 반영이 끝나면 신청 기간이 지난 글을 DB 에서도 내린다 — 수집에서 빠진 오래된 글의 상태를 맞춘다.
    # (상세 페이지의 '마감' 안내·noindex 는 status='expired' 로 켜진다. 초안은 건드리지 않는다.)
    if db is not None and not args.dry_run and not args.no_expire:
        try:
            expired = pipeline.expire_programs(db, today=dt.date.fromisoformat(args.today) if args.today else None)
            expired_count = int(expired or 0)
            if expired:
                print(f"마감 지난 자료 {expired}건 내림(status=expired)")
        except SupabaseError as error:
            # 마감 내림이 실패해도 반영 결과는 버리지 않는다 — 화면은 날짜로도 거르고 있다
            print(f"  ! 마감 내림 생략: {error}", file=sys.stderr)
    # 취소·철회·무기한 연기된 공고도 내린다 (2026-12-14) — 마감과 같은 처리(status='expired'),
    # 상세 주소는 그대로 열린다. 공개 글의 제목·요약만 훑어 찾는다(첨부 전문은 다시 읽지 않는다).
    if db is not None and not args.dry_run and not args.no_cancel:
        try:
            cancelled = pipeline.expire_cancelled_programs(db)
            if cancelled.get("cancelled"):
                print(f"취소·철회 자료 {cancelled['cancelled']}건 내림(status=expired)")
                for program_id, hint in cancelled.get("hits") or []:
                    print(f"  · {program_id} — {hint}")
            if cancelled.get("skipped"):
                print(f"  ! 취소 글 내리기 건너뜀 — {cancelled['skipped']}", file=sys.stderr)
        except SupabaseError as error:
            # 취소 내림이 실패해도 반영 결과는 버리지 않는다
            print(f"  ! 취소 내림 생략: {error}", file=sys.stderr)
    # 수집 목록에서 뺀(은퇴한) 소스의 기존 공개 글도 내린다 — 소스를 빼도 그 소스 글이
    # 홈·`/open`·`/latest` 에 남아 있던 일이 없도록(2026-12-05). 판단 기준은 오늘 수집
    # 건수가 아니라 `sources.SOURCES` 레지스트리다(pipeline.retire_orphan_sources).
    if db is not None and not args.dry_run and not args.no_retire:
        try:
            retired = pipeline.retire_orphan_sources(db)
            if retired.get("retired"):
                detail = ", ".join(f"{code} {count}건" for code, count in sorted(retired["sources"].items()))
                print(f"은퇴 소스 글 {retired['retired']}건 내림(status=retired) — {detail}")
            if retired.get("skipped"):
                print(f"  ! 은퇴 소스 정리 건너뜀 — {retired['skipped']}", file=sys.stderr)
            if retired.get("preserved"):
                print(f"  · 은퇴 소스라도 보존 — {', '.join(retired['preserved'])}")
        except SupabaseError as error:
            # 은퇴 소스 정리가 실패해도 반영 결과는 버리지 않는다
            print(f"  ! 은퇴 소스 정리 생략: {error}", file=sys.stderr)
    # 공개 글 분야 재판정 (2026-12-27) — 분류 규칙을 고친 뒤 다시 수집되지 않는 옛 글의 분야를 맞춘다.
    # 예: pen_job:1185851(금성고 기간제교사) 제휴·생활 → 기간제·공무직. 제목에 근거가 있을 때만 바꾼다.
    if db is not None and not args.dry_run and not args.no_reclassify:
        try:
            moved = pipeline.reclassify_published(db)
            if moved.get("fixed"):
                print(f"분야 재판정 {moved['fixed']}건 정정")
                for program_id, old, new in moved.get("changed") or []:
                    print(f"  · {program_id} — {old} → {new}")
            if moved.get("skipped"):
                print(f"  ! 분야 재판정 건너뜀 — {moved['skipped']}", file=sys.stderr)
        except SupabaseError as error:
            # 재판정이 실패해도 반영 결과는 버리지 않는다
            print(f"  ! 분야 재판정 생략: {error}", file=sys.stderr)
    if counts.get("rejected"):
        # 공개하지 않은 글은 이유를 남긴다 — 조용히 사라지면 왜 안 올라갔는지 알 수 없다
        for row in rows:
            if quality.publishable(row.get("guide")):
                continue
            name = str(row.get("name") or row.get("id") or "")[:40]
            print(f"  · 보류 {name} — {quality.pending_reason(row.get('guide'))}")
    # 반영이 끝난 자리에서 새·바뀐 주소를 검색 엔진에 알린다 (IndexNow).
    # 열쇠가 없으면 조용히 건너뛴다 — 처음 붙일 때 워크플로를 빨간 X 로 만들지 않는다.
    if not args.dry_run and not args.no_indexnow:
        # 아직 공개 전(pending)인 새 글 주소는 알리지 않는다 — AI 가 쓴 뒤 ai_refine.apply 가 알린다
        try:
            states = db.program_states([row.get("id") for row in rows])
            visible = {state.get("id") for state in states if state.get("status") in ai_refine.VISIBLE}
            notify_indexnow([row for row in rows if row.get("id") in visible])
        except SupabaseError as error:
            print(f"  ! 검색 알림 생략: {error}", file=sys.stderr)
    # 운영자 화면(/admin)의 '최근 수집 기록' — 실제로 DB 에 들어간 결과를 남긴다(2026-12-20)
    if db is not None and not args.dry_run:
        _log_collect_run(
            db,
            {
                "source": "apply-refined",
                "started_at": started.isoformat(timespec="seconds"),
                "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "inserted": int(counts.get("uploaded", 0)),
                "updated": int(counts.get("refined", 0)),
                "unchanged": int(counts.get("kept_ai", 0)),
                "errors": int(counts.get("errors", 0)),
                "note": (
                    f"{Path(args.input).name} · 적재 {counts.get('uploaded', 0)} · 해설 {counts.get('refined', 0)}"
                    f" · 검증 미달 {counts.get('rejected', 0)} · 마감 내림 {expired_count}"
                )[:500],
            },
        )
    return 0 if counts["errors"] == 0 else 1


def cmd_reclassify(args: argparse.Namespace) -> int:
    """공개 글 제목으로 분야를 다시 판정 — 다른 것만 보고하거나(드라이런) category 만 고친다.

    apply-refined 뒤에도 매 실행마다 자동으로 돌지만, 분류 규칙을 바꿔 본 뒤 먼저 확인할 때 따로 돌린다.
    """
    db = Supabase.from_env()
    if db is None:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 필요합니다.")
    result = pipeline.reclassify_published(db, dry_run=args.dry_run)
    prefix = "드라이런 — " if args.dry_run else ""
    print(f"{prefix}공개 글 {result['checked']}건 재판정 · 분야가 다른 글 {len(result['changed'])}건")
    for program_id, old, new in result["changed"]:
        print(f"  · {program_id} — {old} → {new}")
    if args.dry_run:
        print("  (드라이런 — DB 에 쓰지 않았습니다)")
    else:
        print(f"  정정 {result['fixed']}건")
    if result.get("skipped") and not args.dry_run:
        print(f"  ! 건너뜀 — {result['skipped']}", file=sys.stderr)
    return 0


def _detail_fetcher():
    """게시판 상세 재조회 — 본문이 빈 글을 저장된 글번호로 다시 읽어 DB 칸을 만든다 (2026-12-15).

    수집과 같은 어댑터·같은 파서를 쓴다(to_program) — 기간·대상·금액이 수집과 다른 규칙으로 만들어지지 않게.
    게시판(EgovBoard) 소스만 다시 읽는다. 나머지 CMS 는 목록 주소 규칙이 달라 글번호만으로 상세를 못 연다.
    """
    from .sources.egov_board import EgovBoard, ListEntry

    boards: dict[str, Any] = {}

    def fetch(source: str, source_id: str, name: str) -> dict[str, Any] | None:
        if not source or not source_id:
            return None
        board = boards.get(source)
        if board is None:
            try:
                candidate = adapter(source)
            except Exception:  # noqa: BLE001 - 모르는 소스는 다시 읽지 않는다
                candidate = None
            board = candidate if isinstance(candidate, EgovBoard) else None
            boards[source] = board
        if board is None:
            return None
        detail = board.detail(source_id)
        body = str(detail.body_text or "").strip()
        if not body:
            return None
        program = board.to_program(ListEntry(ntt_sn=source_id, title=name or detail.title), detail)
        fields: dict[str, Any] = {
            "body_text": body[:30000],
            "extra": {"body_text": body[:4000]},
        }
        if len(body) >= quality.MIN_BODY_CHARS:
            fields["content_html"] = pipeline.notice_body_html(body)
        for key, value in (
            ("summary", program.summary),
            ("target", program.target),
            ("amount", program.amount),
            ("apply_method", program.apply_method),
            ("deadline", program.deadline),
            ("apply_start", program.apply_start or ""),
            ("apply_end", program.apply_end or ""),
        ):
            if str(value or "").strip():
                fields[key] = value
        return fields

    return fetch


def cmd_source_refill(args: argparse.Namespace) -> int:
    """옛 한도로 잘려 저장된 글의 첨부를 다시 받아 전문으로 채운다 — 한 번에 조금씩, 나머지는 다음 실행이."""
    # ① 본문이 빈 글의 상세를 저장된 주소로 다시 읽는다 (2026-12-15) — 수집 회차에 상세가 실패한 글
    detail_report = (
        pipeline.detail_refill(
            _require_db(),
            limit=args.detail,
            fetch=_detail_fetcher(),
            dry_run=args.dry_run,
            progress=lambda program_id, chars: print(f"  · 본문 다시 읽음 {program_id} — {chars}자"),
        )
        if args.detail > 0
        else {"filled": [], "failed": [], "skipped": [], "errors": []}
    )
    if detail_report["filled"] or detail_report["failed"] or detail_report["errors"]:
        label = " (dry-run)" if args.dry_run else ""
        print(
            f"본문 다시 읽기{label}: filled={len(detail_report['filled'])} failed={len(detail_report['failed'])} "
            f"skipped={len(detail_report['skipped'])}"
        )
        for item in detail_report["errors"]:
            print(f"  ! 상세 재조회 실패 {item['id']} — {item['error']}", file=sys.stderr)
    report = pipeline.source_refill(
        _require_db(),
        limit=args.limit,
        config=enrich.AttachConfig(budget_seconds=args.budget, cache_dir=Path(args.cache_dir) if args.cache_dir else None),
        dry_run=args.dry_run,
        progress=_progress,
    )
    label = " (dry-run — DB 에 쓰지 않음)" if args.dry_run else ""
    print(
        f"원문 다시 채우기{label}: filled={len(report['filled'])} failed={len(report['failed'])} "
        f"remaining={report['remaining']} retry={len(report['retry'])}"
    )
    for program_id in report["retry"]:
        print(f"  · 못 읽은 파일이 있음 {program_id} — 다음 실행이 다시 시도합니다")
    for program_id in report["failed"]:
        print(f"  · 못 읽음 {program_id} — 더는 시도하지 않습니다(attachment_meta 에 full·ok=false)")
    for item in report["errors"]:
        print(f"  ! 실패 {item['id']} — {item['error']}", file=sys.stderr)
    return 0 if not report["errors"] else 1


def cmd_ai_export(args: argparse.Namespace) -> int:
    """피클 쪽 AI 2차 가공 대기열 — MCP refine_next 와 같은 함수(ai_refine.queue)."""
    payload = ai_refine.queue(_require_db(), limit=args.limit, budget_chars=args.budget_chars)
    _write(Path(args.out), payload)
    print(f"AI 가공 대기 {payload['counts']} → {args.out}")
    return 0


def cmd_ai_apply(args: argparse.Namespace) -> int:
    """피클이 쓴 결과 반영 — MCP refine_save 와 같은 함수(ai_refine.apply)."""
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    report = ai_refine.apply(_require_db(), payload if isinstance(payload, dict) else {}, dry_run=args.dry_run)
    if args.report:
        _write(Path(args.report), report)
    print(" ".join(f"{key}={value}" for key, value in report["counts"].items()))
    for item in report["rejected"]:
        print(f"  · 반려 {item['id']} — {' · '.join(item['problems'][:3])}")
    for item in report["errors"]:
        print(f"  ! 실패 {item['id']} — {item['error']}", file=sys.stderr)
    return 0 if not report["errors"] else 1


def cmd_mcp(args: argparse.Namespace) -> int:
    from . import mcp_server  # mcp 패키지는 이 명령에서만 필요하다

    mcp_server.main()
    return 0


def _require_db() -> Supabase:
    db = Supabase.from_env()
    if db is None:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다.")
    return db


def notify_indexnow(rows: list[dict], *, site_url: str | None = None, dry_run: bool = False) -> dict:
    """반영한 글의 공개 주소를 IndexNow 로 보낸다. 실패해도 예외를 올리지 않는다."""
    site = (site_url or os.environ.get("SITE_URL") or os.environ.get("NEXT_PUBLIC_URL") or "https://edu.mmooaa.com").rstrip("/")
    key = (os.environ.get("INDEXNOW_KEY") or "").strip()
    urls = indexnow.program_urls(rows, site)
    if dry_run:
        print(f"IndexNow 대상 {len(urls)}건 (dry-run)")
        for url in urls[:10]:
            print(f"  · {url}")
        return {"submitted": 0, "status": -1, "ok": False, "error": "dry-run"}
    if not key:
        print("  (IndexNow 열쇠(INDEXNOW_KEY)가 없어 검색 알림을 건너뜁니다)")
        return {"submitted": 0, "status": -1, "ok": False, "error": "no key"}
    host = urllib.parse.urlsplit(site).netloc
    result = indexnow.submit(urls, host=host, key=key, key_location=f"{site}/{key}.txt")
    state = "ok" if result.get("ok") else f"실패({result.get('error') or result.get('status')})"
    print(f"IndexNow {result.get('submitted', 0)}건 → {state}")
    return result


def cmd_indexnow(args: argparse.Namespace) -> int:
    """새·바뀐 주소를 IndexNow 로 보낸다 (apply-refined 가 자동으로 부르는 것과 같은 경로)."""
    rows = pipeline.load_rows(args.input)
    result = notify_indexnow(rows, site_url=args.site or None, dry_run=args.dry_run)
    return 0 if result.get("ok") or args.dry_run or result.get("error") in ("no key",) else 1


# ── 은퇴한 수집 소스 정리 ──────────────────────────────
def cmd_retire_sources(args: argparse.Namespace) -> int:
    """수집 목록에서 빠진(은퇴한) 소스의 공개 글을 비공개로 내린다.

    이미 `apply-refined` 가 반영 끝에 자동으로 부르지만, 먼저 어떤 글이 내려가는지 보려면
    `retire-sources --dry-run`, 한 번에 많이 내려가는 날은 `--force` 를 준다.
    """
    db = Supabase.from_env()
    if db is None:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다.")
    result = pipeline.retire_orphan_sources(db, dry_run=args.dry_run, force=args.force)
    if result.get("sources"):
        detail = ", ".join(f"{code} {count}건" for code, count in sorted(result["sources"].items()))
        print(f"은퇴 소스: {detail}")
    if result.get("preserved"):
        print(f"  · 은퇴 소스라도 보존 — {', '.join(result['preserved'])}")
    if result.get("skipped") and result["skipped"] != "dry-run":
        print(f"  ! 건너뜀 — {result['skipped']}", file=sys.stderr)
    label = "내릴" if args.dry_run else "내림"
    print(f"은퇴 소스 글 {result['retired']}건 {label}(status={pipeline.RETIRED_STATUS}) · 사유: {args.reason or '(소스 목록에서 제외)'}")
    return 0


# ── 계산기 기준값 ────────────────────────────────────────────
def _calc_candidates(path: str) -> list[dict]:
    """탐지 결과 파일(calc_rules.json) 또는 글 목록(programs.json) → 후보."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.get("items") and all(isinstance(item, dict) and item.get("kind") for item in data["items"]):
        return list(data["items"])
    rows = pipeline.load_rows(path)
    return calc_rules.detect_rows(rows)


def cmd_calc_rules(args: argparse.Namespace) -> int:
    """맞춤형복지 배정 점수 후보 → edu_calc_rules (004). 어떤 워크플로·에이전트가 돌려도 같은 결과."""
    candidates = _calc_candidates(args.input)
    db = None
    applied: dict[str, dict] = {}
    if not args.dry_run:
        db = Supabase.from_env()
        if db is None:
            raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다. --dry-run 으로 후보만 볼 수 있습니다.")
        # 004 를 실행하지 않은 DB 라면 RPC 가 없다 — 수집을 빨간 X 로 만들지 않고 안내만 한다
        try:
            db.upsert_calc_rule({"kind": calc_rules.KIND, "code": "", "status": "pending", "payload": {}})
        except SupabaseError as error:
            if "edu_upsert_calc_rule" in str(error) or "PGRST202" in str(error):
                print("! 004_calc_rules.sql 을 먼저 실행해야 합니다 — 계산기는 지금 코드 기본값으로 동작합니다.", file=sys.stderr)
                return 0
            raise
        applied = db.calc_rules("applied")
    planned = calc_rules.plan(candidates, applied)
    if any(item["status"] == "applied" for item in planned) and not args.dry_run and not applied:
        print("  (적용 중인 기준값이 없습니다 — 004_calc_rules.sql 을 실행했는지 확인하세요)", file=sys.stderr)
    counts = calc_rules.apply_candidates(planned, db, dry_run=args.dry_run)
    print(" ".join(f"{key}={value}" for key, value in counts.items()))
    return 0 if counts.get("errors", 0) == 0 else 1


# ── 후기·팁(블로그 수집 → 1인칭 각색) ─────────────────────────
def cmd_reviews(args: argparse.Namespace) -> int:
    """주제별 네이버 블로그 후보를 모아 규칙으로 1인칭 각색한 JSON 을 만든다.

    키가 없으면 빈 결과로 끝난다(수집·게시는 계속) — CI 에 키를 넣기 전에도 파이프라인이 멈추지 않게.
    """
    codes = [t.code for t in reviews.TOPICS] if args.topic in ("all", "전체") else [c.strip() for c in args.topic.split(",") if c.strip()]
    programs = pipeline.load_rows(args.programs) if args.programs and Path(args.programs).exists() else []
    if args.programs and not programs:
        print(f"  (공고 연결 없이 진행 — {args.programs} 가 없습니다)", flush=True)
    items: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    # 지금 DB 에 있는 후기 — 같은 원문 재사용·제목 중복을 막는 비교 대상(2026-12-04)
    existing: list[dict[str, Any]] = []
    try:
        db = Supabase.from_env()
        if db is not None:
            existing = db.review_index()
    except SupabaseError as error:
        print(f"  (후기 중복 검사 생략 — {error})", file=sys.stderr)
    try:
        reviews._credentials()
    except reviews.ReviewError as error:
        print(f"! {error}", file=sys.stderr)
        print("  후기 수집을 건너뜁니다 — 수집·가공은 그대로 진행됩니다.", file=sys.stderr)
        _write(Path(args.out), {"version": 1, "count": 0, "items": [], "skipped": [{"reason": str(error)}]})
        return 0

    for code in codes:
        topic = reviews.topic_of(code)
        print(f"[{code}] {topic.label}", flush=True)
        try:
            found = reviews.collect_topic(topic, per_query=args.per_query, limit=args.limit)
        except reviews.ReviewError as error:
            print(f"  ! {error}", file=sys.stderr, flush=True)
            continue
        program = reviews.pick_program(topic, programs)
        made = 0
        for candidate in found["candidates"]:
            tip = reviews.rewrite_tip(candidate["text"], topic, seed=candidate["url"])
            # 2026-12-04 품질 게이트 — 원문·공고가 주제와 맞는지, 이미 올린 제목과 겁치지 않는지는
            # DB 를 같이 봐야 알 수 있다(index.load()). DB 키가 없으면 규칙 검사만 통과시킨다.
            problems = reviews.validate_tip(
                tip,
                source_text=candidate["text"],
                program=program,
                existing=existing,
                source_title=str(candidate.get("title") or ""),
            )
            if problems:
                skipped.append({"url": candidate["url"], "reason": " · ".join(problems[:3])})
                continue
            payload = reviews.build_review(topic=topic, item=candidate, text=candidate["text"], tip=tip, program=program)
            items.append(payload)
            existing.append({key: payload.get(key) for key in ("source_key", "headline", "topic", "program_id")})
            made += 1
        print(f"  → 후보 {found['searched']}건 중 {made}건 각색", flush=True)

    _write(Path(args.out), {"version": 1, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "count": len(items), "items": items, "skipped": skipped[:30]})
    print(f"{len(items)}건 → {args.out}")
    return 0


def cmd_reviews_rewrite(args: argparse.Namespace) -> int:
    """각색 전 재료를 규칙 각색해 tips JSON 으로 만든다.

    입력 두 가지 모양을 받는다.
      · {"by_topic": {코드: [candidate, ...]}} — `reviews` 가 모은 후보(글 본문 포함)
      · {"items": [{topic, headline, body, voice, ...}]} — AI 가 다시 쓴 글(검증만 한다)
    """
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    items: list[dict[str, Any]] = []
    rejected = 0

    for code, candidates in ((data.get("by_topic") or {}) if isinstance(data, dict) else {}).items():
        topic = reviews.topic_of(code)
        for candidate in candidates or []:
            tip = reviews.rewrite_tip(candidate.get("text", ""), topic, seed=candidate.get("url", ""))
            if reviews.validate_tip(tip, source_text=candidate.get("text", "")):
                rejected += 1
                continue
            items.append(reviews.build_review(topic=topic, item=candidate, text=candidate.get("text", ""), tip=tip))

    for row in (data.get("items") or []) if isinstance(data, dict) else []:
        if not isinstance(row, dict):
            continue
        try:
            topic = reviews.topic_of(str(row.get("topic") or ""))
        except KeyError:
            rejected += 1
            continue
        tip = {key: row.get(key) for key in ("kind", "voice", "headline", "body", "confidence")}
        if reviews.validate_tip(tip, source_text=str(row.get("source_text") or "")):
            rejected += 1
            continue
        payload = {**reviews.build_review(topic=topic, item={}, text="", tip=tip), **{k: v for k, v in row.items() if k != "source_text"}}
        items.append(payload)

    _write(Path(args.out), {"version": 1, "count": len(items), "rejected": rejected, "items": items})
    print(f"{len(items)}건 → {args.out} (검증 제외 {rejected}건)")
    return 0


def cmd_reviews_apply(args: argparse.Namespace) -> int:
    """후기·팁 JSON 을 DB 에 적재(003). 검증에 떨어진 건은 넣지 않는다."""
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    rows = data.get("items") if isinstance(data, dict) else data
    rows = [row for row in (rows or []) if isinstance(row, dict)]
    counts = {"inserted": 0, "updated": 0, "unchanged": 0, "rejected": 0, "errors": 0}
    db = None if args.dry_run else Supabase.from_env()
    if db is None and not args.dry_run:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다. --dry-run 으로 모양만 확인할 수 있습니다.")
    # 2026-12-04 품질 게이트 — 같은 원문 재사용·제목 중복은 DB 를 봐야 알 수 있다
    existing = db.review_index() if db is not None else []
    for row in rows:
        problems = reviews.validate_tip(
            row,
            existing=existing,
            program={"name": row.get("program_name") or ""} if row.get("program_name") else None,
        )
        if problems:
            counts["rejected"] += 1
            print(f"  · 제외 {str(row.get('headline') or '')[:30]} — {' · '.join(problems[:3])}")
            continue
        if args.dry_run or db is None:
            counts["inserted"] += 1
            continue
        try:
            result = db.upsert_review(row)
        except SupabaseError as error:
            if "edu_upsert_review" in str(error):
                print(f"! 003_program_reviews.sql 을 먼저 실행해야 합니다: {error}", file=sys.stderr)
                return 2
            counts["errors"] += 1
            continue
        if result in counts:
            counts[result] += 1
            existing.append({key: row.get(key) for key in ("source_key", "headline", "topic", "program_id")})
        else:
            counts["errors"] += 1
    print(" ".join(f"{key}={value}" for key, value in counts.items()))
    return 0 if counts["errors"] == 0 else 1


def cmd_reviews_audit(args: argparse.Namespace) -> int:
    """게시된 후기·팁을 품질 게이트로 다시 본다 — 내릴 것을 사람이 고르는 자리.

    --hide-failed 를 주면 문제가 있는 행을 바로 내린다(지우지 않고 is_hidden=true).
    기본은 읽기만 하고 JSON 으로 남긴다.
    """
    db = Supabase.from_env()
    if db is None:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다.")
    rows = db.reviews(limit=args.limit)
    audited = reviews.audit_rows(rows)
    failed = [row for row in audited if row.get("problems")]
    print(f"후기 {len(audited)}건 중 문제 {len(failed)}건")
    for row in audited:
        mark = "!" if row.get("problems") else "·"
        state = "hidden" if row.get("is_hidden") else "공개"
        print(f"{mark} [{state}] {row.get('id')} | {row.get('topic')} | {str(row.get('headline') or '')[:40]}")
        for problem in row.get("problems") or []:
            print(f"    - {problem}")
    if args.out:
        _write(Path(args.out), {"version": 1, "count": len(audited), "failed": len(failed), "items": audited})
        print(f"{args.out} 에 썼습니다")
    if args.hide_failed and failed:
        ids = [str(row.get("id")) for row in failed if not row.get("is_hidden") and row.get("id")]
        hidden = db.hide_reviews(ids) if ids else 0
        print(f"내림 {hidden}건 (대상 {len(ids)}건) — 사유: 품질 게이트 미달")
    return 0


def cmd_reviews_hide(args: argparse.Namespace) -> int:
    """후기·팁을 내린다 — 행은 남기고 is_hidden=true 로 바꾼다(되돌릴 수 있다)."""
    ids = [value.strip() for value in str(args.ids or "").split(",") if value.strip()]
    if not ids:
        print("! --ids 에 후기 id 를 쉼표로 주세요 (reviews-audit 로 확인)", file=sys.stderr)
        return 2
    db = Supabase.from_env()
    if db is None:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다.")
    hidden = db.hide_reviews(ids)
    print(f"내림 {hidden}건 / 요청 {len(ids)}건 · 사유: {args.reason or '(미기재)'}")
    return 0 if hidden else 1


# ── 인자 ────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edu-data", description="교원모아 수집·가공 파이프라인")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("sources", help="등록된 게시판 목록").set_defaults(func=cmd_sources)

    collect = sub.add_parser("collect", help="게시판 수집")
    collect.add_argument("--source", default="all", help="소스 코드(쉼표) 또는 all")
    collect.add_argument("--pages", type=int, default=1)
    collect.add_argument("--limit", type=int, default=0)
    collect.add_argument("--per-source", type=int, default=1, help="최신순 컷에서 소스마다 남길 최소 건수(0 이면 순수 최신순)")
    collect.add_argument("--out", default="")
    collect.add_argument("--no-detail", action="store_true", help="목록만 읽는다(상세·첨부 없이)")
    collect.add_argument("--no-refine", action="store_true")
    collect.add_argument(
        "--include-closed",
        action="store_true",
        help="이미 마감된 글도 수집한다 (기본은 신청 기간이 지난 글을 수집에서 뺀다)",
    )
    collect.add_argument("--today", default=None, help="마감 판단 기준일(KST, YYYY-MM-DD) — 기본은 오늘")
    collect.add_argument(
        "--force",
        action="store_true",
        help="오늘(KST) 이미 수집했어도 한 번 더 받는다 (기본은 하루 한 번만)",
    )
    collect.add_argument(
        "--state",
        default="",
        help="수집 이력 파일 (기본: 첨부 캐시 폴더의 .collect-state.json)",
    )
    collect.add_argument("--attachments", type=int, default=0, help="첨부를 읽을 글 수 (0 이면 첨부 생략)")
    collect.add_argument("--attachment-files", type=int, default=enrich.MAX_FILES)
    collect.add_argument("--attachment-bytes", type=int, default=12_000_000)
    collect.add_argument("--attachment-chars", type=int, default=MAX_ATTACHMENT_CHARS)
    collect.add_argument("--budget", type=float, default=240)
    collect.add_argument("--cache-dir", default="")
    collect.add_argument("--calc-out", default="", help="계산기 기준값(맞춤형복지 배정 점수) 후보를 남길 파일")
    collect.add_argument("--timeout", type=float, default=30)
    collect.set_defaults(func=cmd_collect)

    extract = sub.add_parser("extract", help="첨부 파일 텍스트")
    extract.add_argument("file")
    extract.add_argument("--chars", type=int, default=4_000)
    extract.set_defaults(func=cmd_extract)

    fetch = sub.add_parser("fetch-attachment", help="첨부 URL 내려받아 텍스트")
    fetch.add_argument("url")
    fetch.add_argument("--name", default="")
    fetch.add_argument("--chars", type=int, default=4_000)
    fetch.add_argument("--timeout", type=float, default=30)
    fetch.set_defaults(func=cmd_fetch_attachment)

    enrich_cmd = sub.add_parser("enrich", help="스냅샷에 첨부 본문 채우기")
    enrich_cmd.add_argument("--in", dest="input", required=True)
    enrich_cmd.add_argument("--out", default="")
    enrich_cmd.add_argument("--limit", type=int, default=0)
    enrich_cmd.add_argument("--force", action="store_true")
    enrich_cmd.add_argument("--attachment-files", type=int, default=enrich.MAX_FILES)
    enrich_cmd.add_argument("--attachment-bytes", type=int, default=12_000_000)
    enrich_cmd.add_argument("--attachment-chars", type=int, default=MAX_ATTACHMENT_CHARS)
    enrich_cmd.add_argument("--budget", type=float, default=240)
    enrich_cmd.add_argument("--cache-dir", default="")
    enrich_cmd.set_defaults(func=cmd_enrich)

    pending = sub.add_parser("export-pending", help="가공 대기열 내보내기")
    pending.add_argument("--in", dest="input", default="")
    pending.add_argument("--out", default="pending_refine.json")
    pending.add_argument("--limit", type=int, default=30)
    pending.add_argument("--db", action="store_true", help="DB 의 edu_refine_queue 를 읽는다")
    pending.add_argument("--include-closed", action="store_true")
    pending.set_defaults(func=cmd_export_pending)

    refine_cmd = sub.add_parser("refine", help="규칙 기반 2차 가공")
    refine_cmd.add_argument("--in", dest="input", required=True)
    refine_cmd.add_argument("--out", default="refined.json")
    refine_cmd.add_argument("--flat", action="store_true", help="스냅샷에 바로 합친다")
    refine_cmd.add_argument("--db-rules", action="store_true", help="edu_refine_rules 의 지금 규칙을 읽어 적용한다")
    refine_cmd.set_defaults(func=cmd_refine)

    apply_cmd = sub.add_parser("apply-refined", help="가공 결과 반영")
    apply_cmd.add_argument("--in", dest="input", required=True)
    apply_cmd.add_argument("--dry-run", action="store_true")
    apply_cmd.add_argument("--state", help="수집 상태 파일(.collect-state.json) — 있으면 source_status 를 여기서 동기화한다")
    apply_cmd.add_argument("--no-indexnow", action="store_true", help="반영 뒤 검색 엔진 알림(IndexNow)을 보내지 않는다")
    apply_cmd.add_argument(
        "--no-expire",
        action="store_true",
        help="반영 뒤 마감 지난 글 내림(status=expired)을 하지 않는다",
    )
    apply_cmd.add_argument(
        "--no-retire",
        action="store_true",
        help="반영 뒤 은퇴한 수집 소스의 글 내림(status=retired)을 하지 않는다",
    )
    apply_cmd.add_argument(
        "--no-cancel",
        action="store_true",
        help="반영 뒤 취소·철회된 자료 내림(status=expired)을 하지 않는다",
    )
    apply_cmd.add_argument(
        "--no-reclassify",
        action="store_true",
        help="반영 뒤 공개 글 분야 재판정(classify)을 하지 않는다",
    )
    apply_cmd.add_argument("--today", default=None, help="마감 판단 기준일(KST, YYYY-MM-DD) — 기본은 오늘")
    apply_cmd.set_defaults(func=cmd_apply_refined)

    reclassify_cmd = sub.add_parser("reclassify", help="공개 글 제목으로 분야(classify)를 다시 판정해 다른 것만 고친다")
    reclassify_cmd.add_argument("--dry-run", action="store_true", help="차이만 보고 DB 에 쓰지 않는다")
    reclassify_cmd.set_defaults(func=cmd_reclassify)

    ai_export = sub.add_parser("ai-export", help="AI 2차 가공 대기열 내보내기 (피클용 — MCP refine_next 와 같다)")
    ai_export.add_argument("--out", default="pending_refine.json")
    ai_export.add_argument("--limit", type=int, default=20, help="건수 상한")
    ai_export.add_argument(
        "--budget-chars",
        type=int,
        default=ai_refine.BUDGET_CHARS,
        help="한 묶음에 싣는 원문 글자 수 예산 — 넘게 되면 거기서 멈춘다(최소 1건)",
    )
    ai_export.set_defaults(func=cmd_ai_export)

    ai_apply = sub.add_parser("ai-apply", help="AI 가 쓴 결과 반영·공개 (피클용 — MCP refine_save 와 같다)")
    ai_apply.add_argument("--in", dest="input", required=True)
    ai_apply.add_argument("--report", default="")
    ai_apply.add_argument("--dry-run", action="store_true")
    ai_apply.set_defaults(func=cmd_ai_apply)

    sub.add_parser("mcp", help="MCP 서버(stdio) — Claude 가 AI 2차 가공을 할 때").set_defaults(func=cmd_mcp)

    refill_cmd = sub.add_parser("source-refill", help="옛 한도로 잘린 글의 첨부를 다시 받아 전문으로 채운다(나눠 돈다)")
    refill_cmd.add_argument("--limit", type=int, default=10, help="한 번에 다시 받을 글 수")
    refill_cmd.add_argument("--detail", type=int, default=3, help="본문이 빈 글의 상세를 다시 읽을 건수 (0 이면 생략)")
    refill_cmd.add_argument("--budget", type=float, default=240, help="시간 예산(초) — 넘으면 남은 글은 다음 실행이")
    refill_cmd.add_argument("--cache-dir", default="")
    refill_cmd.add_argument("--dry-run", action="store_true", help="받아서 읽어 보기만 하고 DB 에 쓰지 않는다")
    refill_cmd.set_defaults(func=cmd_source_refill)

    refresh_cmd = sub.add_parser("refresh", help="이미 공개된 글을 게시판에서 다시 읽어 해설·첨부를 새로 만든다")
    refresh_cmd.add_argument("--ids", required=True, help="source:source_id (쉼표로 여러 개) 예: pen_hr:1180537,jje_hr:1437000")
    refresh_cmd.add_argument("--pages", type=int, default=5, help="게시판 몇 쪽까지 뒤질지")
    refresh_cmd.add_argument("--out", default="data/refresh.json")
    refresh_cmd.add_argument("--attachment-files", type=int, default=enrich.MAX_FILES)
    refresh_cmd.add_argument("--attachment-bytes", type=int, default=12_000_000)
    refresh_cmd.add_argument("--attachment-chars", type=int, default=MAX_ATTACHMENT_CHARS)
    refresh_cmd.add_argument("--budget", type=float, default=240)
    refresh_cmd.add_argument("--cache-dir", default="")
    refresh_cmd.add_argument("--timeout", type=float, default=30)
    refresh_cmd.set_defaults(func=cmd_refresh)

    retire_cmd = sub.add_parser("retire-sources", help="수집 목록에서 빠진 소스의 공개 글 내리기(비공개)")
    retire_cmd.add_argument("--dry-run", action="store_true", help="어떤 소스의 몇 건이 내려가는지만 본다")
    retire_cmd.add_argument("--force", action="store_true", help="안전 가드(활성 소스 부족·한 번에 절반 초과)를 넘어 실행한다")
    retire_cmd.add_argument("--reason", default="", help="내린 이유 — 로그에 남긴다")
    retire_cmd.set_defaults(func=cmd_retire_sources)

    indexnow_cmd = sub.add_parser("indexnow", help="새·바뀐 주소를 검색 엔진에 알린다(IndexNow)")
    indexnow_cmd.add_argument("--in", dest="input", required=True, help="공개 글 목록(programs.json·refined.json)")
    indexnow_cmd.add_argument("--site", default="", help="사이트 주소 (기본: SITE_URL·NEXT_PUBLIC_URL)")
    indexnow_cmd.add_argument("--dry-run", action="store_true", help="보낼 주소만 확인한다")
    indexnow_cmd.set_defaults(func=cmd_indexnow)

    calc = sub.add_parser("calc-rules", help="맞춤형복지 계산기 기준값 후보 → DB(004)")
    calc.add_argument("--in", dest="input", required=True, help="collect --calc-out 결과 또는 data/programs.json")
    calc.add_argument("--dry-run", action="store_true")
    calc.set_defaults(func=cmd_calc_rules)

    reviews_cmd = sub.add_parser("reviews", help="교직원 후기·팁 후보 수집 + 1인칭 각색")
    reviews_cmd.add_argument("--topic", default="all", help="주제 코드(쉼표) 또는 all")
    reviews_cmd.add_argument("--limit", type=int, default=3, help="주제당 후기 수")
    reviews_cmd.add_argument("--per-query", type=int, default=10)
    reviews_cmd.add_argument("--programs", default="", help="수집 스냅샷(data/programs.json) — 팁을 공고에 연결")
    reviews_cmd.add_argument("--out", default="data/reviews.json")
    reviews_cmd.set_defaults(func=cmd_reviews)

    rewrite_cmd = sub.add_parser("reviews-rewrite", help="후보 JSON → 규칙 각색 tips JSON")
    rewrite_cmd.add_argument("--in", dest="input", required=True)
    rewrite_cmd.add_argument("--out", default="data/review_tips.json")
    rewrite_cmd.set_defaults(func=cmd_reviews_rewrite)

    reviews_apply = sub.add_parser("reviews-apply", help="후기·팁 DB 반영(003)")
    reviews_apply.add_argument("--in", dest="input", required=True)
    reviews_apply.add_argument("--dry-run", action="store_true")
    reviews_apply.set_defaults(func=cmd_reviews_apply)

    reviews_audit = sub.add_parser("reviews-audit", help="게시된 후기·팁 품질 점검(내릴 것 찾기)")
    reviews_audit.add_argument("--limit", type=int, default=2000)
    reviews_audit.add_argument("--out", default="", help="점검 결과 JSON 경로")
    reviews_audit.add_argument("--hide-failed", action="store_true", help="문제가 있는 행을 바로 내린다(is_hidden=true)")
    reviews_audit.set_defaults(func=cmd_reviews_audit)

    reviews_hide = sub.add_parser("reviews-hide", help="후기·팁 내리기(비공개, 행은 유지)")
    reviews_hide.add_argument("--ids", default="", help="쉼표로 구분한 후기 id")
    reviews_hide.add_argument("--reason", default="", help="내린 이유 — 로그에 남긴다")
    reviews_hide.set_defaults(func=cmd_reviews_hide)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command in (
        "apply-refined", "retire-sources", "reviews-apply", "calc-rules", "reviews-audit", "reviews-hide", "source-refill",
    ):
        try:
            return args.func(args)
        except SupabaseError as error:
            print(f"! {error}", file=sys.stderr)
            return 2
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
