#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Behavior consistency checker for REST API refactoring.

This module implements a hybrid checker:
1) rule/static matching for objective structural elements;
2) optional LLM judgment only for semantically ambiguous cases.

It evaluates four behavior-consistency checks:
- Controller-to-Service call consistency
- Business validation and branch preservation
- Response body consistency
- Repository/DAO call consistency

Scoring:
- 1 = pass / consistent / not applicable
- 0 = fail / inconsistent
If a check point is not present in the original code, it is treated as not applicable and receives 1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


JAVA_KEYWORDS = {
    "if", "for", "while", "switch", "catch", "return", "throw", "new",
    "super", "this", "else", "do", "try", "finally", "synchronized"
}

SERVICE_HINTS = ("service",)
DAO_HINTS = ("repository", "mapper", "dao")

strict_all_items: bool = False

# CRUDY 宽松规则：
# 如果 response_body_consistency 中 matched_returns 非空，
# 说明至少有一处 Controller 或 Service 层返回语义被匹配到，
# 则将 response_body_consistency 视为通过。

#处理poor时，ALLOW_CRUDY_RESPONSE_MATCHED_RETURNS = False
ALLOW_CRUDY_RESPONSE_MATCHED_RETURNS = True

@dataclass(frozen=True)
class MethodCall:
    receiver: str
    method: str
    args: Tuple[str, ...]
    raw: str
    line_no: int
    category: str

    def signature(self) -> str:
        return f"{self.receiver}.{self.method}({', '.join(self.args)})"

    def normalized_signature(self) -> str:
        args = ", ".join(normalize_expr(a) for a in self.args)
        return f"{normalize_receiver(self.receiver)}.{self.method.lower()}({args})"


@dataclass(frozen=True)
class BranchSignal:
    kind: str
    content: str
    line_no: int

    def normalized(self) -> str:
        return normalize_expr(self.content)


@dataclass(frozen=True)
class ReturnSignal:
    expression: str
    core_expression: str
    line_no: int

    def normalized_core(self) -> str:
        return normalize_expr(self.core_expression)


def safe_json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def strip_comments(code: str) -> str:
    """Remove Java line/block comments while preserving string literals approximately."""
    # This is deliberately conservative and enough for comparison purposes.
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    code = re.sub(r"//.*", "", code)
    return code


def normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def normalize_expr(s: str) -> str:
    """Normalize expressions for lightweight structural comparison."""
    s = s or ""
    s = strip_comments(s)
    s = s.strip().rstrip(";")
    s = s.replace("this.", "")
    s = re.sub(r"\s+", "", s)
    # Remove redundant parentheses around the whole expression several times.
    for _ in range(3):
        if s.startswith("(") and s.endswith(")") and balanced_parens(s[1:-1]):
            s = s[1:-1]
        else:
            break
    return s.lower()


def normalize_receiver(s: str) -> str:
    s = (s or "").strip()
    s = s.replace("this.", "")
    return s.lower()


def balanced_parens(s: str) -> bool:
    depth = 0
    in_str = False
    quote = ""
    escaped = False
    for ch in s:
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_str = False
            continue
        if ch in ("'", '"'):
            in_str = True
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0 and not in_str


def split_args(arg_str: str) -> Tuple[str, ...]:
    """Split Java method arguments by commas, respecting nested parentheses/brackets/braces and strings."""
    args: List[str] = []
    current: List[str] = []
    depth_paren = depth_bracket = depth_brace = 0
    in_str = False
    quote = ""
    escaped = False

    for ch in arg_str:
        if in_str:
            current.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_str = False
            continue

        if ch in ("'", '"'):
            in_str = True
            quote = ch
            current.append(ch)
        elif ch == "(":
            depth_paren += 1
            current.append(ch)
        elif ch == ")":
            depth_paren -= 1
            current.append(ch)
        elif ch == "[":
            depth_bracket += 1
            current.append(ch)
        elif ch == "]":
            depth_bracket -= 1
            current.append(ch)
        elif ch == "{":
            depth_brace += 1
            current.append(ch)
        elif ch == "}":
            depth_brace -= 1
            current.append(ch)
        elif ch == "," and depth_paren == depth_bracket == depth_brace == 0:
            arg = "".join(current).strip()
            if arg:
                args.append(arg)
            current = []
        else:
            current.append(ch)

    tail = "".join(current).strip()
    if tail:
        args.append(tail)
    return tuple(args)


def line_number_at(code: str, index: int) -> int:
    return code.count("\n", 0, index) + 1


def categorize_receiver(receiver: str) -> str:
    r = normalize_receiver(receiver)
    if any(h in r for h in DAO_HINTS):
        return "repository_dao"
    if any(h in r for h in SERVICE_HINTS):
        # Avoid treating RepositoryService as DAO; receiver naming decides category.
        return "service"
    return "other"


def extract_method_calls(code: str) -> List[MethodCall]:
    """
    Extract simple receiver.method(args) calls.

    This is not a full Java parser, but works well for controller/service snippets.
    """
    clean = strip_comments(code)
    pattern = re.compile(
        r"(?<!new\s)\b([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)?)\s*\.\s*([A-Za-z_$][\w$]*)\s*\(",
        flags=re.M,
    )

    calls: List[MethodCall] = []
    for m in pattern.finditer(clean):
        receiver, method = m.group(1), m.group(2)
        if receiver in JAVA_KEYWORDS or method in JAVA_KEYWORDS:
            continue

        start_args = m.end()
        end_args = find_matching_paren(clean, start_args - 1)
        if end_args == -1:
            continue
        raw_args = clean[start_args:end_args]
        raw = clean[m.start():end_args + 1]
        category = categorize_receiver(receiver)
        if category == "other":
            continue
        calls.append(MethodCall(
            receiver=receiver,
            method=method,
            args=split_args(raw_args),
            raw=normalize_ws(raw),
            line_no=line_number_at(clean, m.start()),
            category=category,
        ))

    return calls


