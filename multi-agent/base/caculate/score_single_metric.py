import time
import json
import os
import requests
from openai import OpenAI
from pydantic import BaseModel
from ...restGuard_mcp_server import generate_prompt, evaluate_code_with_linting
from ..codebleu import evaluate_code_with_bleu_multi
from ..complexity import calculate_complexity_changes
from ...assurance_agent import MetricEvaluation, calculate_complexity_change


def get_code_by_line_number(file_path, line_number):
    """
    Given a JSONL file path and a line number, this function returns the 'Code before refactoring' and 'Code after refactoring'
    for the corresponding line.

    Args:
    - file_path (str): Path to the .jsonl file.
    - line_number (int): The line number to fetch data from (1-based index).

    Returns:
    - dict: A dictionary containing 'Code before refactoring' and 'Code after refactoring'.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as file:  # Ensure UTF-8 encoding is used
            lines = file.readlines()

            # Ensure the line_number is valid
            if line_number <= 0 or line_number > len(lines):
                raise ValueError("Invalid line number")

            # Load the specific line as JSON
            line_data = json.loads(lines[line_number - 1].strip())

            # Extract 'Code before refactoring' and 'Code after refactoring'
            code_before = line_data.get("Code before refactoring", "Not available")
            code_after = line_data.get("Code after refactoring", "Not available")

            return {
                "Code before refactoring": code_before,
                "Code after refactoring": code_after
            }

    except json.JSONDecodeError as e:
        print(f"Error decoding JSON on line {line_number}: {e}")
        print(f"Problematic line: {lines[line_number - 1]}")
        return {"error": f"JSON Decode Error: {e}"}

    except Exception as e:
        return {"error": str(e)}

def query(prompt):
    BASE_URL = "https://api.key77qiqi.cn/v1/chat/completions"
    API_KEY = os.getenv("OPENAI_API_KEY", "")

    headers = {
        "Authorization": f"Bearer {API_KEY}"
    }

    data = {
        "model": "gpt-5.2-chat-2025-12-11",
        "messages": [
            {"role": "user", "content": prompt},
        ],
    }
    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            response = requests.post(BASE_URL, headers=headers, json=data)
            return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"[query] Error occurred: {e}")
            if attempt < max_retries:
                print("[query] Waiting 2 seconds before retrying...")
                time.sleep(2)
            else:
                print("[query] Maximum retry attempts reached, skipping this request")
                return []
def calculate_weighted_score_and_percentage_increase(original_code_probabilities, refactored_code_probabilities, metric_changes, metric):
    original_weighted_score = sum(int(key) * value for key, value in original_code_probabilities.items())
    refactored_weighted_score = sum(int(key) * value for key, value in refactored_code_probabilities.items())
    print(original_weighted_score)
    print(refactored_weighted_score)
    metric_changes[metric + "_before"] = original_weighted_score
    metric_changes[metric + "_refactored"] = refactored_weighted_score
    if original_weighted_score == 0:
        return 0
    percentage_increase = ((refactored_weighted_score - original_weighted_score) / original_weighted_score) * 100

    return percentage_increase




def load_knowledge_base(file_path='knowledge_base.json'):
    with open(file_path, 'r') as f:
        return json.load(f)


client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY", ""),
    base_url=os.getenv("OPENAI_BASE_URL", "https://xxx")
)

class CodeProbabilities(BaseModel):
    original_code_probabilities: str
    refactored_code_probabilities: str


def evaluate_code_with_linting(original_code: str, refactored_code: str):
    """
    Call the local API to get the Linting Style score for a Java code snippet.
    The result is a JSON object containing the score.

    :param codeSnippet: The Java code snippet to be checked
    :return: A JSON object containing the Linting score
    """
    # Local API URL
    api_url = "http://localhost:8085/api/v1/evaluation/linting-score"
    payload = {"originalCode": original_code, "refactoredCode":refactored_code}
    print(payload)
    # Send POST request with the code snippet
    try:
        # The code snippet is passed as the request body
        print('Sending request to the API to calculate the Linting Style score')
        response = requests.post(api_url, json=payload)
        print('Request completed')

        # Check the response status
        if response.status_code == 200:
            # Get the Linting score from the response
            score = response.json()  # Assuming the API returns a JSON object containing the score
            print(score)
            # Extract scores from the response
            original_score = score.get("originalScore")
            refactored_score = score.get("refactoredScore")
            # Return a JSON object with the scores and probabilities (currently None)
            return {
                "metric": "Linting",
                "original_code_score": original_score,  # The Linting score for the original code
                "refactored_code_score": refactored_score,  # The Linting score for the refactored code
                "original_code_probabilities": None,  # Currently no probability information
                "refactored_code_probabilities": None  # Currently no probability information
            }
        else:
            # If the request fails, return an error message
            return {"error": f"Failed to get Linting score. Status code: {response.status_code}"}

    except requests.exceptions.RequestException as e:
        # Handle request exceptions
        return {"error": f"Request failed: {e}"}
def calculate_metric_changes(original_score, refactored_score):
        try:
            if original_score != 0:
                delta = ((refactored_score - original_score) / original_score) * 100
            else:
                delta = 0
            return delta
        except (TypeError, ZeroDivisionError):
            return 0

def process_jsonl_file(input_file_path, output_file_path, tp_reduced_lines):
    # Open and read the JSONL file with UTF-8 encoding
    with open(input_file_path, 'r', encoding='utf-8') as file:
        lines = file.readlines()

    # Open the output file for writing
    with open(output_file_path, 'a', encoding='utf-8') as output_file:
        count = 0
        for line in lines:
            count += 1
            if count< 1:
                continue
            if count not in tp_reduced_lines:
                continue
            print(f"Processing line {count}...")

            try:
                json_data = json.loads(line.strip())

                # Check if "Metric_Changes" is empty
                if "Metric_Changes" not in json_data:
                    json_data["Metric_Changes"] = {}
                    metric_changes = json_data["Metric_Changes"]
                    # Extract the original and refactored code
                    original_code = json_data.get("Input").get("sources")[0]["Code before refactoring"]
                    refactored_code = json_data.get("Output").get("Code after refactoring")

                    if original_code and refactored_code:
                        knowledge_base = load_knowledge_base()  # Load the knowledge base

                        # Process each metric
                        for metric in ["Completeness", "Conciseness", "Correctness", "Security", "Readability"]:
                            # Generate the prompt for each metric
                            prompt = generate_prompt(original_code, refactored_code, metric, "Poor REST API Design", knowledge_base)

                            # Send the prompt to LLM for processing
                            response = client.responses.parse(
                                model="gpt-5.2",  # Replace with your model id
                                input=[{"role": "user", "content": prompt}],
                                text_format=CodeProbabilities,
                            )

                            # Get the probabilities from the LLM's response
                            event = response.output_parsed
                            probabilities = json.loads(event.model_dump_json())
                            original_code_probabilities = json.loads(probabilities.get("original_code_probabilities"))
                            refactored_code_probabilities = json.loads(probabilities.get("refactored_code_probabilities"))

                            # Calculate the percentage increase
                            percentage_increase = calculate_weighted_score_and_percentage_increase(
                                original_code_probabilities, refactored_code_probabilities, metric_changes, metric
                            )

                            # Store the result in Metric_Changes for the current metric
                            metric_changes[metric] = percentage_increase
                    # for other_metric in ["Linting", "avg_halstead_change","codeBLEU", "mccabe_change"]
                    linting_ressult = evaluate_code_with_linting(original_code, refactored_code)
                    linting_score = calculate_metric_changes(linting_ressult.get("original_code_score"), linting_ressult.get("refactored_code_score"))
                    print("--------------linting_score:"+str(linting_score))
                    metric_changes["Linting"] = linting_score
                    complexity_change_result = calculate_complexity_changes(original_code, refactored_code)
                    complexity_evaluation = MetricEvaluation(
                        metric=metric,
                        score=None,
                        probabilities=complexity_change_result
                    )
                    complexity_change = calculate_complexity_change(complexity_evaluation)
                    print("-----------complexity_change:")
                    print(complexity_change)
                    metric_changes["avg_halstead_change"] = complexity_change.get("avg_halstead_change")
                    metric_changes["mccabe_change"] = complexity_change.get("mccabe_change")
                    avg_bleu = evaluate_code_with_bleu_multi(original_code, refactored_code,target_annotations={"RestController", "Controller", "Service"}, average_mode="matched_only")
                    metric_changes["codeBLEU"] = avg_bleu
                    print("-----------avg_bleu:")
                    print(avg_bleu)
                    # After processing all metrics, update the line and write it to the output file
                    output_file.write(json.dumps(json_data) + "\n")
                    print(f"Processed Metric Changes for line: {json_data.get('id', 'N/A')}")

                else:
                    # If "Metric_Changes" is not empty, write the line directly to the output file
                    output_file.write(line)
                    print(f"Skipped processing for line: {json_data.get('id', 'N/A')} as Metric_Changes is not empty.")

            except Exception as e:
                raise
                print(f"Error processing line: {line.strip()} with error {e}")
                metric_changes["Linting"] = 0.0
                output_file.write(line)  # Write the incomplete line as-is
    print(f"Processing completed. Updated data has been saved to {output_file_path}")


input_file_path = 'refactor_crud_generate_Qwen_FF_Policy.jsonl'  # Update with your actual JSONL file path
output_file_path = 'processed_metrics_all_crud_policy.jsonl'  # Define the output file path

tp_reduced_lines = []
print(len(tp_reduced_lines))
process_jsonl_file(input_file_path, output_file_path, tp_reduced_lines)

