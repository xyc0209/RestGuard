#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Assurance Agent for RestGuard.

This agent is responsible for post-refactoring assurance.  It accepts the
original code and the latest target-smell-free refactored code from the
Coordinator Agent, then executes the following workflow:

  1. Compilation validation loop
  2. Behavior consistency validation loop
  3. Other-smell validation loop
     - skipped for Poor REST API Design remediation
     - enabled only for CRUDY Interface remediation, where it checks whether
       the refactoring introduces Poor REST API Design
  4. Quality scoring

Safety rule used by the Coordinator:
If any validation loop cannot pass within the retry budget, the Coordinator
must not return the refactored code to the user.  It should return only the
first Analysis Agent result for the user's original input.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests
from flask import Flask, jsonify, request

try:
    from openai import OpenAI
except Exception:  # pragma: no cover - optional dependency
    OpenAI = None

try:
    from langchain.agents import create_agent
    from langchain_mcp_adapters.client import MultiServerMCPClient
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover - optional runtime dependency
    create_agent = None
    MultiServerMCPClient = None
    ChatOpenAI = None

from behavior_consistency_checker_direct_main import evaluate_code_pair_for_behavior_consistency


# ---------------------------------------------------------------------------
# Runtime configuration
# ---------------------------------------------------------------------------

app = Flask(__name__)

ANALYSIS_AGENT_URL = os.getenv("RESTGUARD_ANALYSIS_AGENT_URL", "http://localhost:5006/analyze")
REFACTOR_AGENT_URL = os.getenv("RESTGUARD_REFACTOR_AGENT_URL", "http://localhost:5008/refactor")
COMPILE_URL = os.getenv("RESTGUARD_COMPILE_URL", "http://localhost:8080/code-patch/apply")
MCP_SCORE_TOOL_URL = os.getenv("RESTGUARD_MCP_SCORE_TOOL_URL", "http://127.0.0.1:8086/mcp")

MAX_VALIDATION_REPAIRS = int(os.getenv("RESTGUARD_MAX_VALIDATION_REPAIRS", "3"))
REQUEST_TIMEOUT_SECONDS = int(os.getenv("RESTGUARD_REQUEST_TIMEOUT_SECONDS", "900"))
MODEL_TIMEOUT_SECONDS = int(os.getenv("RESTGUARD_MODEL_TIMEOUT_SECONDS", "120"))
SLEEP_BETWEEN_RETRIES = float(os.getenv("RESTGUARD_SLEEP_BETWEEN_RETRIES", "2"))

LLM_MODEL = os.getenv("RESTGUARD_LLM_MODEL", "gpt-5.2")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", os.getenv("RESTGUARD_OPENAI_BASE_URL", "https://xxx"))

USE_LLM_FOR_BEHAVIOR = os.getenv("RESTGUARD_USE_LLM_FOR_BEHAVIOR", "true").lower() == "true"
REVALIDATE_AFTER_OTHER_SMELL_REFACTOR = os.getenv("RESTGUARD_REVALIDATE_AFTER_OTHER_SMELL_REFACTOR", "true").lower() == "true"


@dataclass
class MetricEvaluation:
    metric: str
    score: Optional[float]
    probabilities: Any


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def strip_code_fence(text: str) -> str:
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else text


def parse_json_text(text: str) -> Dict[str, Any]:
    cleaned = strip_code_fence(text)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if m:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict):
            return obj
    raise ValueError("Model response does not contain a valid JSON object")


def truncate(value: Any, max_chars: int = 6000) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    return value if len(value) <= max_chars else value[:max_chars] + f"\n... <truncated, total_chars={len(value)}>"


def normalize_smell_type(smell_type: str) -> str:
    s = (smell_type or "").strip().lower()
    if s in {"poor", "poor rest", "poor rest api", "poor rest api design", "prad"}:
        return "Poor REST API Design"
    if s in {"crud", "crudy", "crud interface", "crudy interface"}:
        return "CRUDY Interface"
    return smell_type


def is_crudy(smell_type: str) -> bool:
    return normalize_smell_type(smell_type).lower() == "crudy interface"


def is_detected(analysis_payload: Dict[str, Any]) -> bool:
    out = analysis_payload.get("Output", analysis_payload)
    if not isinstance(out, dict):
        return False
    value = out.get("detected")
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