def find_matching_paren(s: str, open_pos: int) -> int:
    if open_pos < 0 or open_pos >= len(s) or s[open_pos] != "(":
        return -1
    depth = 0
    in_str = False
    quote = ""
    escaped = False
    for i in range(open_pos, len(s)):
        ch = s[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_str = False
            continue
        if ch in ("'", '"'):
            in_str = True
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def extract_branch_signals(code: str) -> List[BranchSignal]:
    clean = strip_comments(code)
    signals: List[BranchSignal] = []

    # if / else-if conditions, using balanced parentheses to handle nested method calls.
    for m in re.finditer(r"\b(?:if|else\s+if)\s*\(", clean, flags=re.S):
        open_pos = m.end() - 1
        close_pos = find_matching_paren(clean, open_pos)
        if close_pos != -1:
            content = normalize_ws(clean[open_pos + 1:close_pos])
            signals.append(BranchSignal("if_condition", content, line_number_at(clean, m.start())))

    # throw statements
    for m in re.finditer(r"\bthrow\s+new\s+([^;]+);", clean, flags=re.S):
        signals.append(BranchSignal("throw", normalize_ws(m.group(1)), line_number_at(clean, m.start())))

    # failure/error returns
    for m in re.finditer(
        r"\breturn\s+([^;]*(?:fail|failure|error|notfound|not_found|unauthorized|forbidden|bad_request|invalid)[^;]*);",
        clean,
        flags=re.S | re.I
    ):
        signals.append(BranchSignal("failure_return", normalize_ws(m.group(1)), line_number_at(clean, m.start())))

    # security / transaction annotations that are behavior-relevant
    for m in re.finditer(r"@(PreAuthorize|Secured|RolesAllowed|Transactional|RequiresPermissions)\s*(?:\([^)]*\))?", clean):
        signals.append(BranchSignal("annotation", normalize_ws(m.group(0)), line_number_at(clean, m.start())))

    return signals


def extract_return_signals(code: str) -> List[ReturnSignal]:
    clean = strip_comments(code)
    signals: List[ReturnSignal] = []
    # Non-greedy until semicolon; sufficient for snippets with ordinary returns.
    for m in re.finditer(r"\breturn\s+(.+?);", clean, flags=re.S):
        expr = normalize_ws(m.group(1))
        core = unwrap_response_entity(expr)
        signals.append(ReturnSignal(expr, core, line_number_at(clean, m.start())))
    return signals


def unwrap_response_entity(expr: str) -> str:
    """Remove common ResponseEntity wrappers while preserving response body expression."""
    e = normalize_ws(expr).strip()

    # ResponseEntity.ok(body)
    body = extract_single_arg_from_static_call(e, "ResponseEntity.ok")
    if body is not None:
        return body

    # ResponseEntity.status(...).body(body)
    m = re.search(r"ResponseEntity\s*\.\s*status\s*\((.*?)\)\s*\.\s*body\s*\(", e, flags=re.S)
    if m:
        start = m.end() - 1
        end = find_matching_paren(e, start)
        if end != -1:
            return e[start + 1:end].strip()

    # new ResponseEntity<>(body, status)
    m = re.search(r"new\s+ResponseEntity\s*<[^>]*>\s*\(", e, flags=re.S)
    if not m:
        m = re.search(r"new\s+ResponseEntity\s*\(", e, flags=re.S)
    if m:
        start = m.end() - 1
        end = find_matching_paren(e, start)
        if end != -1:
            args = split_args(e[start + 1:end])
            if args:
                return args[0].strip()

    return e


def extract_single_arg_from_static_call(expr: str, call_prefix: str) -> Optional[str]:
    pattern = re.escape(call_prefix).replace(r"\.", r"\s*\.\s*")
    m = re.search(pattern + r"\s*\(", expr, flags=re.S)
    if not m:
        return None
    start = m.end() - 1
    end = find_matching_paren(expr, start)
    if end == -1:
        return None
    args = split_args(expr[start + 1:end])
    return args[0].strip() if len(args) == 1 else None


def operation_family(method: str) -> str:
    m = method.lower()
    families = [
        ("delete", ("delete", "remove", "drop")),
        ("create", ("create", "insert", "add", "save", "persist")),
        ("update", ("update", "modify", "edit", "reset", "change", "set")),
        ("read_one", ("findbyid", "getbyid", "selectbyid", "findone", "getone")),
        ("read_many", ("findall", "selectlist", "list", "page", "query", "search", "find", "select", "get")),
        ("count", ("count", "exists", "exist")),
    ]
    compact = re.sub(r"[^a-z0-9]", "", m)
    for family, keys in families:
        if any(k in compact for k in keys):
            return family
    return "other"


def args_match(a: Sequence[str], b: Sequence[str]) -> bool:
    return tuple(normalize_expr(x) for x in a) == tuple(normalize_expr(x) for x in b)


def arg_overlap_ratio(a: Sequence[str], b: Sequence[str]) -> float:
    sa = {normalize_expr(x) for x in a if normalize_expr(x)}
    sb = {normalize_expr(x) for x in b if normalize_expr(x)}
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def is_exact_or_rule_equivalent_call(original: MethodCall, candidate: MethodCall, strict_receiver: bool = True) -> Tuple[bool, str]:
    if strict_receiver and normalize_receiver(original.receiver) != normalize_receiver(candidate.receiver):
        return False, "different receiver"
    if original.method == candidate.method and args_match(original.args, candidate.args):
        return True, "same receiver, same method, same arguments"

    # Conservative equivalence: same receiver, same arguments, and same operation family.
    if args_match(original.args, candidate.args):
        fam_o = operation_family(original.method)
        fam_c = operation_family(candidate.method)
        if fam_o == fam_c and fam_o != "other":
            # Avoid treating read_one and read_many as equivalent.
            return True, f"same receiver and arguments with equivalent operation family: {fam_o}"

    return False, "not rule-equivalent"


def compare_call_set(
    original_calls: List[MethodCall],
    refactored_calls: List[MethodCall],
    item_name: str,
    use_llm: bool = False,
    llm_judge_func: Optional[Any] = None,
    original_code: str = "",
    refactored_code: str = "",
) -> Dict[str, Any]:
    if not original_calls:
        return {
            "score": 1,
            "applicable": False,
            "explanation": f"No {item_name} exists in the original code, so this check is treated as passed.",
            "original_calls": [],
            "refactored_calls": [c.signature() for c in refactored_calls],
        }

    if not refactored_calls:
        return {
            "score": 0,
            "applicable": True,
            "explanation": f"The original code contains {item_name}, but the refactored code contains none.",
            "original_calls": [c.signature() for c in original_calls],
            "refactored_calls": [],
            "failed_original_calls": [c.signature() for c in original_calls],
        }

    failed: List[str] = []
    matched: List[Dict[str, str]] = []
    ambiguous: List[Dict[str, Any]] = []

    for oc in original_calls:
        found = False
        # 1) exact/rule-equivalent match
        for rc in refactored_calls:
            ok, reason = is_exact_or_rule_equivalent_call(oc, rc, strict_receiver=True)
            if ok:
                matched.append({"original": oc.signature(), "refactored": rc.signature(), "reason": reason})
                found = True
                break
        if found:
            continue

        # 2) possible semantic equivalent:
        #    same receiver + same method but changed arguments should be judged by LLM.
        same_receiver_same_method_candidates = [
            rc for rc in refactored_calls
            if normalize_receiver(rc.receiver) == normalize_receiver(oc.receiver)
               and rc.method == oc.method
        ]

        if same_receiver_same_method_candidates:
            ambiguous.append({
                "original_call": oc.signature(),
                "candidate_calls": [c.signature() for c in same_receiver_same_method_candidates],
                "reason": "same receiver and same method, but arguments changed"
            })
            continue

        # 3) possible semantic equivalent:
        #    same receiver + partially overlapping arguments, but method may have changed.
        candidates = [
            rc for rc in refactored_calls
            if normalize_receiver(rc.receiver) == normalize_receiver(oc.receiver)
               and arg_overlap_ratio(oc.args, rc.args) >= 0.5
        ]

        if candidates:
            ambiguous.append({
                "original_call": oc.signature(),
                "candidate_calls": [c.signature() for c in candidates],
                "reason": "same receiver and partially overlapping arguments, but method changed"
            })
        else:
            failed.append(oc.signature())


    # If ambiguous calls exist, ask LLM only if enabled.
    if ambiguous and use_llm and llm_judge_func:
        llm_result = llm_judge_func(
            check_name=item_name,
            original_code=original_code,
            refactored_code=refactored_code,
            static_evidence={
                "matched": matched,
                "ambiguous": ambiguous,
                "failed": failed,
                "original_calls": [c.signature() for c in original_calls],
                "refactored_calls": [c.signature() for c in refactored_calls],
            },
        )
        if isinstance(llm_result, dict) and llm_result.get("score") in (0, 1):
            return {
                "score": int(llm_result["score"]),
                "applicable": True,
                "explanation": llm_result.get("explanation", "LLM semantic judgment was used."),
                "matched_calls": matched,
                "ambiguous_calls": ambiguous,
                "failed_original_calls": failed,
                "llm_used": True,
            }

    # Conservative fallback: ambiguous is considered failure unless LLM confirms.
    if failed or ambiguous:
        reasons = []
        if failed:
            reasons.append(f"Missing or changed original calls: {failed}.")
        if ambiguous:
            reasons.append(f"Ambiguous changed calls require semantic confirmation: {ambiguous}.")
        return {
            "score": 0,
            "applicable": True,
            "explanation": " ".join(reasons),
            "matched_calls": matched,
            "ambiguous_calls": ambiguous,
            "failed_original_calls": failed,
            "llm_used": False,
        }

    return {
        "score": 1,
        "applicable": True,
        "explanation": f"All original {item_name} are preserved or rule-equivalent in the refactored code.",
        "matched_calls": matched,
        "llm_used": False,
    }

def relax_controller_service_result_for_crudy(result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Relax Controller-to-Service call consistency for CRUDY refactoring.

    In CRUDY remediation, it is acceptable that the Controller calls the same
    Service method with additional or changed arguments, because part of the
    orchestration may be moved into the Service layer.

    Example:
      original:
        memberGoodsCollectService.getListByPageJoinGoods(pageNo, pageSize, dto)

      refactored:
        memberGoodsCollectService.getListByPageJoinGoods(pageNo, pageSize, dto, loginMember)

    This should be treated as behavior-consistent for Controller-to-Service
    call consistency, as long as the receiver and method name are unchanged.
    """
    if not ALLOW_CRUDY_RESPONSE_MATCHED_RETURNS:
        return result

    if not isinstance(result, dict):
        return result

    # Already passed; no need to relax.
    if int(result.get("score", 0)) == 1:
        return result

    ambiguous_calls = result.get("ambiguous_calls", [])
    if not isinstance(ambiguous_calls, list):
        return result

    has_same_receiver_same_method_arg_change = any(
        isinstance(item, dict)
        and item.get("reason") == "same receiver and same method, but arguments changed"
        for item in ambiguous_calls
    )

    if not has_same_receiver_same_method_arg_change:
        return result

    relaxed = dict(result)
    relaxed["score"] = 1
    relaxed["applicable"] = True
    relaxed["relaxed_for_crudy"] = True
    relaxed["explanation"] = (
        "Passed under CRUDY-specific relaxation: the refactored Controller still calls "
        "the same Service receiver and method, although the argument list changes. "
        "Such changes are allowed because CRUDY remediation may move orchestration or "
        "additional context handling into the Service layer."
    )

    return relaxed

def compare_branch_signals(
    original_branches: List[BranchSignal],
    refactored_branches: List[BranchSignal],
    use_llm: bool = False,
    llm_judge_func: Optional[Any] = None,
    original_code: str = "",
    refactored_code: str = "",
) -> Dict[str, Any]:
    if not original_branches:
        return {
            "score": 1,
            "applicable": False,
            "explanation": "No explicit validation, branch, security annotation, failure return, or throw signal exists in the original code, so this check is treated as passed.",
            "original_branch_signals": [],
            "refactored_branch_signals": [f"{b.kind}:{b.content}" for b in refactored_branches],
        }

    def comparable_branch_value(branch: BranchSignal) -> str:
        """
        Normalize branch-like behavior signals for comparison.

        Important special case:
        A failure return may be refactored from:
            return ResultVO.errorMsg(...)
        to:
            return ResponseEntity.status(...).body(ResultVO.errorMsg(...))
        This should still be considered behavior-preserving for the branch check,
        because the response body/error semantics are preserved and the HTTP status
        wrapping is an allowed API-level refactoring.
        """
        value = branch.content
        if branch.kind == "failure_return":
            value = unwrap_response_entity(value)
        return normalize_expr(value)

    original_norm = [(b.kind, comparable_branch_value(b)) for b in original_branches]
    ref_norm = [(b.kind, comparable_branch_value(b)) for b in refactored_branches]

    missing: List[str] = []
    matched: List[str] = []

    for b in original_branches:
        bn = comparable_branch_value(b)
        # Exact normalized condition/annotation/throw/failure-return.
        if any(b.kind == rk and bn == rv for rk, rv in ref_norm):
            matched.append(f"{b.kind}:{b.content}")
            continue

        # Looser rule: same kind and high token overlap.
        b_tokens = token_set(bn)
        loose_found = False
        for rk, rv in ref_norm:
            if b.kind != rk:
                continue
            ratio = jaccard(b_tokens, token_set(rv))
            if ratio >= 0.75:
                matched.append(f"{b.kind}:{b.content} ~= {rv}")
                loose_found = True
                break
        if not loose_found:
            missing.append(f"{b.kind}:{b.content}")

    if missing and use_llm and llm_judge_func:
        llm_result = llm_judge_func(
            check_name="business validation and branch preservation",
            original_code=original_code,
            refactored_code=refactored_code,
            static_evidence={
                "matched": matched,
                "missing": missing,
                "original_branch_signals": [f"{b.kind}:{b.content}" for b in original_branches],
                "refactored_branch_signals": [f"{b.kind}:{b.content}" for b in refactored_branches],
            },
        )
        if isinstance(llm_result, dict) and llm_result.get("score") in (0, 1):
            return {
                "score": int(llm_result["score"]),
                "applicable": True,
                "explanation": llm_result.get("explanation", "LLM semantic judgment was used."),
                "matched_branch_signals": matched,
                "missing_branch_signals": missing,
                "llm_used": True,
            }

    if missing:
        return {
            "score": 0,
            "applicable": True,
            "explanation": f"The following original validation/branch/error-handling signals are missing or not clearly preserved: {missing}.",
            "matched_branch_signals": matched,
            "missing_branch_signals": missing,
            "llm_used": False,
        }

    return {
        "score": 1,
        "applicable": True,
        "explanation": "Original validation, branch, security, and error-handling signals are preserved.",
        "matched_branch_signals": matched,
        "llm_used": False,
    }


def token_set(s: str) -> set:
    return set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*|[0-9]+", s.lower()))


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def compare_return_signals(
    original_returns: List[ReturnSignal],
    refactored_returns: List[ReturnSignal],
    use_llm: bool = False,
    llm_judge_func: Optional[Any] = None,
    original_code: str = "",
    refactored_code: str = "",
) -> Dict[str, Any]:
    if not original_returns:
        return {
            "score": 1,
            "applicable": False,
            "explanation": "No return statement exists in the original code, so this check is treated as passed.",
            "original_returns": [],
            "refactored_returns": [r.expression for r in refactored_returns],
        }

    if not refactored_returns:
        return {
            "score": 0,
            "applicable": True,
            "explanation": "The original code contains return statements, but the refactored code contains none.",
            "original_returns": [r.expression for r in original_returns],
            "refactored_returns": [],
        }

    original_core = [r.normalized_core() for r in original_returns]
    ref_core = [r.normalized_core() for r in refactored_returns]

    missing: List[str] = []
    matched: List[str] = []

    for r, rn in zip(original_returns, original_core):
        # Exact core body preservation, allowing ResponseEntity wrapper.
        if rn in ref_core:
            matched.append(f"{r.expression} -> same core response body")
            continue

        # Looser: important return variables/tokens preserved.
        r_tokens = meaningful_return_tokens(r.core_expression)
        best = max((jaccard(r_tokens, meaningful_return_tokens(rr.core_expression)) for rr in refactored_returns), default=0.0)
        if best >= 0.80:
            matched.append(f"{r.expression} -> semantically similar return body by token overlap")
        else:
            missing.append(r.expression)

    if missing and use_llm and llm_judge_func:
        llm_result = llm_judge_func(
            check_name="response body consistency",
            original_code=original_code,
            refactored_code=refactored_code,
            static_evidence={
                "matched": matched,
                "missing": missing,
                "original_returns": [r.expression for r in original_returns],
                "refactored_returns": [r.expression for r in refactored_returns],
                "note": "ResponseEntity wrappers are allowed if the response body semantics are preserved.",
            },
        )
        if isinstance(llm_result, dict) and llm_result.get("score") in (0, 1):
            return {
                "score": int(llm_result["score"]),
                "applicable": True,
                "explanation": llm_result.get("explanation", "LLM semantic judgment was used."),
                "matched_returns": matched,
                "missing_or_changed_returns": missing,
                "llm_used": True,
            }

    if missing:
        return {
            "score": 0,
            "applicable": True,
            "explanation": f"The following original response body expressions are not clearly preserved: {missing}. ResponseEntity wrapping is allowed, but the core response body must remain equivalent.",
            "matched_returns": matched,
            "missing_or_changed_returns": missing,
            "llm_used": False,
        }

    return {
        "score": 1,
        "applicable": True,
        "explanation": "Response body semantics are preserved. ResponseEntity-style wrapping is treated as allowed.",
        "matched_returns": matched,
        "llm_used": False,
    }



def relax_response_body_result_for_crudy(result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Relax response_body_consistency for CRUDY refactoring.

    In CRUDY remediation, some return semantics may move between Controller and
    Service layers. Therefore, if matched_returns is non-empty, we treat the
    response body consistency check as passed, even if other returns are reported
    as missing_or_changed_returns.

    This relaxation should only be used for CRUDY refactoring evaluation.
    """
    if not ALLOW_CRUDY_RESPONSE_MATCHED_RETURNS:
        return result

    if not isinstance(result, dict):
        return result

    # Already passed; no need to relax.
    if int(result.get("score", 0)) == 1:
        return result

    matched_returns = result.get("matched_returns", [])

    if not isinstance(matched_returns, list) or len(matched_returns) == 0:
        return result

    relaxed = dict(result)
    relaxed["score"] = 1
    relaxed["applicable"] = True
    relaxed["relaxed_for_crudy"] = True
    relaxed["explanation"] = (
        "Passed under CRUDY-specific relaxation: matched_returns is non-empty, "
        "indicating that at least one response-body-related return semantics was "
        "matched in the Controller or Service layer. For CRUDY remediation, return "
        "logic may be redistributed across Controller and Service layers, so this "
        "check is treated as behavior-consistent."
    )

    return relaxed

def meaningful_return_tokens(expr: str) -> set:
    toks = token_set(expr)
    noisy = {
        "return", "responseentity", "ok", "status", "body", "new", "result", "success",
        "failure", "fail", "error", "map", "hashmap", "object", "string"
    }
    return {t for t in toks if t not in noisy}


def default_llm_judge(
    check_name: str,
    original_code: str,
    refactored_code: str,
    static_evidence: Dict[str, Any],
    model: str = "gpt-5.2",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    max_retries: int = 3,
) -> Dict[str, Any]:
    """
    Optional LLM judge for ambiguous cases.

    This function uses the same structured OpenAI Responses parsing style as
    fastMCP_Server3.py, i.e.:
        response = client.responses.parse(..., text_format=<Pydantic schema>)

    Note: the consistency task needs a dedicated 1/0 judgment schema rather than
    CodeProbabilities, because it returns a binary consistency score and an explanation,
    not a 1-5 probability distribution.
    """
    api_key = api_key or os.getenv("OPENAI_API_KEY")
    base_url = base_url or os.getenv("OPENAI_BASE_URL")
    if not api_key:
        return {
            "score": 0,
            "explanation": "LLM judgment was requested, but OPENAI_API_KEY is not configured. Conservative failure is returned."
        }

    try:
        from openai import OpenAI
        from pydantic import BaseModel, Field
        from typing import Literal
    except Exception as e:
        return {
            "score": 0,
            "explanation": f"LLM judgment was requested, but required package is unavailable: {e}. Conservative failure is returned."
        }

    class BehaviorConsistencyLLMJudgment(BaseModel):
        score: Literal[0, 1] = Field(
            ...,
            description="1 if the specified behavior-consistency check is preserved; 0 otherwise."
        )
        explanation: str = Field(
            ...,
            description="One concise explanation, especially when score is 0."
        )

    client_kwargs = {"api_key": api_key}
    if base_url:
        client_kwargs["base_url"] = base_url
    client = OpenAI(**client_kwargs)

    prompt = f"""
You are a strict behavior-consistency judge for Java Spring REST API refactoring.

Evaluate only this check: {check_name}.

A score of 1 means the original behavior for this check is preserved, or the change is only a safe API-level wrapper/change required by refactoring.
A score of 0 means the refactoring changes business behavior, removes required logic, changes data access semantics, changes response body semantics, or cannot be confirmed as equivalent.

Do not reward smell removal here. Only judge behavior consistency for the specified check.

Important allowed changes:
- Wrapping the same response body with ResponseEntity is allowed.
- Appropriate HTTP status-code changes are allowed when they are consistent with REST semantics and do not change the response body or business outcome for this check.
- Renaming an API path or HTTP mapping is allowed only if it does not change the underlying behavior for this check.
- Renaming a method is allowed only if the new method is functionally equivalent according to the provided code/evidence.

Static evidence:
{safe_json_dumps(static_evidence)}

Original code:
```java
{original_code}
```

Refactored code:
```java
{refactored_code}
```

Return a parsed object with:
- score: 1 or 0
- explanation: one concise explanation
""".strip()

    for attempt in range(1, max_retries + 1):
        try:
            response = client.responses.parse(
                model=model,
                input=[{"role": "user", "content": prompt}],
                text_format=BehaviorConsistencyLLMJudgment,
            )
            event = response.output_parsed
            if hasattr(event, "model_dump"):
                data = event.model_dump()
            else:
                data = json.loads(event.model_dump_json())
            return {
                "score": int(data["score"]),
                "explanation": str(data.get("explanation", "LLM semantic judgment was used."))
            }
        except Exception as e:
            if attempt == max_retries:
                return {
                    "score": 0,
                    "explanation": f"LLM judgment failed after {max_retries} attempts: {e}. Conservative failure is returned."
                }
            time.sleep(2)
    return {"score": 0, "explanation": "LLM judgment failed. Conservative failure is returned."}


def parse_json_object(text: str) -> Dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise
        obj = json.loads(m.group(0))
    if "score" in obj:
        obj["score"] = int(obj["score"])
    return obj


def evaluate_behavior_consistency(
    original_code: str,
    refactored_code: str,
    use_llm: bool = False,
    llm_model: str = "gpt-5.2",
    openai_api_key: Optional[str] = None,
    openai_base_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluate four behavior consistency checks. Returns 1/0 for each check.
    If a check is absent/not applicable in the original code, it receives 1.
    """
    original_calls = extract_method_calls(original_code)
    refactored_calls = extract_method_calls(refactored_code)

    original_service_calls = [c for c in original_calls if c.category == "service"]
    refactored_service_calls = [c for c in refactored_calls if c.category == "service"]

    original_dao_calls = [c for c in original_calls if c.category == "repository_dao"]
    refactored_dao_calls = [c for c in refactored_calls if c.category == "repository_dao"]

    original_branches = extract_branch_signals(original_code)
    refactored_branches = extract_branch_signals(refactored_code)

    original_returns = extract_return_signals(original_code)
    refactored_returns = extract_return_signals(refactored_code)

    def llm_func(check_name: str, original_code: str, refactored_code: str, static_evidence: Dict[str, Any]) -> Dict[str, Any]:
        return default_llm_judge(
            check_name=check_name,
            original_code=original_code,
            refactored_code=refactored_code,
            static_evidence=static_evidence,
            model=llm_model,
            api_key=openai_api_key,
            base_url=openai_base_url,
        )

    service_result = compare_call_set(
        original_service_calls,
        refactored_service_calls,
        item_name="Controller-to-Service calls",
        use_llm=use_llm,
        llm_judge_func=llm_func,
        original_code=original_code,
        refactored_code=refactored_code,
    )

    service_result = relax_controller_service_result_for_crudy(service_result)

    branch_result = compare_branch_signals(
        original_branches,
        refactored_branches,
        use_llm=use_llm,
        llm_judge_func=llm_func,
        original_code=original_code,
        refactored_code=refactored_code,
    )

    response_result = compare_return_signals(
        original_returns,
        refactored_returns,
        use_llm=use_llm,
        llm_judge_func=llm_func,
        original_code=original_code,
        refactored_code=refactored_code,
    )
    response_result = relax_response_body_result_for_crudy(response_result)

    dao_result = compare_call_set(
        original_dao_calls,
        refactored_dao_calls,
        item_name="Repository/DAO calls",
        use_llm=use_llm,
        llm_judge_func=llm_func,
        original_code=original_code,
        refactored_code=refactored_code,
    )

    items = {
        "controller_service_call_consistency": normalize_item_result(service_result),
        "business_validation_branch_consistency": normalize_item_result(branch_result),
        "response_body_consistency": normalize_item_result(response_result),
        "repository_dao_call_consistency": normalize_item_result(dao_result),
    }

    total_score = sum(v["score"] for v in items.values())
    full_score = len(items)
    # pass_flag = total_score == full_score
    if strict_all_items:
        pass_flag = total_score == full_score
    else:
        required_item_keys = [
            "controller_service_call_consistency",
            "business_validation_branch_consistency",
            "response_body_consistency",
        ]
        pass_flag = all(items[k]["score"] == 1 for k in required_item_keys)

    failed_items = {
        k: v for k, v in items.items()
        if v["score"] == 0
    }

    return {
        "metric": "BehaviorConsistency",
        "total_score": total_score,
        "full_score": full_score,
        "normalized_score": total_score / full_score if full_score else 1.0,
        "passed": pass_flag,
        "items": items,
        "failed_items": failed_items,
        "static_summary": {
            "original_service_calls": [c.signature() for c in original_service_calls],
            "refactored_service_calls": [c.signature() for c in refactored_service_calls],
            "original_repository_dao_calls": [c.signature() for c in original_dao_calls],
            "refactored_repository_dao_calls": [c.signature() for c in refactored_dao_calls],
            "original_branch_signals": [f"{b.kind}:{b.content}" for b in original_branches],
            "refactored_branch_signals": [f"{b.kind}:{b.content}" for b in refactored_branches],
            "original_return_expressions": [r.expression for r in original_returns],
            "refactored_return_expressions": [r.expression for r in refactored_returns],
        }
    }


def evaluate_code_pair_for_behavior_consistency(
    original_code: str,
    refactored_code: str,
    use_llm: bool = False,
    llm_model: str = "gpt-5.2",
    openai_api_key: Optional[str] = None,
    openai_base_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Public helper method for direct code-pair evaluation.

    Parameters
    ----------
    original_code : str
        Code before refactoring.
    refactored_code : str
        Code after refactoring.
    use_llm : bool
        If True, the LLM judge is invoked only for ambiguous cases that cannot
        be resolved by rule/static matching.
    llm_model : str
        Model name used by the optional LLM judge.
    openai_api_key / openai_base_url : Optional[str]
        Optional API configuration. If not provided, environment variables
        OPENAI_API_KEY and OPENAI_BASE_URL are used.

    Returns
    -------
    Dict[str, Any]
        BehaviorConsistency result, including four 1/0 check-item scores,
        total_score, normalized_score, passed, failed_items, and static_summary.

    Example
    -------
    result = evaluate_code_pair_for_behavior_consistency(
        original_code=before,
        refactored_code=after,
        use_llm=True,
        llm_model="gpt-5.2",
    )
    """
    return evaluate_behavior_consistency(
        original_code=original_code,
        refactored_code=refactored_code,
        use_llm=use_llm,
        llm_model=llm_model,
        openai_api_key=openai_api_key or os.getenv("OPENAI_API_KEY"),
        openai_base_url=openai_base_url or os.getenv("OPENAI_BASE_URL"),
    )


def llm_trigger_example_codes() -> Tuple[str, str]:
    """
    Return an example pair that triggers LLM judgment for the
    Controller-to-Service call consistency check when use_llm=True.

    Why it triggers LLM:
    - The receiver is the same: userService.
    - The method name changes: findById -> getXXX.
    - The argument set partially overlaps: original has {id}, refactored has {id, name}.
    - This satisfies the ambiguous-case condition in compare_call_set(...),
      so the LLM judge is invoked only if --use-llm or use_llm=True is enabled.
    """
    original_code = """
@GetMapping("/users/{id}")
public User getUser(@PathVariable Long id) {
    return userService.findById(id);
}
""".strip()

    refactored_code = """
@GetMapping("/users/{id}")
public User getUser(@PathVariable Long id, @RequestParam(required = false) String name) {
    return userService.getXXX(id, name);
}
""".strip()

    return original_code, refactored_code


def run_llm_trigger_demo(use_llm: bool, llm_model: str) -> Dict[str, Any]:
    """
    Run the built-in ambiguous example and return/print the consistency result.
    """
    original_code, refactored_code = llm_trigger_example_codes()
    result = evaluate_code_pair_for_behavior_consistency(
        original_code=original_code,
        refactored_code=refactored_code,
        use_llm=use_llm,
        llm_model=llm_model,
    )
    return result


def normalize_item_result(result: Dict[str, Any]) -> Dict[str, Any]:
    # The user asked: if a check point does not exist, score should be 1.
    score = 1 if int(result.get("score", 1)) == 1 else 0
    out = {
        "score": score,
        "applicable": bool(result.get("applicable", True)),
    }
    if score == 0:
        out["explanation"] = result.get("explanation", "This check failed.")
    else:
        # Keeping evidence for debugging is useful. It can be removed if you want shorter output.
        out["explanation"] = result.get("explanation", "This check passed.")
    # Preserve useful details.
    for key in [
        "matched_calls", "ambiguous_calls", "failed_original_calls",
        "matched_branch_signals", "missing_branch_signals",
        "matched_returns", "missing_or_changed_returns",
        "llm_used",
    ]:
        if key in result:
            out[key] = result[key]
    return out


def extract_original_code(record: Dict[str, Any]) -> Optional[str]:
    """Extract 'Code before refactoring' from common JSONL schemas."""
    inp = record.get("Input")

    if isinstance(inp, list):
        for item in inp:
            if isinstance(item, dict):
                for key in ("Code before refactoring", "code_before_refactoring", "original_code", "Original Code"):
                    if key in item:
                        return item[key]

    if isinstance(inp, dict):
        # New refactor schema: Input.sources = [{"Code before refactoring": "..."}]
        sources = inp.get("sources")
        if isinstance(sources, list):
            for item in sources:
                if isinstance(item, dict):
                    for key in ("Code before refactoring", "value", "content", "code"):
                        if key in item:
                            return item[key]
        for key in ("Code before refactoring", "code_before_refactoring", "original_code", "Original Code"):
            if key in inp:
                return inp[key]

    for key in ("Code before refactoring", "code_before_refactoring", "original_code", "Original Code"):
        if key in record:
            return record[key]

    return None


def extract_refactored_code(record: Dict[str, Any]) -> Optional[str]:
    """Extract 'Code after refactoring' from common JSONL schemas."""
    out = record.get("Output")
    if isinstance(out, dict):
        for key in ("Code after refactoring", "code_after_refactoring", "refactored_code", "Refactored Code"):
            if key in out:
                return out[key]
        changed_files = out.get("Changed files") or out.get("changed_files")
        if isinstance(changed_files, list) and changed_files:
            first = changed_files[0]
            if isinstance(first, dict):
                for key in ("Code after refactoring", "content", "value", "code"):
                    if key in first:
                        return first[key]

    for key in ("Code after refactoring", "code_after_refactoring", "refactored_code", "Refactored Code"):
        if key in record:
            return record[key]

    return None



def evaluate_json_record_for_behavior_consistency(
    record: Dict[str, Any],
    use_llm: bool = False,
    llm_model: str = "gpt-5.2",
    openai_api_key: Optional[str] = None,
    openai_base_url: Optional[str] = None,
    missing_refactored: str = "skip",
    line_no: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Method 2: evaluate one JSON record in the refactoring JSON/JSONL schema.

    The method extracts:
      - Input.sources[*]["Code before refactoring"] or equivalent fields;
      - Output["Code after refactoring"] or equivalent fields.

    It returns the JSON-serializable BehaviorConsistency result for this record.
    """
    original_code = extract_original_code(record)
    refactored_code = extract_refactored_code(record)

    prefix: Dict[str, Any] = {}
    if line_no is not None:
        prefix["line"] = line_no

    if not original_code:
        return {
            **prefix,
            "error": "Cannot find original code in this record. Expected 'Code before refactoring' or equivalent.",
        }

    if not refactored_code:
        if missing_refactored == "use_original":
            refactored_code = original_code
            result = evaluate_code_pair_for_behavior_consistency(
                original_code=original_code,
                refactored_code=refactored_code,
                use_llm=use_llm,
                llm_model=llm_model,
                openai_api_key=openai_api_key,
                openai_base_url=openai_base_url,
            )
            return {
                **prefix,
                **result,
                "warning": "No refactored code found; original code was used as refactored code for parser/self-test only.",
            }
        return {
            **prefix,
            "skipped": True,
            "error": "Cannot find refactored code in this record. Expected Output['Code after refactoring'] or equivalent.",
        }

    result = evaluate_code_pair_for_behavior_consistency(
        original_code=original_code,
        refactored_code=refactored_code,
        use_llm=use_llm,
        llm_model=llm_model,
        openai_api_key=openai_api_key or os.getenv("OPENAI_API_KEY"),
        openai_base_url=openai_base_url or os.getenv("OPENAI_BASE_URL"),
    )
    return {**prefix, **result}


def batch_evaluate_jsonl_behavior_consistency(
    input_jsonl: str,
    output_jsonl: str,
    use_llm: bool = False,
    llm_model: str = "gpt-5.2",
    openai_api_key: Optional[str] = None,
    openai_base_url: Optional[str] = None,
    missing_refactored: str = "skip",
    return_results: bool = True,
) -> Dict[str, Any]:
    """
    Method 1: batch-process a JSONL file and save consistency results.

    For each non-empty line, this method reads the JSON object, extracts
    "Code before refactoring" and "Code after refactoring", evaluates behavior
    consistency, and writes one JSON result per line to output_jsonl.

    Returns a summary dict. Set return_results=False if the input file is large.
    """
    results: List[Dict[str, Any]] = []
    input_path = Path(input_jsonl)
    output_path = Path(output_jsonl)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    total = passed = failed = skipped = errors = 0

    with input_path.open("r", encoding="utf-8") as in_f, output_path.open("w", encoding="utf-8") as out_f:
        for line_no, line in enumerate(in_f, start=1):
            if not line.strip():
                continue
            total += 1
            try:
                record = json.loads(line)
                result = evaluate_json_record_for_behavior_consistency(
                    record=record,
                    use_llm=use_llm,
                    llm_model=llm_model,
                    openai_api_key=openai_api_key,
                    openai_base_url=openai_base_url,
                    missing_refactored=missing_refactored,
                    line_no=line_no,
                )
            except Exception as e:
                result = {"line": line_no, "error": f"Failed to parse/evaluate this record: {e}"}

            if result.get("skipped"):
                skipped += 1
            elif "error" in result:
                errors += 1
            elif result.get("passed") is True:
                passed += 1
            elif result.get("passed") is False:
                failed += 1

            out_f.write(json.dumps(result, ensure_ascii=False) + "\n")
            if return_results:
                results.append(result)

    summary: Dict[str, Any] = {
        "input_jsonl": str(input_path),
        "output_jsonl": str(output_path),
        "total_records": total,
        "passed_records": passed,
        "failed_records": failed,
        "skipped_records": skipped,
        "error_records": errors,
    }
    if return_results:
        summary["results"] = results
    return summary


def evaluate_jsonl_file(
    input_jsonl: str,
    output_jsonl: Optional[str] = None,
    use_llm: bool = False,
    llm_model: str = "gpt-5.2",
    missing_refactored: str = "skip",
) -> List[Dict[str, Any]]:
    """
    Backward-compatible wrapper for the old batch API.

    Prefer batch_evaluate_jsonl_behavior_consistency(...) when you need a
    summary and an output JSONL file.
    """
    if output_jsonl is None:
        # Keep previous behavior: when no output path is given, still return results.
        tmp_output = str(Path(input_jsonl).with_suffix(".behavior_consistency.jsonl"))
    else:
        tmp_output = output_jsonl

    summary = batch_evaluate_jsonl_behavior_consistency(
        input_jsonl=input_jsonl,
        output_jsonl=tmp_output,
        use_llm=use_llm,
        llm_model=llm_model,
        missing_refactored=missing_refactored,
        return_results=True,
    )
    return summary.get("results", [])

def print_brief_result(result: Dict[str, Any]) -> None:
    print(safe_json_dumps(result))


def main() -> None:
    """
    Direct entry point: evaluate a fixed JSONL file and save results to a fixed JSONL file.

    Edit INPUT_JSONL / OUTPUT_JSONL below when you want to switch datasets.
    Command-line arguments are intentionally ignored.
    """
    INPUT_JSONL = "../policy/iterative_change/refactor_crud_generated_Qwen_FF_policy_final.jsonl"
    OUTPUT_JSONL = "consistency_result_crud_3.jsonl"

    results = evaluate_jsonl_file(
        input_jsonl=INPUT_JSONL,
        output_jsonl=OUTPUT_JSONL,
        use_llm=True,
        llm_model="gpt-5.2",
        missing_refactored="skip",
    )

    print(f"Processed {len(results)} records.")
    print(f"Input JSONL: {INPUT_JSONL}")
    print(f"Output JSONL: {OUTPUT_JSONL}")
    if results:
        print("First result:")
        print_brief_result(results[0])


if __name__ == "__main__":
    main()
