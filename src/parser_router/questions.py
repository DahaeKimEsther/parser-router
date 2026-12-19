"""Jev에 보내는 noul 질문. 질문 목록은 `experiments/2026-12-16-jev-table-structure/questions.py`에서 골라 옮겼다.

instructions·true·false는 Jev에 그대로 보내는 영어 글이다. 모든 질문은 글(쪽 본문, 그림 설명)만 보고 답한다.
"""

from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Question:
    id: str
    instructions: str
    true: str
    false: str

    def payload(self) -> dict:
        return {
            "type": "noul",
            "instructions": self.instructions,
            "criteria": {"true": self.true, "false": self.false},
        }

    def digest(self) -> str:
        """질문 내용이 바뀌면 달라지는 값. 저장본이 낡았는지 보는 데 쓴다."""
        return sha256(repr(self.payload()).encode()).hexdigest()[:8]


HAS_CHART = Question(
    "has_chart",
    "Is at least one figure on this page a chart or graph that plots data values?",
    "A bar, line, pie, scatter or similar chart that presents numeric data",
    "Only photos, logos, icons, illustrations, maps or diagrams without plotted data",
)

QUESTIONS = (
    Question(
        "has_table",
        "Does this page contain at least one table, meaning data arranged in rows and columns?",
        "A grid of rows and columns, with or without visible borders, such as a financial statement or a schedule.",
        "Only running text, bullet lists, headings, figures or key-value lines without a row-and-column grid.",
    ),
    Question(
        "has_merged_cells",
        "Does any table on this page have a cell that spans more than one row or more than one column?",
        "At least one cell is merged across two or more rows or columns, such as a group label above several column headings.",
        "Every cell in every table occupies exactly one row and one column, or there is no table.",
    ),
    Question(
        "multi_row_header",
        "Does any table on this page have a header made of two or more stacked rows?",
        "The column headings take two or more rows, for example a group heading over several sub-headings.",
        "Each table has a single header row, no header row, or there is no table.",
    ),
    Question(
        "blank_cells_in_table",
        "Does any table on this page have empty cells that look like part of a merged cell or a grouped label?",
        "Some cells are empty where a label or value from a neighbouring cell seems to apply, such as a blank row label under a group name.",
        "Empty cells, if any, are genuinely missing values, or there is no table.",
    ),
    Question(
        "nested_table",
        "Is there a table placed inside a cell of another table?",
        "A cell of a table contains a smaller table with its own rows and columns.",
        "No table contains another table, or there is no table.",
    ),
    Question(
        "table_flattened_to_lines",
        "Is there tabular data on this page that is written as plain lines of text instead of a structured table?",
        "Values that belong to rows and columns appear as separate lines or space-separated text, so the table structure is lost.",
        "All tabular data is in a structured table, or the page has no tabular data.",
    ),
    Question(
        "designed_layout",
        "Is this page a visually designed layout, such as an infographic, dashboard or brochure page, instead of a plain flowing document?",
        "Text sits in coloured panels, callout boxes, icon-labelled blocks, sidebars or several differently styled blocks that mix text with graphics.",
        "Plain flowing text, simple headings, reference lists or conventional tables in an ordinary document layout.",
    ),
    Question(
        "handwritten_text",
        "Is a significant part of the text on this page handwritten?",
        "Handwriting or handwritten annotations make up a large share of the text.",
        "All or nearly all text is typeset or printed.",
    ),
    HAS_CHART,
)

BY_ID = {question.id: question for question in QUESTIONS}