def extract_output(payload: Dict[str, Any]) -> Dict[str, Any]:
    out = payload.get("Output", payload)
    while isinstance(out, dict) and "Output" in out:
        out = out["Output"]
    return out if isinstance(out, dict) else {}


def extract_refactored_code(payload: Dict[str, Any], fallback: str = "") -> str:
    candidates: List[Any] = [payload]
    if isinstance(payload, dict) and "Output" in payload:
        candidates.append(payload["Output"])
    for obj in candidates:
        while isinstance(obj, dict) and "Output" in obj:
            obj = obj["Output"]
        if isinstance(obj, dict):
            for key in ("Code after refactoring", "code_after_refactoring", "refactored_code", "Refactored Code", "code"):
                if isinstance(obj.get(key), str):
                    return obj[key]
    return fallback


def extract_controller_scope(code: str) -> str:
    if not code:
        return code

    controller_anno = re.search(r"@RestController|@Controller", code)
    if controller_anno:
        start = controller_anno.start()
        class_match = re.search(r"\bclass\b", code[start:])
        if class_match:
            class_pos = start + class_match.start()
            brace_start = code.find("{", class_pos)
            if brace_start != -1:
                depth = 0
                for i in range(brace_start, len(code)):
                    if code[i] == "{":
                        depth += 1
                    elif code[i] == "}":
                        depth -= 1
                        if depth == 0:
                            return code[start:i + 1].strip()

    mapping_pattern = (
        r"(@GetMapping|@PostMapping|@PutMapping|@DeleteMapping|@PatchMapping"
        r"|@RequestMapping|@ApiOperation|@Operation)[\s\S]*"
    )
    method_match = re.search(mapping_pattern, code)
    if method_match:
        return method_match.group(0).strip()
    return code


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


def call_refactor_agent_direct(prompt: Dict[str, Any], smell_type: str) -> Dict[str, Any]:
    """Use Refactor Agent in direct-prompt mode for assurance repairs."""
    response = requests.post(
        REFACTOR_AGENT_URL,
        json={"smell_type": normalize_smell_type(smell_type), "direct_prompt": prompt},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------------
# Compilation validation
# ---------------------------------------------------------------------------

def is_compile_pass(response_json: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(response_json, dict):
        return False
    if response_json.get("success") is False:
        return False
    compile_result = response_json.get("compileResult")
    if isinstance(compile_result, dict):
        for key in ("success", "compiled"):
            if isinstance(compile_result.get(key), bool):
                return bool(compile_result[key])
        for key in ("exitCode", "returnCode"):
            if key in compile_result:
                try:
                    return int(compile_result[key]) == 0
                except Exception:
                    pass
        joined = "\n".join(str(compile_result.get(k, "")) for k in ("message", "stdout", "stderr", "output", "error"))
        if any(x in joined for x in ("BUILD FAILURE", "COMPILATION ERROR", "BUILD ERROR")):
            return False
        if any(x in joined for x in ("BUILD SUCCESS", "BUILD SUCCESSFUL")):
            return True
    return response_json.get("success") is True


def extract_compile_output(response_json: Optional[Dict[str, Any]]) -> str:
    if not isinstance(response_json, dict):
        return ""
    compile_result = response_json.get("compileResult")
    if not isinstance(compile_result, dict):
        return json.dumps(response_json, ensure_ascii=False)
    parts: List[str] = []
    for key in ("output", "stdout", "stderr", "message", "error"):
        if compile_result.get(key):
            parts.append(str(compile_result[key]))
    return "\n".join(parts)


def summarize_maven_failure(response_json: Optional[Dict[str, Any]], code: str) -> Dict[str, Any]:
    raw_output = extract_compile_output(response_json)
    fallback = {
        "summary_available": False,
        "one_sentence_summary": "Compilation failed; see raw Maven output.",
        "raw_maven_output": truncate(raw_output, 8000),
    }
    if not raw_output.strip() or OpenAI is None or not os.getenv("OPENAI_API_KEY"):
        return fallback

    prompt = {
        "maven_output_excerpt": truncate(raw_output, 12000),
        "current_refactored_code_excerpt": truncate(code, 6000),
    }
    user_prompt = (
        "Summarize this Maven compilation failure for the next Java/Spring refactoring attempt. "
        "Return only JSON with fields: failure_type, one_sentence_summary, root_causes, key_errors, "
        "repair_guidance_for_refactor_agent, do_not_change.\n\n"
        f"Input:\n{json.dumps(prompt, ensure_ascii=False, indent=2)}"
    )
    try:
        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), base_url=OPENAI_BASE_URL)
        resp = client.chat.completions.create(
            model=os.getenv("RESTGUARD_MAVEN_SUMMARY_MODEL", LLM_MODEL),
            messages=[{"role": "user", "content": user_prompt}],
            temperature=0,
            timeout=MODEL_TIMEOUT_SECONDS,
        )
        content = resp.choices[0].message.content if resp.choices else ""
        parsed = parse_json_text(content or "{}")
        parsed["summary_available"] = True
        return parsed
    except Exception as e:  # pragma: no cover - external service failure
        fallback["openai_error"] = str(e)
        return fallback


