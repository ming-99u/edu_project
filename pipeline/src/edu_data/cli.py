"""수집·첨부 추출·2차 가공 CLI.

  python -m edu_data sources                                  # 등록된 게시판 보기
  python -m edu_data collect --source cbe_welfare --pages 1 --attachments 3 --out ../web/data/programs.json
  python -m edu_data collect --source all --pages 1 --limit 30 --out ../web/data/programs.json
  python -m edu_data enrich --in ../web/data/programs.json --out ../web/data/programs.json --limit 10
  python -m edu_data extract downloads/지침.hwpx              # 첨부 텍스트 확인
  python -m edu_data fetch-attachment <url> --name 지침.hwpx   # 받아서 텍스트까지

  2차 가공(대기열 → 가공 → 반영):
  python -m edu_data export-pending --in ../web/data/programs.json --limit 20 --out pending_refine.json
  python -m edu_data refine --in pending_refine.json --out refined.json
  python -m edu_data apply-refined --in refined.json            # SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 필요
  python -m edu_data apply-refined --in refined.json --dry-run   # 키 없이 payload 확인

  스냅샷에 바로 해설까지 넣기(웹이 읽는 파일):
  python -m edu_data refine --in ../web/data/programs.json --out ../web/data/programs.json --flat

환경변수: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY (2차 가공 반영에만 쓴다).
수집은 인증키가 필요 없다 — 공개 게시판만 읽는다.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import attachments, enrich, pipeline, quality, refine
from .sources import SOURCES, adapter, list_sources
from .supabase import Supabase, SupabaseError


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _progress(program, meta) -> None:
    if meta.get("chars"):
        print(f"  · {program.source_id} {str(meta.get('name', ''))[:40]} → {meta.get('method')} {meta['chars']:,}자", flush=True)
    else:
        print(f"  ! {program.source_id} {str(meta.get('name', ''))[:40]} → {str(meta.get('warning', '실패'))[:80]}", flush=True)


def _attach_config(args: argparse.Namespace) -> enrich.AttachConfig:
    return enrich.AttachConfig(
        max_files=args.attachment_files,
        max_file_bytes=args.attachment_bytes,
        max_chars=args.attachment_chars,
        budget_seconds=args.budget,
        cache_dir=Path(args.cache_dir) if getattr(args, "cache_dir", None) else None,
    )


# ── sources ─────────────────────────────────────────────────
def cmd_sources(_args: argparse.Namespace) -> int:
    for source in list_sources():
        print(f"{source.code:14} {source.region:2} {source.label}")
        print(f"{'':14} {source.base_url}{source.list_path}?bbsId={source.bbs_id}&mi={source.mi}")
    return 0


# ── 수집 ────────────────────────────────────────────────────
def cmd_collect(args: argparse.Namespace) -> int:
    codes = list(SOURCES) if args.source in ("all", "전체") else [code.strip() for code in args.source.split(",") if code.strip()]
    programs = []
    for code in codes:
        board = adapter(code, timeout=args.timeout)
        print(f"[{code}] {board.source.label}", flush=True)
        try:
            collected = board.collect(pages=args.pages, limit=args.limit, with_detail=not args.no_detail)
        except Exception as error:  # noqa: BLE001 - 한 게시판이 죽어도 나머지는 수집한다
            print(f"  ! 수집 실패: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
            continue
        print(f"  → {len(collected)}건", flush=True)
        programs.extend(collected)

    # 남길 글을 먼저 정하고 첨부를 받는다.
    # (예전에는 수집 직후 앞쪽 12건에서 첨부를 받은 뒤 정렬·절단해서, 버려질 글에 첨부 비용을 쓰고
    #  실제로 저장되는 글은 본문 없이 남았다 — 2026-12-01 실측 6/20건)
    programs.sort(key=lambda p: (p.posted_at or "", p.views), reverse=True)
    if args.limit:
        programs = programs[: args.limit]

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
        row = pipeline.program_to_row(program, guide=guide)
        text = row.get("attachment_text") or ""
        if args.store_chars and len(text) > args.store_chars:
            row["attachment_text"] = text[: args.store_chars].rstrip() + "…"
        rows.append(row)

    if args.out:
        _write(Path(args.out), rows)
        print(f"{len(rows)}건 → {args.out}", flush=True)
    else:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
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
    refined = pipeline.refine_items(rows)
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
    db = None if args.dry_run else Supabase.from_env()
    if db is None and not args.dry_run:
        raise SupabaseError("SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY 가 없습니다. --dry-run 으로 payload 만 확인할 수 있습니다.")
    counts = pipeline.apply_refined(rows, db, dry_run=args.dry_run)
    print(" ".join(f"{key}={value}" for key, value in counts.items()))
    if counts.get("rejected"):
        # 공개하지 않은 글은 이유를 남긴다 — 조용히 사라지면 왜 안 올라갔는지 알 수 없다
        for row in rows:
            if quality.publishable(row.get("guide")):
                continue
            name = str(row.get("name") or row.get("id") or "")[:40]
            print(f"  · 보류 {name} — {quality.pending_reason(row.get('guide'))}")
    return 0 if counts["errors"] == 0 else 1


# ── 인자 ────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edu-data", description="교원모아 수집·가공 파이프라인")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("sources", help="등록된 게시판 목록").set_defaults(func=cmd_sources)

    collect = sub.add_parser("collect", help="게시판 수집")
    collect.add_argument("--source", default="all", help="소스 코드(쉼표) 또는 all")
    collect.add_argument("--pages", type=int, default=1)
    collect.add_argument("--limit", type=int, default=0)
    collect.add_argument("--out", default="")
    collect.add_argument("--no-detail", action="store_true", help="목록만 읽는다(상세·첨부 없이)")
    collect.add_argument("--no-refine", action="store_true")
    collect.add_argument("--attachments", type=int, default=0, help="첨부를 읽을 글 수 (0 이면 첨부 생략)")
    collect.add_argument("--attachment-files", type=int, default=2)
    collect.add_argument("--attachment-bytes", type=int, default=12_000_000)
    collect.add_argument("--attachment-chars", type=int, default=8_000)
    collect.add_argument("--budget", type=float, default=240)
    collect.add_argument("--cache-dir", default="")
    collect.add_argument("--store-chars", type=int, default=1_500)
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
    enrich_cmd.add_argument("--attachment-files", type=int, default=2)
    enrich_cmd.add_argument("--attachment-bytes", type=int, default=12_000_000)
    enrich_cmd.add_argument("--attachment-chars", type=int, default=8_000)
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
    refine_cmd.set_defaults(func=cmd_refine)

    apply_cmd = sub.add_parser("apply-refined", help="가공 결과 반영")
    apply_cmd.add_argument("--in", dest="input", required=True)
    apply_cmd.add_argument("--dry-run", action="store_true")
    apply_cmd.set_defaults(func=cmd_apply_refined)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "apply-refined":
        try:
            return args.func(args)
        except SupabaseError as error:
            print(f"! {error}", file=sys.stderr)
            return 2
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
