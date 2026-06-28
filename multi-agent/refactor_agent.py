import re
import time
import requests
from flask import Flask, request
import json
import os
from openai import OpenAI


app = Flask(__name__)

client = OpenAI(
  base_url=os.getenv("OPENAI_BASE_URL", "https://xxx"),
  api_key=os.getenv("OPENAI_API_KEY", ""),
)

def load_knowledge_base(file_path='knowledge_base.json'):
    with open(file_path, 'r') as f:
        return json.load(f)

def _extract_code_before_refactoring(output_data):
    inp = output_data.get("Input", {})
    if isinstance(inp, list):
        for item in inp:
            if isinstance(item, dict) and "Code before refactoring" in item:
                return item["Code before refactoring"]
    if isinstance(inp, dict):
        if "Code before refactoring" in inp:
            return inp["Code before refactoring"]
        sources = inp.get("sources")
        if isinstance(sources, list):
            for item in sources:
                if isinstance(item, dict) and "Code before refactoring" in item:
                    return item["Code before refactoring"]
    return output_data.get("Code before refactoring", "")


def _extract_analysis_output(output_data):
    out = output_data.get("Output", {})
    while isinstance(out, dict) and "Output" in out:
        out = out["Output"]
    return out if isinstance(out, dict) else {}


def generate_refactor_instruction(smell_type, knowledge_base, output_data):
    for record in knowledge_base:
        for key, details in record.items():
            if smell_type.lower() == key.lower():
                description = details["description"]
                code_before = _extract_code_before_refactoring(output_data)
                dependency_context = output_data.get("dependencyContext") or output_data.get("dependency_context") or []
                instruction = {
                    "Instruction": [
                        "You are a software refactoring expert for REST APIs in Java Spring (Spring Boot/Spring Cloud).",
                        "Microservice bad smells refer to poor practices or techniques introduced during the design and development of microservices.",
                        description,
                        f"A code snippet exhibits the {smell_type}  smell if it satisfies at least one of the following rules:",
                        {rule: char for i, (rule, char) in enumerate(details["characteristics"].items())},
                        "Please only use the provided Analysis to decide what to change. Do not re-judge whether this smell exists.",
                        "Refactor with minimal necessary changes to eliminate the smell while preserving behavior and security logic.",
                        "Return only the final JSON object.",
                        "The JSON object must have this schema: { \"Output\": { \"Code after refactoring\": \"<FULL_SOURCE_CODE>\" } }",
                        "Do not output anything else. No explanations, no comments, no metadata.",
                        "If \"detected\" is \"False\", keep the \"Code after refactoring\" unchanged, identical to \"Code before refactoring\"."
                    ],
                    "Input": {
                        "analysis": _extract_analysis_output(output_data),
                        "sources": [
                            {
                                "Code before refactoring": code_before
                            }
                        ],
                        "dependencyContext": dependency_context
                    }
                }
                return instruction

def strip_code_fence(text: str) -> str:
    """
    If the text is enclosed in ```json ... ``` or ``` ... ```, extract the content inside;
    otherwise, return it as is.
    """
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else text


def get_model_response(req_type, prompt):
    response = query(req_type, json.dumps(prompt))
    answer = strip_code_fence(response).strip()
    answer_data = json.loads(answer)
    prompt["Output"] = answer_data
    return prompt

def query(req_type, prompt):

    url_map = {
        "detect": os.getenv("RESTGUARD_MODEL_DETECT_URL", "http://127.0.0.1:6406/v1/chat/detect"),
        "refactor_detect": os.getenv("RESTGUARD_MODEL_REFACTOR_URL", "http://127.0.0.1:6406/v1/chat/refactor")
    }

    if req_type not in url_map:
        raise ValueError(f"Unsupported type: {req_type}. Must be 'detect' or 'refactor_detect'.")

    url = url_map[req_type]

    data = {
        "messages": [
        {"role": "user", "content": prompt},
    ],
    }
    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            res = requests.post(url,  json=data)
            # # print("res")
            print("status:", res.status_code)
            print("text:", res.text)
            print("headers:", res.headers)
            return res.json().get("response")
            # return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"[query] Error occurred: {e}")
            if attempt < max_retries:
                print("[query] Retrying after 2 seconds...")
                time.sleep(2)
            else:
                print("[query] Maximum retries reached, skipping this page")
                return []

@app.route('/refactor', methods=['POST'])
def refactor_code():
    """
    Refactor Agent endpoint.

    Normal mode:
      input is a policy-enhanced Analysis Agent payload plus smell_type.

    Direct-prompt mode:
      used by Assurance Agent repair loops. If the request contains
      `direct_prompt`, this endpoint sends that prompt directly to the
      refactoring model and returns the parsed JSON.
    """
    data = request.get_json() or {}
    smell_type = data.pop("smell_type", None)

    if "direct_prompt" in data:
        direct_prompt = data["direct_prompt"]
        answer_data = get_model_response("refactor_detect", direct_prompt)
        return json.dumps(answer_data, ensure_ascii=False)

    knowledge_base = load_knowledge_base()
    refactor_prompt = generate_refactor_instruction(smell_type, knowledge_base, data)
    answer_data = get_model_response("refactor_detect", refactor_prompt)
    return json.dumps(answer_data, ensure_ascii=False)


if __name__ == '__main__':
    app.run(port=5008)