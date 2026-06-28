import jsonlines
from typing import Any, Optional, Dict, List

def _normalize_detected(v: Any) -> Optional[int]:
    if v is None:
        return None
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        return 1 if int(v) != 0 else 0
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "t", "yes", "y", "1"):
            return 1
        if s in ("false", "f", "no", "n", "0"):
            return 0
    return None

def extract_detected(record: Dict[str, Any]) -> Optional[int]:
    current = record
    for _ in range(6):
        if not isinstance(current, dict):
            return None
        if "detected" in current:
            return _normalize_detected(current["detected"])
        if "Output" in current:
            current = current["Output"]
            continue
        if "output" in current:
            current = current["output"]
            continue
        break
    return None


def analyze_after_file(
    after_path: str,
    original_line_list: List[int],
):
    """
    after_path：重构后再检测的jsonl文件
    original_line_list：对应的原始行号列表（tp_lines 或 fp_lines）
    """

    reduced_lines = []      # True -> False
    remaining_true_lines = []  # 仍为 True
    skipped = 0

    with jsonlines.open(after_path, "r") as reader:
        for idx, obj in enumerate(reader):
            if idx >= len(original_line_list):
                break

            raw_line_no = original_line_list[idx]
            d = extract_detected(obj)

            if d is None:
                skipped += 1
                continue

            if d == 0:
                reduced_lines.append(raw_line_no)
            else:
                remaining_true_lines.append(raw_line_no)

    total = len(original_line_list)
    reduced_count = len(reduced_lines)

    return {
        "total": total,
        "reduced_count": reduced_count,
        "reduced_rate": reduced_count / total if total else 0.0,
        "reduced_lines": reduced_lines,
        "remaining_true_lines": remaining_true_lines,
        "skipped": skipped,
    }


tp_lines = []
fp_lines = []
print(len(tp_lines))
tp_result = analyze_after_file(
    after_path="refactor_crud_generate_Qwen_FF_Policy_TP.jsonl",
    original_line_list=tp_lines
)

fp_result = analyze_after_file(
    after_path="refactor_crud_generate_Qwen_FF_Policy_FP.jsonl",
    original_line_list=fp_lines
)



print("===== TP subset =====")
print("TP reduced count:", tp_result["reduced_count"])
print("TP reduced rate:", tp_result["reduced_rate"])
print("TP reduced lines:", tp_result["reduced_lines"])
print("TP still True lines:", tp_result["remaining_true_lines"])

print("\n===== FP subset =====")
print("FP reduced count:", fp_result["reduced_count"])
print("FP reduced rate:", fp_result["reduced_rate"])
print("FP reduced lines:", fp_result["reduced_lines"][:20])
print("FP still True lines:", fp_result["remaining_true_lines"][:20])

