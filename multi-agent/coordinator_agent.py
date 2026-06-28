#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Coordinator Agent for RestGuard.

End-to-end workflow:
  user input
    -> Analysis Agent detects the target smell
    -> Policy Agent enhances the detection result
    -> Refactor Agent removes the target smell
    -> Analysis Agent re-detects the same smell
    -> Policy/Refactor/Analysis loop, at most three remediation iterations
    -> Assurance Agent validates compilation, behavior consistency, and other-smell regression
    -> Quality Scorer runs inside Assurance Agent
    -> return only validated refactorings to the user

Fail-safe rule:
If the target smell cannot be removed within the remediation budget, or if any
Assurance Agent validation loop fails, this Coordinator returns only the first
Analysis Agent result for the user's original code.  It does not return a
possibly uncompilable, behavior-changing, or still-smelly refactoring.
"""

from __future__ import annotations

import copy
import json
import os
import re
from typing import Any, Dict, Optional, Tuple

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)

ANALYSIS_AGENT_URL = os.getenv("RESTGUARD_ANALYSIS_AGENT_URL", "http://localhost:5006/analyze")
POLICY_AGENT_URL = os.getenv("RESTGUARD_POLICY_AGENT_URL", "http://localhost:5007/policy")
REFACTOR_AGENT_URL = os.getenv("RESTGUARD_REFACTOR_AGENT_URL", "http://localhost:5008/refactor")
ASSURANCE_AGENT_URL = os.getenv("RESTGUARD_ASSURANCE_AGENT_URL", "http://localhost:5009/assure")

MAX_REMEDIATION_ITERATIONS = int(os.getenv("RESTGUARD_MAX_REMEDIATION_ITERATIONS", "3"))
REQUEST_TIMEOUT_SECONDS = int(os.getenv("RESTGUARD_REQUEST_TIMEOUT_SECONDS", "900"))

SUPPORTED_SMELLS = {
    "poor": "Poor REST API Design",
    "poor rest api design": "Poor REST API Design",
    "poor rest": "Poor REST API Design",
    "prad": "Poor REST API Design",
    "crud": "CRUDY Interface",
    "crudy": "CRUDY Interface",
    "crud interface": "CRUDY Interface",
    "crudy interface": "CRUDY Interface",
}


# ---------------------------------------------------------------------------
# Parsing and normalization helpers
# ---------------------------------------------------------------------------

def normalize_smell_type(smell_type: str) -> str:
    s = (smell_type or "").strip().lower()
    return SUPPORTED_SMELLS.get(s, smell_type)


def extract_smell_type_from_query(query: str) -> Optional[str]:
    q = query or ""
    q_lower = q.lower()
    if "crudy" in q_lower or "crud interface" in q_lower:
        return "CRUDY Interface"
    if "poor rest api design" in q_lower or "poor rest" in q_lower or "prad" in q_lower:
        return "Poor REST API Design"

    match = re.search(r"exhibit\s+([a-zA-Z0-9\s]+?)\s+smell", q, re.IGNORECASE)
    if match:
        return normalize_smell_type(match.group(1).strip())
    return None


def extract_code_from_query(query: str) -> Optional[str]:
    match = re.search(r"code\s*:\s*(.*)", query or "", re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def extract_user_request(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """Support both the legacy `query` field and structured JSON fields."""
    smell_type = data.get("smell_type") or data.get("target_smell")
    code = data.get("code") or data.get("code_snippet") or data.get("Code before refactoring")

    query = data.get("query", "")
    if not smell_type and query:
        smell_type = extract_smell_type_from_query(query)
    if not code and query:
        code = extract_code_from_query(query)

    return normalize_smell_type(smell_type) if smell_type else None, code


def extract_output(payload: Dict[str, Any]) -> Dict[str, Any]:
    out: Any = payload.get("Output", payload)
    while isinstance(out, dict) and "Output" in out:
        out = out["Output"]
    return out if isinstance(out, dict) else {}


def is_detected(analysis_payload: Dict[str, Any]) -> bool:
    out = extract_output(analysis_payload)
    value = out.get("detected")
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


def extract_refactored_code(refactor_payload: Dict[str, Any], fallback_code: str) -> str:
    candidates = [refactor_payload]
    if isinstance(refactor_payload, dict) and "Output" in refactor_payload:
        candidates.append(refactor_payload["Output"])
    for candidate in candidates:
        obj = candidate
        while isinstance(obj, dict) and "Output" in obj:
            obj = obj["Output"]
        if isinstance(obj, dict):
            for key in ("Code after refactoring", "code_after_refactoring", "refactored_code", "Refactored Code", "code"):
                if isinstance(obj.get(key), str):
                    return obj[key]
    return fallback_code


def bind_full_code_to_analysis_payload(analysis_payload: Dict[str, Any], full_code: str) -> Dict[str, Any]:
    payload = copy.deepcopy(analysis_payload)
    # Downstream Policy/Refactor Agents expect a flat Output object, while
    # model responses may be nested as {"Output": {"Output": {...}}}.
    payload["Output"] = extract_output(payload)
    if "Input" not in payload or payload["Input"] is None:
        payload["Input"] = [{"Code before refactoring": full_code}]
        return payload

    if isinstance(payload["Input"], dict):
        payload["Input"]["Code before refactoring"] = full_code
        return payload

    if isinstance(payload["Input"], list):
        updated = False
        for item in payload["Input"]:
            if isinstance(item, dict) and "Code before refactoring" in item:
                item["Code before refactoring"] = full_code
                updated = True
        if not updated:
            payload["Input"].append({"Code before refactoring": full_code})
        return payload

    payload["Input"] = [{"Code before refactoring": full_code}]
    return payload


# ---------------------------------------------------------------------------
# Downstream calls
# ---------------------------------------------------------------------------

def call_analysis_agent(smell_type: str, code_snippet: str) -> Dict[str, Any]:
    response = requests.post(
        ANALYSIS_AGENT_URL,
        json={"smell_type": normalize_smell_type(smell_type), "code_snippet": code_snippet},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


def call_policy_agent(analysis_payload: Dict[str, Any]) -> Dict[str, Any]:
    response = requests.post(POLICY_AGENT_URL, json=analysis_payload, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def call_refactor_agent(policy_payload: Dict[str, Any], smell_type: str) -> Dict[str, Any]:
    payload = copy.deepcopy(policy_payload)
    payload["smell_type"] = normalize_smell_type(smell_type)
    response = requests.post(REFACTOR_AGENT_URL, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def call_assurance_agent(
    *,
    smell_type: str,
    original_code: str,
    refactored_code: str,
    initial_analysis: Dict[str, Any],
    compile_request: Optional[Dict[str, Any]],
    dependency_context: Optional[Any],
) -> Dict[str, Any]:
    response = requests.post(
        ASSURANCE_AGENT_URL,
        json={
            "smell_type": normalize_smell_type(smell_type),
            "original_code": original_code,
            "refactored_code": refactored_code,
            "initial_analysis": initial_analysis,
            "compile_request": compile_request or {},
            "dependencyContext": dependency_context or [],
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------------
# Core workflow
# ---------------------------------------------------------------------------

def analyze_current(smell_type: str, current_code: str) -> Dict[str, Any]:
    analysis = call_analysis_agent(smell_type, current_code)
    return bind_full_code_to_analysis_payload(analysis, current_code)


def run_target_smell_remediation_loop(smell_type: str, original_code: str) -> Dict[str, Any]:
    """
    Run Analysis -> Policy -> Refactor -> Analysis for at most three iterations.
    The first analysis result is preserved for fail-safe user output.
    """
    first_analysis = analyze_current(smell_type, original_code)
    current_analysis = first_analysis
    current_code = original_code
    history = [{"iteration": 0, "analysis": extract_output(first_analysis), "detected": is_detected(first_analysis)}]

    if not is_detected(first_analysis):
        return {
            "removed": True,
            "initially_detected": False,
            "first_analysis": first_analysis,
            "final_analysis": first_analysis,
            "final_code": original_code,
            "iterations": 0,
            "history": history,
        }

    for iteration in range(1, MAX_REMEDIATION_ITERATIONS + 1):
        policy_payload = call_policy_agent(current_analysis)
        refactor_payload = call_refactor_agent(policy_payload, smell_type)
        current_code = extract_refactored_code(refactor_payload, current_code)
        current_analysis = analyze_current(smell_type, current_code)
        history.append({
            "iteration": iteration,
            "analysis": extract_output(current_analysis),
            "detected": is_detected(current_analysis),
        })
        if not is_detected(current_analysis):
            return {
                "removed": True,
                "initially_detected": True,
                "first_analysis": first_analysis,
                "final_analysis": current_analysis,
                "final_code": current_code,
                "iterations": iteration,
                "history": history,
            }

    return {
        "removed": False,
        "initially_detected": True,
        "first_analysis": first_analysis,
        "final_analysis": current_analysis,
        "final_code": current_code,
        "iterations": MAX_REMEDIATION_ITERATIONS,
        "history": history,
    }


def fail_safe_response(status: str, smell_type: str, original_code: str, first_analysis: Dict[str, Any], details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return no unverified refactored code."""
    result = {
        "status": status,
        "smell_type": normalize_smell_type(smell_type),
        "Code before refactoring": original_code,
        "Detection result": extract_output(first_analysis),
        "message": "No refactored code is returned because RestGuard only returns code after target-smell removal and assurance validation pass.",
    }
    if details:
        result["details"] = details
    return result