def validate_compilation(code: str, compile_request: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    payload = copy.deepcopy(compile_request or {})
    payload["code"] = code
    try:
        response = requests.post(COMPILE_URL, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
        try:
            response_json = response.json() if response.text else {}
        except Exception:
            response_json = {"success": False, "message": response.text}
        passed = response.ok and is_compile_pass(response_json)
        result = {
            "passed": passed,
            "http_status": response.status_code,
            "summary": {
                "success": response_json.get("success"),
                "message": truncate(response_json.get("message"), 1000),
                "compileResult": truncate(response_json.get("compileResult"), 8000),
            },
        }
        if not passed:
            result["summary"]["maven_error_summary"] = summarize_maven_failure(response_json, code)
        return result
    except Exception as e:
        return {
            "passed": False,
            "http_status": None,
            "summary": {
                "error": str(e),
                "message": "Compilation validation request failed.",
            },
        }


# ---------------------------------------------------------------------------
# Assurance repair prompt builders
# ---------------------------------------------------------------------------

def build_assurance_repair_prompt(
    *,
    smell_type: str,
    original_code: str,
    current_code: str,
    initial_analysis: Dict[str, Any],
    stage: str,
    failure_info: Dict[str, Any],
    repair_index: int,
    dependency_context: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        "Instruction": [
            "You are a Java Spring REST API refactoring expert in an assurance-repair loop.",
            "The current code has already been generated by a Refactor Agent, but it failed a validation step.",
            "Revise the current code with the minimum necessary changes.",
            "The revised code must still eliminate the target REST API smell, compile successfully, and preserve the original behavior.",
            "Treat dependencyContext and the original code as the authoritative source of available classes, methods, constants, fields, and types.",
            "Do not invent new classes, DTOs, service methods, repository methods, constants, enum values, or utility methods.",
            "Preserve service calls, receiver objects, argument order/types, validation branches, return-body semantics, and method signatures unless the validation feedback explicitly requires a change.",
            "If the target smell can be fixed by changing only REST annotations, paths, HTTP methods, or parameter binding annotations, prefer that minimal change.",
            "Return only a JSON object with this schema: {\"Output\": {\"Code after refactoring\": \"<FULL_SOURCE_CODE>\"}}.",
        ],
        "Input": {
            "target_smell_type": normalize_smell_type(smell_type),
            "analysis": extract_output(initial_analysis),
            "sources": [{"Code before refactoring": current_code}],
            "originalCodeBeforeAnyRefactoring": original_code,
            "dependencyContext": dependency_context or [],
            "assuranceFeedback": {
                "stage": stage,
                "repair_index": repair_index,
                "failure_info": failure_info,
            },
        },
    }


def build_other_smell_repair_prompt(
    *,
    original_code: str,
    current_code: str,
    poor_analysis: Dict[str, Any],
    controller_scope: str,
    repair_index: int,
    dependency_context: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        "Instruction": [
            "You are a Java Spring REST API refactoring expert in an other-smell assurance loop.",
            "The current full code has passed target CRUDY Interface remediation, compilation validation, and behavior consistency validation.",
            "However, the Controller-level scope is detected as Poor REST API Design.",
            "Remove only the newly detected Poor REST API Design smell with the minimum necessary Controller-level change.",
            "Preserve the existing CRUDY remediation, service behavior, service calls, validation branches, response bodies, and method signatures as much as possible.",
            "Do not introduce CRUDY Interface or any other API smell.",
            "Return the corrected full code, not only the extracted Controller scope.",
            "Return only a JSON object with this schema: {\"Output\": {\"Code after refactoring\": \"<FULL_SOURCE_CODE>\"}}.",
        ],
        "Input": {
            "target_other_smell": "Poor REST API Design",
            "analysis": extract_output(poor_analysis),
            "controllerScopeUsedForDetection": controller_scope,
            "sources": [{"Code before refactoring": current_code}],
            "originalCodeBeforeAnyRefactoring": original_code,
            "dependencyContext": dependency_context or [],
            "assuranceFeedback": {
                "stage": "other_smell_validation",
                "repair_index": repair_index,
                "failure_info": extract_output(poor_analysis),
            },
        },
    }


def request_repair(prompt: Dict[str, Any], smell_type: str, fallback_code: str) -> Tuple[bool, str, Dict[str, Any]]:
    try:
        payload = call_refactor_agent_direct(prompt, smell_type)
        code = extract_refactored_code(payload, fallback_code)
        return bool(code), code, payload
    except Exception as e:
        return False, fallback_code, {"error": str(e)}


# ---------------------------------------------------------------------------
# Validation loops
# ---------------------------------------------------------------------------

def run_compilation_loop(
    *,
    smell_type: str,
    original_code: str,
    start_code: str,
    initial_analysis: Dict[str, Any],
    compile_request: Optional[Dict[str, Any]],
    dependency_context: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    current_code = start_code
    history: List[Dict[str, Any]] = []

    for repair_index in range(MAX_VALIDATION_REPAIRS + 1):
        result = validate_compilation(current_code, compile_request)
        history.append({"repair_index": repair_index, "passed": result["passed"], "summary": result["summary"]})
        if result["passed"]:
            return {"passed": True, "code": current_code, "history": history, "repair_count": repair_index}
        if repair_index >= MAX_VALIDATION_REPAIRS:
            return {"passed": False, "code": current_code, "history": history, "failure": result["summary"], "repair_count": repair_index}
        prompt = build_assurance_repair_prompt(
            smell_type=smell_type,
            original_code=original_code,
            current_code=current_code,
            initial_analysis=initial_analysis,
            stage="compilation_validation",
            failure_info=result["summary"],
            repair_index=repair_index + 1,
            dependency_context=dependency_context,
        )
        ok, current_code, repair_payload = request_repair(prompt, smell_type, current_code)
        history.append({"repair_index": repair_index + 1, "repair_requested": True, "repair_success": ok, "repair_payload_summary": truncate(repair_payload, 2000)})
        if not ok:
            return {"passed": False, "code": current_code, "history": history, "failure": repair_payload, "repair_count": repair_index + 1}

    return {"passed": False, "code": current_code, "history": history, "repair_count": MAX_VALIDATION_REPAIRS}


def run_behavior_loop(
    *,
    smell_type: str,
    original_code: str,
    start_code: str,
    initial_analysis: Dict[str, Any],
    compile_request: Optional[Dict[str, Any]],
    dependency_context: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    current_code = start_code
    history: List[Dict[str, Any]] = []

    for repair_index in range(MAX_VALIDATION_REPAIRS + 1):
        result = evaluate_code_pair_for_behavior_consistency(
            original_code=original_code,
            refactored_code=current_code,
            use_llm=USE_LLM_FOR_BEHAVIOR,
            llm_model=LLM_MODEL,
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            openai_base_url=OPENAI_BASE_URL,
        )
        event = {
            "repair_index": repair_index,
            "passed": bool(result.get("passed")),
            "total_score": result.get("total_score"),
            "full_score": result.get("full_score"),
            "normalized_score": result.get("normalized_score"),
            "failed_items": result.get("failed_items", {}),
            "static_summary": result.get("static_summary", {}),
        }
        history.append(event)
        if result.get("passed") is True:
            return {"passed": True, "code": current_code, "history": history, "last_result": result, "repair_count": repair_index}
        if repair_index >= MAX_VALIDATION_REPAIRS:
            return {"passed": False, "code": current_code, "history": history, "last_result": result, "failure": result, "repair_count": repair_index}

        prompt = build_assurance_repair_prompt(
            smell_type=smell_type,
            original_code=original_code,
            current_code=current_code,
            initial_analysis=initial_analysis,
            stage="behavior_consistency_validation",
            failure_info={
                "total_score": result.get("total_score"),
                "full_score": result.get("full_score"),
                "failed_items": result.get("failed_items", {}),
                "static_summary": result.get("static_summary", {}),
            },
            repair_index=repair_index + 1,
            dependency_context=dependency_context,
        )
        ok, current_code, repair_payload = request_repair(prompt, smell_type, current_code)
        history.append({"repair_index": repair_index + 1, "repair_requested": True, "repair_success": ok, "repair_payload_summary": truncate(repair_payload, 2000)})
        if not ok:
            return {"passed": False, "code": current_code, "history": history, "failure": repair_payload, "repair_count": repair_index + 1}

        # Any behavior-repair output must still compile before the next behavior check.
        compile_after_behavior = run_compilation_loop(
            smell_type=smell_type,
            original_code=original_code,
            start_code=current_code,
            initial_analysis=initial_analysis,
            compile_request=compile_request,
            dependency_context=dependency_context,
        )
        current_code = compile_after_behavior.get("code", current_code)
        history.append({"nested_compilation_after_behavior_repair": compile_after_behavior})
        if not compile_after_behavior.get("passed"):
            return {"passed": False, "code": current_code, "history": history, "failure": {"compile_after_behavior_repair": compile_after_behavior}, "repair_count": repair_index + 1}

    return {"passed": False, "code": current_code, "history": history, "repair_count": MAX_VALIDATION_REPAIRS}


def run_other_smell_loop_for_crudy(
    *,
    original_code: str,
    start_code: str,
    initial_analysis: Dict[str, Any],
    compile_request: Optional[Dict[str, Any]],
    dependency_context: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    current_code = start_code
    history: List[Dict[str, Any]] = []

    for repair_index in range(MAX_VALIDATION_REPAIRS + 1):
        controller_scope = extract_controller_scope(current_code)
        poor_analysis = call_analysis_agent("Poor REST API Design", controller_scope)
        poor_detected = is_detected(poor_analysis)
        history.append({
            "repair_index": repair_index,
            "poor_rest_api_design_detected": poor_detected,
            "analysis": extract_output(poor_analysis),
            "controller_scope_used": controller_scope != current_code,
        })
        if not poor_detected:
            return {"passed": True, "code": current_code, "history": history, "repair_count": repair_index, "last_analysis": poor_analysis}
        if repair_index >= MAX_VALIDATION_REPAIRS:
            return {"passed": False, "code": current_code, "history": history, "failure": poor_analysis, "repair_count": repair_index}

        prompt = build_other_smell_repair_prompt(
            original_code=original_code,
            current_code=current_code,
            poor_analysis=poor_analysis,
            controller_scope=controller_scope,
            repair_index=repair_index + 1,
            dependency_context=dependency_context,
        )
        ok, current_code, repair_payload = request_repair(prompt, "Poor REST API Design", current_code)
        history.append({"repair_index": repair_index + 1, "repair_requested": True, "repair_success": ok, "repair_payload_summary": truncate(repair_payload, 2000)})
        if not ok:
            return {"passed": False, "code": current_code, "history": history, "failure": repair_payload, "repair_count": repair_index + 1}

        if REVALIDATE_AFTER_OTHER_SMELL_REFACTOR:
            compile_after_other = run_compilation_loop(
                smell_type="CRUDY Interface",
                original_code=original_code,
                start_code=current_code,
                initial_analysis=initial_analysis,
                compile_request=compile_request,
                dependency_context=dependency_context,
            )
            current_code = compile_after_other.get("code", current_code)
            history.append({"nested_compilation_after_other_smell_repair": compile_after_other})
            if not compile_after_other.get("passed"):
                return {"passed": False, "code": current_code, "history": history, "failure": {"compile_after_other_smell_repair": compile_after_other}, "repair_count": repair_index + 1}

            behavior_after_other = run_behavior_loop(
                smell_type="CRUDY Interface",
                original_code=original_code,
                start_code=current_code,
                initial_analysis=initial_analysis,
                compile_request=compile_request,
                dependency_context=dependency_context,
            )
            current_code = behavior_after_other.get("code", current_code)
            history.append({"nested_behavior_after_other_smell_repair": behavior_after_other})
            if not behavior_after_other.get("passed"):
                return {"passed": False, "code": current_code, "history": history, "failure": {"behavior_after_other_smell_repair": behavior_after_other}, "repair_count": repair_index + 1}

    return {"passed": False, "code": current_code, "history": history, "repair_count": MAX_VALIDATION_REPAIRS}


# ---------------------------------------------------------------------------
# Quality scorer
# ---------------------------------------------------------------------------

def _score_model() -> Optional[Any]:
    if ChatOpenAI is None:
        return None
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    return ChatOpenAI(
        model=os.getenv("RESTGUARD_QUALITY_MODEL", LLM_MODEL),
        temperature=float(os.getenv("RESTGUARD_QUALITY_TEMPERATURE", "0")),
        max_tokens=int(os.getenv("RESTGUARD_QUALITY_MAX_TOKENS", "1200")),
        timeout=MODEL_TIMEOUT_SECONDS,
        openai_api_key=api_key,
        base_url=OPENAI_BASE_URL,
    )


async def run_quality_metric(original_code: str, refactored_code: str, metric: str) -> Dict[str, Any]:
    if MultiServerMCPClient is None or create_agent is None:
        raise RuntimeError("langchain MCP dependencies are not installed")
    model = _score_model()
    if model is None:
        raise RuntimeError("OPENAI_API_KEY is not configured for quality scoring")

    client = MultiServerMCPClient({"score_tool": {"url": MCP_SCORE_TOOL_URL, "transport": "http"}})
    tools = await client.get_tools()
    agent = create_agent(model, tools)

    if metric == "CodeBleu":
        prompt = f"""
Evaluate code similarity using CodeBLEU.
Original Code:
{original_code}

Refactored Code:
{refactored_code}

Invoke the MCP tool for CodeBLEU evaluation and return the tool result only.
"""
    elif metric == "Complexity":
        prompt = f"""
Evaluate Halstead and McCabe complexity for the original and refactored code.
Original Code:
{original_code}

Refactored Code:
{refactored_code}

Invoke the MCP tool for complexity evaluation and return the tool result only.
"""
    else:
        prompt = f"""
Evaluate the original code and refactored code for the metric: {metric}.
Original Code:
{original_code}

Refactored Code:
{refactored_code}

Invoke the MCP tool for this metric and return the tool result only.
"""

    agent_response = await agent.ainvoke({"messages": [{"role": "user", "content": prompt}]})
    for message in reversed(agent_response.get("messages", [])):
        content = getattr(message, "content", None)
        if isinstance(content, list) and content and isinstance(content[0], dict) and "text" in content[0]:
            return json.loads(content[0]["text"])
        if isinstance(content, str):
            try:
                return parse_json_text(content)
            except Exception:
                continue
    raise RuntimeError("No JSON quality score was returned by the MCP scoring agent")


def calculate_complexity_change(complexity_data: Dict[str, Any]) -> Dict[str, float]:
    original_halstead = complexity_data.get("Original", {}).get("Halstead", {})
    refactored_halstead = complexity_data.get("Refactored", {}).get("Halstead", {})
    original_mccabe = complexity_data.get("Original", {}).get("McCabe", 0)
    refactored_mccabe = complexity_data.get("Refactored", {}).get("McCabe", 0)
    keys = ["program_length", "program_volume", "program_difficulty", "program_effort"]
    changes: List[float] = []
    for key in keys:
        o = original_halstead.get(key, 0) or 0
        r = refactored_halstead.get(key, 0) or 0
        changes.append(((r - o) / o) * 100 if o else 0.0)
    return {
        "avg_halstead_change": sum(changes) / len(changes) if changes else 0.0,
        "mccabe_change": ((refactored_mccabe - original_mccabe) / original_mccabe) * 100 if original_mccabe else 0.0,
    }


def calculate_quality_scores(original_code: str, refactored_code: str) -> Dict[str, Any]:
    metrics = ["Completeness", "Conciseness", "Correctness", "Security", "Readability", "CodeBleu", "Complexity", "Linting"]
    semantic_changes: Dict[str, float] = {}
    raw_results: Dict[str, Any] = {}

    try:
        for metric in metrics:
            result = asyncio.run(run_quality_metric(original_code, refactored_code, metric))
            raw_results[metric] = result
            if metric in {"Completeness", "Conciseness", "Correctness", "Security", "Readability", "Linting"}:
                original_score = result.get("original_code_score", 0) or 0
                refactored_score = result.get("refactored_code_score", 0) or 0
                semantic_changes[metric] = ((refactored_score - original_score) / original_score) * 100 if original_score else 0.0
            elif metric == "CodeBleu":
                semantic_changes["CodeBleu"] = result.get("score", 0)
            elif metric == "Complexity":
                semantic_changes.update(calculate_complexity_change(result))
        return {"available": True, "metric_changes": semantic_changes, "raw_results": raw_results}
    except Exception as e:
        return {
            "available": False,
            "error": str(e),
            "message": "Quality scoring failed or required scoring services are unavailable. Validation results remain valid.",
        }


# ---------------------------------------------------------------------------
# Flask routes
# ---------------------------------------------------------------------------

@app.route("/assure", methods=["POST"])
def assure_refactoring():
    data = request.get_json() or {}
    smell_type = normalize_smell_type(data.get("smell_type", ""))
    original_code = data.get("original_code") or data.get("Code before refactoring")
    refactored_code = data.get("refactored_code") or data.get("Code after refactoring")
    initial_analysis = data.get("initial_analysis") or data.get("analysis") or {}
    compile_request = data.get("compile_request") or {}
    dependency_context = data.get("dependencyContext") or data.get("dependency_context") or []

    if not smell_type or not original_code or not refactored_code:
        return jsonify({
            "accepted": False,
            "failure_stage": "request_validation",
            "failure": "smell_type, original_code, and refactored_code are required.",
        }), 400

    compile_result = run_compilation_loop(
        smell_type=smell_type,
        original_code=original_code,
        start_code=refactored_code,
        initial_analysis=initial_analysis,
        compile_request=compile_request,
        dependency_context=dependency_context,
    )
    if not compile_result.get("passed"):
        return jsonify({
            "accepted": False,
            "failure_stage": "compilation_validation",
            "failure": compile_result.get("failure"),
            "compile_summary": compile_result,
        })

    behavior_result = run_behavior_loop(
        smell_type=smell_type,
        original_code=original_code,
        start_code=compile_result["code"],
        initial_analysis=initial_analysis,
        compile_request=compile_request,
        dependency_context=dependency_context,
    )
    if not behavior_result.get("passed"):
        return jsonify({
            "accepted": False,
            "failure_stage": "behavior_consistency_validation",
            "failure": behavior_result.get("failure"),
            "compile_summary": compile_result,
            "behavior_summary": behavior_result,
        })

    other_smell_result = {
        "checked": False,
        "passed": True,
        "reason": "Other-smell validation is skipped for Poor REST API Design remediation.",
        "code": behavior_result["code"],
    }
    if is_crudy(smell_type):
        other_smell_result = run_other_smell_loop_for_crudy(
            original_code=original_code,
            start_code=behavior_result["code"],
            initial_analysis=initial_analysis,
            compile_request=compile_request,
            dependency_context=dependency_context,
        )
        other_smell_result["checked"] = True
        if not other_smell_result.get("passed"):
            return jsonify({
                "accepted": False,
                "failure_stage": "other_smell_validation",
                "failure": other_smell_result.get("failure"),
                "compile_summary": compile_result,
                "behavior_summary": behavior_result,
                "other_smell_summary": other_smell_result,
            })

    final_code = other_smell_result.get("code", behavior_result["code"])
    quality_summary = calculate_quality_scores(original_code, final_code)

    return jsonify({
        "accepted": True,
        "final_code": final_code,
        "compile_summary": compile_result,
        "behavior_summary": behavior_result,
        "other_smell_summary": other_smell_result,
        "quality_summary": quality_summary,
    })


@app.route("/evaluate", methods=["POST"])
def evaluate_code():
    data = request.get_json() or {}
    original_code = data.get("Code before refactoring") or data.get("original_code")
    refactored_code = data.get("Code after refactoring") or data.get("refactored_code")
    if not original_code or not refactored_code:
        return jsonify({"error": "Both original and refactored code are required"}), 400
    return jsonify(calculate_quality_scores(original_code, refactored_code))


if __name__ == "__main__":
    app.run(port=int(os.getenv("RESTGUARD_ASSURANCE_PORT", "5009")))
