"""질문 후보와 같은 신호를 규칙으로 계산한다. 비용이 없다. 표·병합 칸 정규식은 실험 당시 값을 고정한 frozen.py의 것을 쓴다.

HTML 표는 정확히 셀 수 있고, 마크다운 표는 병합·header 행 수가 글에 드러나지 않아 근사만 가능하다.
근사인 규칙은 함수 설명에 적는다.
"""

import re

from frozen import _MERGED_CELL, _TABLE

_MD_ROW = re.compile(r"^\s*\|.*\|\s*$")
_MD_SEPARATOR = re.compile(r"^\s*\|?(?:\s*:?-+:?\s*\|)+(?:\s*:?-+:?)?\s*$")
_NUMBER = re.compile(r"[-+(]?\d[\d,]*\.?\d*%?\)?")


def has_table(markdown: str) -> bool:
    """frozen.py의 _TABLE과 같다(실험 당시 decider.py의 표 정규식. HTML <table> 또는 마크다운 구분 줄)."""
    return bool(_TABLE.search(markdown))


def has_merged_cells(markdown: str) -> bool:
    """frozen.py의 _MERGED_CELL과 같다(실험 당시 decider.py의 값). HTML의 rowspan/colspan >= 2만 잡고 마크다운 표의 병합은 못 본다."""
    return bool(_MERGED_CELL.search(markdown))



def multi_row_header(markdown: str) -> bool:
    """HTML: <thead>에 <tr>이 둘 이상이거나, 표 맨 앞 두 행이 모두 <th>뿐이면 참.
    마크다운 표는 header가 항상 한 줄이라 거짓이다(근사)."""
    for table in re.findall(r"<table\b.*?</table>", markdown, re.IGNORECASE | re.DOTALL):
        head = re.search(r"<thead\b.*?</thead>", table, re.IGNORECASE | re.DOTALL)
        if head and len(re.findall(r"<tr\b", head.group(0), re.IGNORECASE)) >= 2:
            return True
        rows = re.findall(r"<tr\b.*?</tr>", table, re.IGNORECASE | re.DOTALL)
        if len(rows) >= 2 and all(
            re.search(r"<th\b", row, re.IGNORECASE) and not re.search(r"<td\b", row, re.IGNORECASE) for row in rows[:2]
        ):
            return True
    return False


def nested_table(markdown: str) -> bool:
    """<table>이 열린 채로 또 <table>이 나오면 참(HTML 태그 깊이)."""
    depth = 0
    for match in re.finditer(r"</?table\b", markdown, re.IGNORECASE):
        if match.group(0).startswith("</"):
            depth = max(depth - 1, 0)
        else:
            depth += 1
            if depth >= 2:
                return True
    return False


def table_flattened_to_lines(markdown: str) -> bool:
    """표가 없는데, 숫자가 셋 이상 든 줄이 연달아 셋 이상이면 참. 약한 근사라 틀리는 경우가 많다."""
    if has_table(markdown):
        return False
    run = 0
    for line in markdown.splitlines():
        if len(_NUMBER.findall(line)) >= 3:
            run += 1
            if run >= 3:
                return True
        else:
            run = 0
    return False


def blank_cells_in_table(markdown: str) -> bool:
    """마크다운 표의 데이터 행(구분 줄 제외)에 빈 칸이 있거나, HTML 표에 빈 <td>가 있으면 참(근사)."""
    if re.search(r"<t[dh]\b[^>]*>\s*</t[dh]>", markdown, re.IGNORECASE):
        return True
    for line in markdown.splitlines():
        if _MD_ROW.match(line) and not _MD_SEPARATOR.match(line):
            cells = line.strip().strip("|").split("|")
            if any(not cell.strip() for cell in cells) and any(cell.strip() for cell in cells):
                return True
    return False


def many_icons(markdown: str) -> bool:
    """`<figure>` 블록이 5개 이상이면 참."""
    return len(re.findall(r"<figure\b", markdown, re.IGNORECASE)) >= 5


RULES = {
    "many_icons": many_icons,
    "has_table": has_table,
    "has_merged_cells": has_merged_cells,
    "multi_row_header": multi_row_header,
    "nested_table": nested_table,
    "table_flattened_to_lines": table_flattened_to_lines,
    "blank_cells_in_table": blank_cells_in_table,
}
