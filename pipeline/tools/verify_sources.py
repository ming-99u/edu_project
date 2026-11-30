"""등록된 게시판이 실제로 살아 있는지 확인한다 (목록 → 상세 → 첨부 다운로드 → 텍스트 추출).

    python tools/verify_sources.py              # 전부
    python tools/verify_sources.py cbe_welfare  # 하나

CI 에서는 돌리지 않는다 — 교육청 사이트가 잠깐 느려지면 빌드가 빨개진다.
수집 소스를 추가·변경할 때 손으로 돌려 결과 표를 PR 설명에 붙인다.
"""

from __future__ import annotations

import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from edu_data import attachments, enrich  # noqa: E402
from edu_data.sources import SOURCES, adapter  # noqa: E402


def verify(code: str) -> tuple[bool, str]:
    board = adapter(code, timeout=25)
    started = time.monotonic()
    try:
        entries = board.entries(1)
        if not entries:
            return False, "목록 0건"
        detail = board.detail(entries[0].ntt_sn)
        program = board.to_program(entries[0], detail)
    except Exception as error:  # noqa: BLE001 - 표에 실패 이유를 남긴다
        return False, f"{type(error).__name__}: {error}"

    note = f"{len(entries)}건 · {program.category} · {program.posted_at or '-'} · 첨부 {len(program.attachments)}"
    if program.attachments:
        first = dict(program.attachments[0])
        stat = enrich.enrich([program], config=enrich.AttachConfig(max_files=1, timeout=25), limit=1)
        meta = program.attachment_meta[0] if program.attachment_meta else {}
        if meta.get("chars"):
            note += f" · {meta.get('kind')} {meta['chars']:,}자 ({(meta.get('name') or first.get('name'))[:28]})"
        else:
            note += f" · 첨부 실패: {meta.get('warning', stat.warnings[:1])}"
    elapsed = time.monotonic() - started
    return True, f"{note} · {elapsed:.1f}s"


def main(argv: list[str]) -> int:
    codes = argv[1:] or list(SOURCES)
    failed = 0
    for code in codes:
        if code not in SOURCES:
            print(f"{code:14} ✗ 모르는 소스")
            failed += 1
            continue
        source = SOURCES[code]
        ok, note = verify(code)
        print(f"{code:14} {'✓' if ok else '✗'} {source.region:2} {source.label}")
        print(f"{'':14}   {note}")
        failed += 0 if ok else 1
    print(f"\n{len(codes) - failed}/{len(codes)} 성공")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
