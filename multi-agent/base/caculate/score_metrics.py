import json
import jsonlines
import requests
from typing import Dict, Any, Iterable, Optional, Tuple, Set

SCORE_AGENT_URL = "http://<your-score-agent-url>/score"  # Replace with your actual address


def iter_jsonl(path: str) -> Iterable[Dict[str, Any]]:
    """Read a JSONL file line by line and return dict objects. Automatically skips empty/invalid lines."""
    with jsonlines.open(path, "r") as reader:
        for obj in reader:
            if isinstance(obj, dict):
                yield obj


def build_final_json_from_record(record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Construct final_json from a single JSONL record:
      - Code before refactoring
      - Code after refactoring
    Supports two common structures:
      1) {"Input":{"sources":[{"Code before refactoring":...}]}, "Output":{"Code after refactoring":...}}
      2) {"Code before refactoring":..., "Code after refactoring":...}
    """
    # Structure 2: already a flat structure
    if "Code before refactoring" in record and "Code after refactoring" in record:
        before = record.get("Code before refactoring")
        after = record.get("Code after refactoring")
        if before is None or after is None:
            return None
        return {
            "Code before refactoring": before,
            "Code after refactoring": after,
        }

    # Structure 1: your refactor_prompt structure
    inp = record.get("Input", {})
    out = record.get("Output", {})

    sources = inp.get("sources", [])
    if not isinstance(sources, list) or len(sources) == 0 or not isinstance(sources[0], dict):
        return None

    before = sources[0].get("Code before refactoring")
    after = out.get("Code after refactoring")

    if before is None or after is None:
        return None

    return {
        "Code before refactoring": before,
        "Code after refactoring": after,
    }


def save_to_jsonl(output_file_path: str, data: Dict[str, Any]) -> None:
    """Append one JSON object to a JSONL file."""
    with jsonlines.open(output_file_path, "a") as writer:
        writer.write(data)


def score_and_save_from_jsonl(
    input_jsonl_path: str,
    output_jsonl_path: str,
    score_agent_url: str = SCORE_AGENT_URL,
    timeout: int = 60,
) -> None:
    """
    Read the specified JSONL file line by line -> construct final_json -> call the score agent ->
    merge Metric Changes -> save to a new JSONL file.
    """
    for idx, record in enumerate(iter_jsonl(input_jsonl_path), start=1):
        final_json = build_final_json_from_record(record)
        if final_json is None:
            save_to_jsonl(output_jsonl_path, {
                "error": "Cannot build final_json from record",
                "index": idx,
                "raw_record_keys": list(record.keys()),
            })
            continue

        # Call the scoring service
        try:
            resp = requests.post(score_agent_url, json=final_json, timeout=timeout)
            resp.raise_for_status()
            score_data = resp.json()
        except Exception as e:
            save_to_jsonl(output_jsonl_path, {
                **final_json,
                "Metric Changes": None,
                "error": f"Score agent failed: {str(e)}",
                "index": idx,
            })
            continue

        # Merge and save (your original logic: final_json.update({"Metric Changes": score_data}))
        final_json["Metric Changes"] = score_data
        final_json["index"] = idx  # Optional: useful for traceability
        save_to_jsonl(output_jsonl_path, final_json)


def _normalize_detected(v: Any) -> Optional[int]:
    """
    Normalize detected to 1/0 (True/False). Return None if it cannot be parsed.
    Compatible with: "True"/"False", True/False, "true"/"false", 1/0
    """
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


def extract_detected_from_gt(record: Dict[str, Any]) -> Optional[int]:
    """
    Ground-truth file structure (the first type you provided):
      - It may be {"output": "<json string>"} or {"output": {"detected": "..."}}
      - It may also be {"Output": {...}} / {"output": {...}} (inconsistent capitalization)
    """
    # 1) First look for output / Output
    out = record.get("output", None)
    if out is None:
        out = record.get("Output", None)

    # 2) If output is a string (containing a JSON string), parse it with json.loads first
    if isinstance(out, str):
        try:
            out_obj = json.loads(out)
        except Exception:
            return None
        return _normalize_detected(out_obj.get("detected"))

    # 3) If output itself is already a dict
    if isinstance(out, dict):
        return _normalize_detected(out.get("detected"))

    # 4) Compatibility fallback: detected exists directly at the top level
    if "detected" in record:
        return _normalize_detected(record.get("detected"))

    return None


def extract_detected_from_pred(record: dict):
    """
    Automatically unwrap multiple nested Output layers until the detected field is found.
    Compatible structures:
      {"detected": "..."}
      {"Output": {"detected": "..."}}
      {"Output": {"Output": {"detected": "..."} } }
    """

    current = record

    # Unwrap at most 5 levels downward to avoid infinite loops
    for _ in range(5):
        if not isinstance(current, dict):
            return None

        # Return as soon as detected is found
        if "detected" in current:
            return _normalize_detected(current["detected"])

        # If Output exists, continue downward
        if "Output" in current:
            current = current["Output"]
            continue

        # Also support lowercase output
        if "output" in current:
            current = current["output"]
            continue

        # Stop if nothing is found
        break

    return None


def safe_div(a: float, b: float) -> float:
    return a / b if b != 0 else 0.0


def compute_metrics(tp: int, fp: int, fn: int, tn: int) -> Dict[str, float]:
    precision = safe_div(tp, tp + fp)
    recall    = safe_div(tp, tp + fn)
    f1        = safe_div(2 * precision * recall, precision + recall) if (precision + recall) != 0 else 0.0
    accuracy  = safe_div(tp + tn, tp + fp + fn + tn)
    return {
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "accuracy": round(accuracy, 6),
    }


def eval_detected_from_jsonl_skip_gt_lines(
    gt_jsonl_path: str,
    pred_jsonl_path: str,
    drop_gt_lines: Set[int],
    strict_len_check: bool = True,
) -> Tuple[Dict[str, float], Dict[str, Any]]:
    """
    Evaluate line by line after alignment: remove the specified lines from gt, then align with pred line by line.
    Additionally returns:
      - tp_lines: aligned line numbers (1-based) for TP
      - fp_lines: aligned line numbers (1-based) for FP
    """
    # Read and filter gt, while recording the mapping from filtered index -> original gt line number
    # (optional but very useful)
    gt_rows = []
    gt_aligned_to_raw_line = []  # index i (0-based) -> raw gt line_no (1-based)
    dropped = 0
    with jsonlines.open(gt_jsonl_path, "r") as r_gt:
        for raw_line_no, row in enumerate(r_gt, start=1):
            if raw_line_no in drop_gt_lines:
                dropped += 1
                continue
            gt_rows.append(row)
            gt_aligned_to_raw_line.append(raw_line_no)

    # Read pred
    with jsonlines.open(pred_jsonl_path, "r") as r_pr:
        pr_rows = list(r_pr)

    if strict_len_check and len(gt_rows) != len(pr_rows):
        raise ValueError(
            f"Line count mismatch after dropping gt lines: "
            f"gt={len(gt_rows)} (dropped={dropped}), pred={len(pr_rows)}"
        )

    n = min(len(gt_rows), len(pr_rows))
    tp = fp = fn = tn = 0
    skipped = 0

    tp_lines = []  # aligned line numbers (1-based)
    fp_lines = []  # aligned line numbers (1-based)

    # If you also want to output original gt line numbers / original pred line numbers,
    # you can record them as well
    tp_raw_gt_lines = []
    fp_raw_gt_lines = []

    for i in range(n):
        gt = extract_detected_from_gt(gt_rows[i])
        pr = extract_detected_from_pred(pr_rows[i])

        if gt is None or pr is None:
            skipped += 1
            continue

        aligned_line_no = i + 1  # filtered and aligned line number (1-based)
        raw_gt_line_no = gt_aligned_to_raw_line[i]  # original gt line number (1-based)

        if gt == 1 and pr == 1:
            tp += 1
            tp_lines.append(aligned_line_no)
            tp_raw_gt_lines.append(raw_gt_line_no)
        elif gt == 0 and pr == 1:
            fp += 1
            fp_lines.append(aligned_line_no)
            fp_raw_gt_lines.append(raw_gt_line_no)
        elif gt == 1 and pr == 0:
            fn += 1
        elif gt == 0 and pr == 0:
            tn += 1

    metrics = compute_metrics(tp, fp, fn, tn)
    counts = {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "skipped": skipped,
        "evaluated": tp + fp + fn + tn,
        "gt_dropped_lines": dropped,

        # Required: TP/FP line number arrays (aligned line numbers)
        "tp_lines": tp_lines,
        "fp_lines": fp_lines,

        # Optional: original gt line number arrays (more useful for tracing back to the source file)
        "tp_raw_gt_lines": tp_raw_gt_lines,
        "fp_raw_gt_lines": fp_raw_gt_lines,
    }
    return metrics, counts


DROP_LINES_GT = {}  # 1-based

metrics, counts = eval_detected_from_jsonl_skip_gt_lines(
    gt_jsonl_path="crud.jsonl",
    pred_jsonl_path="detect_crud_generate_Qwen_FF.jsonl",
    drop_gt_lines=DROP_LINES_GT,
    strict_len_check=True
)
print("Counts:", counts)
print("Metrics:", metrics)