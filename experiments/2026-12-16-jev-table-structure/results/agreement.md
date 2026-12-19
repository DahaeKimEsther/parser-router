# 규칙 값과 Jev 일치율 (20쪽)

## 규칙이 참인 쪽 수

| 질문 | r-1-mini | r-1 |
|---|---|---|
| has_table | 8 | 10 |
| has_merged_cells | 6 | 6 |
| multi_row_header | 5 | 5 |
| nested_table | 0 | 0 |
| table_flattened_to_lines | 0 | 0 |
| blank_cells_in_table | 6 | 7 |
| many_icons | 6 | 5 |

## Jev와 규칙의 일치

| 모드 | 모델 | 질문 | 비교한 쪽 | 일치 | 규칙만 참 | Jev만 참 | 일치율 |
|---|---|---|---|---|---|---|---|
| text+image | r-1-mini | has_table | 20 | 20 | 0 | 0 | 100% |
| text+image | r-1-mini | has_merged_cells | 20 | 20 | 0 | 0 | 100% |
| text+image | r-1-mini | multi_row_header | 20 | 19 | 1 | 0 | 95% |
| text+image | r-1-mini | nested_table | 20 | 20 | 0 | 0 | 100% |
| text+image | r-1-mini | table_flattened_to_lines | 20 | 19 | 0 | 1 | 95% |
| text+image | r-1-mini | blank_cells_in_table | 20 | 17 | 3 | 0 | 85% |
| text+image | r-1-mini | many_icons | 20 | 19 | 0 | 1 | 95% |
| text+image | r-1 | has_table | 5 | 5 | 0 | 0 | 100% |
| text+image | r-1 | has_merged_cells | 5 | 5 | 0 | 0 | 100% |
| text+image | r-1 | multi_row_header | 5 | 4 | 1 | 0 | 80% |
| text+image | r-1 | nested_table | 5 | 5 | 0 | 0 | 100% |
| text+image | r-1 | table_flattened_to_lines | 5 | 5 | 0 | 0 | 100% |
| text+image | r-1 | blank_cells_in_table | 5 | 4 | 1 | 0 | 80% |