@app.route("/detect_smell", methods=["POST"])
def detect_smell():
    try:
        data = request.get_json() or {}
        smell_type, code_snippet = extract_user_request(data)
        if not smell_type or not code_snippet:
            return jsonify({
                "error": "smell_type and code are required. You can use either structured fields or the legacy query format."
            }), 400

        compile_request = data.get("compile_request") or {}
        dependency_context = data.get("dependencyContext") or data.get("dependency_context") or []

        remediation = run_target_smell_remediation_loop(smell_type, code_snippet)
        first_analysis = remediation["first_analysis"]

        if not remediation["initially_detected"]:
            return jsonify({
                "status": "no_smell_detected",
                "smell_type": normalize_smell_type(smell_type),
                "Code before refactoring": code_snippet,
                "Detection result": extract_output(first_analysis),
                "message": "The target smell is not detected; no refactoring is performed.",
            })

        if not remediation["removed"]:
            return jsonify(fail_safe_response(
                "target_smell_not_removed",
                smell_type,
                code_snippet,
                first_analysis,
                details={"remediation_iterations": remediation["iterations"], "remediation_history": remediation["history"]},
            ))

        assurance = call_assurance_agent(
            smell_type=smell_type,
            original_code=code_snippet,
            refactored_code=remediation["final_code"],
            initial_analysis=first_analysis,
            compile_request=compile_request,
            dependency_context=dependency_context,
        )

        if not assurance.get("accepted"):
            return jsonify(fail_safe_response(
                "assurance_failed",
                smell_type,
                code_snippet,
                first_analysis,
                details={
                    "failure_stage": assurance.get("failure_stage"),
                    "failure": assurance.get("failure"),
                    "remediation_iterations": remediation["iterations"],
                },
            ))

        return jsonify({
            "status": "completed",
            "smell_type": normalize_smell_type(smell_type),
            "Detection result": extract_output(first_analysis),
            "Code before refactoring": code_snippet,
            "Code after refactoring": assurance.get("final_code"),
            "Target-smell remediation summary": {
                "iterations": remediation["iterations"],
                "final_recheck": extract_output(remediation["final_analysis"]),
            },
            "Consistency validation summary": {
                "compilation": assurance.get("compile_summary"),
                "behavior_consistency": assurance.get("behavior_summary"),
                "other_smell": assurance.get("other_smell_summary"),
            },
            "Quality evaluation summary": assurance.get("quality_summary"),
        })

    except requests.RequestException as e:
        return jsonify({"error": f"Downstream agent request failed: {str(e)}"}), 502
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(port=int(os.getenv("RESTGUARD_COORDINATOR_PORT", "5005")))
