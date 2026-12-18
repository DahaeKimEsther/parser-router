"""rules.py의 작은 확인. 실행: uv run pytest experiments/2026-12-16-jev-table-structure"""

import rules

HTML_MERGED = '<table><tr><th colspan="2">A</th></tr><tr><td>1</td><td>2</td></tr></table>'
MD_TABLE = "| a | b |\n|---|---|\n| 1 |  |\n"


def test_has_table():
    assert rules.has_table(HTML_MERGED) and rules.has_table(MD_TABLE)
    assert not rules.has_table("그냥 글\n\n---\n\n끝")


def test_merged_cells_only_html():
    assert rules.has_merged_cells(HTML_MERGED)
    assert not rules.has_merged_cells(MD_TABLE)  # 마크다운은 병합이 보이지 않는다


def test_multi_row_header():
    two = "<table><thead><tr><th>a</th></tr><tr><th>b</th></tr></thead><tr><td>1</td></tr></table>"
    assert rules.multi_row_header(two)
    assert not rules.multi_row_header(MD_TABLE)


def test_nested_table():
    assert rules.nested_table("<table><tr><td><table><tr><td>x</td></tr></table></td></tr></table>")
    assert not rules.nested_table(HTML_MERGED)


def test_flattened_and_blank():
    assert rules.table_flattened_to_lines("1 2 3\n4 5 6\n7 8 9\n")
    assert not rules.table_flattened_to_lines(MD_TABLE)
    assert rules.blank_cells_in_table(MD_TABLE)
