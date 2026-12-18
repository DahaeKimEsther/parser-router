"""Jev에 보낼 표 구조 질문 후보. 형식은 src/parser_router/jev.py의 noul 질문과 같다.

각 후보: instructions·criteria(영어, Jev에 보내는 글), why(왜 이 질문인지 한 줄, 한국어),
rule_tier(규칙으로 얼마나 되는가: easy=규칙으로 충분, hard=규칙으로 어렵다, 아래 ANALYSIS.md 참고).
"""

from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Question:
    id: str
    instructions: str
    true: str
    false: str
    why: str
    rule_tier: str  # "easy" | "hard"

    def payload(self) -> dict:
        return {
            "type": "noul",
            "instructions": self.instructions,
            "criteria": {"true": self.true, "false": self.false},
        }

    def digest(self) -> str:
        """질문 내용이 바뀌면 달라지는 값. 저장본이 낡았는지 보는 데 쓴다."""
        return sha256(repr(self.payload()).encode()).hexdigest()[:8]


QUESTIONS = (
    Question(
        "has_table",
        "Does this page contain at least one table, meaning data arranged in rows and columns?",
        "A grid of rows and columns, with or without visible borders, such as a financial statement or a schedule.",
        "Only running text, bullet lists, headings, figures or key-value lines without a row-and-column grid.",
        "표가 아예 없으면 표 규칙을 볼 필요가 없다. 기준선 질문이라 규칙(HTML 태그, 마크다운 구분 줄)과 가장 잘 맞아야 한다.",
        "easy",
    ),
    Question(
        "has_merged_cells",
        "Does any table on this page have a cell that spans more than one row or more than one column?",
        "At least one cell is merged across two or more rows or columns, such as a group label above several column headings.",
        "Every cell in every table occupies exactly one row and one column, or there is no table.",
        "병합 칸은 지금 규칙이 r-1로 보내는 기준(complex_table)이다. 마크다운 표에서는 병합이 보이지 않아 규칙이 놓치는지 본다.",
        "hard",
    ),
    Question(
        "multi_row_header",
        "Does any table on this page have a header made of two or more stacked rows?",
        "The column headings take two or more rows, for example a group heading over several sub-headings.",
        "Each table has a single header row, no header row, or there is no table.",
        "header 행 수는 마크다운 표(구분 줄 위 한 줄만 header)로는 항상 1로 보여 규칙이 구분하지 못한다. 병합 칸과 따로 묻는다.",
        "hard",
    ),
    Question(
        "nested_table",
        "Is there a table placed inside a cell of another table?",
        "A cell of a table contains a smaller table with its own rows and columns.",
        "No table contains another table, or there is no table.",
        "중첩 표는 드물고 HTML 태그 깊이로 셀 수 있다. 드문 경우를 Jev가 놓치거나 지어내지 않는지 보는 질문이다.",
        "easy",
    ),
    Question(
        "table_flattened_to_lines",
        "Is there tabular data on this page that is written as plain lines of text instead of a structured table?",
        "Values that belong to rows and columns appear as separate lines or space-separated text, so the table structure is lost.",
        "All tabular data is in a structured table, or the page has no tabular data.",
        "파서가 표를 일반 줄로 풀어 버린 쪽은 표 규칙에 걸리지 않아 mini로 남는다. 글만 보고 알아낼 수 있는지가 쟁점이다(쪽 이미지가 있으면 더 쉬울 것이라는 가설).",
        "hard",
    ),
    Question(
        "blank_cells_in_table",
        "Does any table on this page have empty cells that look like part of a merged cell or a grouped label?",
        "Some cells are empty where a label or value from a neighbouring cell seems to apply, such as a blank row label under a group name.",
        "Empty cells, if any, are genuinely missing values, or there is no table.",
        "마크다운 표에서 병합 칸은 빈 칸이나 반복된 글로 나타난다. has_merged_cells를 글에서 간접으로 잡는 신호가 되는지 본다.",
        "hard",
    ),
    Question(
        "designed_layout",
        "Is this page a visually designed layout, such as an infographic, dashboard or brochure page, instead of a plain flowing document?",
        "Text sits in coloured panels, callout boxes, icon-labelled blocks, sidebars or several differently styled blocks that mix text with graphics.",
        "Plain flowing text, simple headings, reference lists or conventional tables in an ordinary document layout.",
        "라운드 0(dev 관찰): r-1이 크게 이긴 쪽 상위에 인포그래픽·컬러 패널 쪽이 많았다. mini가 이런 쪽을 figure 하나로 뭉갠다.",
        "none",
    ),
    Question(
        "handwritten_text",
        "Is a significant part of the text on this page handwritten?",
        "Handwriting or handwritten annotations make up a large share of the text.",
        "All or nearly all text is typeset or printed.",
        "라운드 0: 손글씨 쪽에서 mini가 글자를 잘못 읽고 r-1이 크게 이겼다.",
        "none",
    ),
    Question(
        "text_missing_in_page_text",
        "Does the page image show readable text that is missing from, or garbled in, the page text?",
        "A noticeable amount of visible text, such as panel text, labels or captions, does not appear in the page text or is misspelled there.",
        "The page text contains essentially all the visible text, spelled correctly.",
        "라운드 0: mini가 글 상자를 놓치는 쪽에서 r-1이 이겼다. 글과 이미지를 같이 볼 때만 답할 수 있는 질문이다.",
        "none",
    ),
    Question(
        "many_icons",
        "Does the page contain five or more separate icons, logos or small pictures?",
        "Five or more distinct small graphics such as icons, logos, badges or thumbnails are scattered on the page.",
        "Fewer than five small graphics, or only text and tables.",
        "라운드 0: 이득이 큰 쪽은 아이콘 figure가 많았다. 개수는 글의 `<figure>` 개수로 규칙도 쉽게 센다.",
        "easy",
    ),
)

BY_ID = {question.id: question for question in QUESTIONS}
