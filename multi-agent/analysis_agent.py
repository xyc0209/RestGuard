import time
import numpy as np
import requests
from flask import Flask, request
import json
import os
import openai
import re
from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec

app = Flask(__name__)

client = OpenAI(
  base_url=os.getenv("OPENAI_BASE_URL", "https://xxx"),
  api_key=os.getenv("OPENAI_API_KEY", ""),
)
# Load the knowledge base (stores descriptions and characteristics of smell types)
def load_knowledge_base(file_path='knowledge_base.json'):
    with open(file_path, 'r') as f:
        return json.load(f)

# Generate embedding vector
def generate_openai_embedding(text):
    client = openai.OpenAI(
        api_key=os.getenv("OPENAI_API_KEY", ""),  # Replace with your key generated from AiHubMix
        base_url=os.getenv("OPENAI_BASE_URL", "https://xxx")
    )

    response = client.embeddings.create(
        input=text,
        model="text-embedding-ada-002"
    )
    embedding = response.data[0].embedding
    # Normalize the embedding vector
    normalized_embedding = embedding / np.linalg.norm(embedding)
    return normalized_embedding.tolist()  # Correctly extract the embedding vector


def upsert_smell_types_to_pinecone(index, knowledge_base):
    vectors = []
    for record in knowledge_base:
        for smell_type, details in record.items():
            print(smell_type)
            print(details)
            # Vectorize the smell type name
            vector = generate_openai_embedding(smell_type)

            # Add to the Pinecone vector database
            vectors.append((
                smell_type,  # Use the smell type name as the ID
                vector,      # The vector
                {"smell_type_name": smell_type}  # Metadata
            ))

    # Batch upsert the vector data
    index.upsert(vectors)
    print("Smell types upserted to Pinecone.")

def analyze_code_for_smell(smell_type, code_snippet, knowledge_base):
    if not smell_type:
        return "No smell type found in the query."
    instruction = generate_instruction(smell_type, knowledge_base, code_snippet)
    if instruction:
        print('-----------prompt---------')
        print(instruction)
        return instruction

    return f"Failed to generate instruction for {smell_type}."

# Generate the prompt for smell detection
def generate_instruction(smell_type, knowledge_base, code_snippet):
    for record in knowledge_base:
        for key, details in record.items():
            if smell_type.lower() == key.lower():
                instruction = {
                    "Instruction": [
                        "You are a software engineering expert with specialized knowledge in microservices architecture, system evolution, and automated refactoring.",
                        "Microservice bad smells refer to poor practices or techniques introduced during the design and development of microservices.",
                        f"{smell_type} exhibits the following characteristics:",
                        {str(i+1): char for i, char in enumerate(details["characteristics"].values())},
                        f"Please analyze the following microservice code snippet and determine if it exhibits the {smell_type} smell.",
                        "If present, analyze it according to the following thought chain and propose a reasonable refactoring solution:",
                        {
                            "1": "Identify the smell: How does this code snippet exhibit Poor REST API Design? In what ways does it violate best practices in microservices architecture?",
                            "2": "Analyze the impact: What negative effects does this smell have on the system? (e.g., maintainability, scalability, coupling, performance, etc.)",
                            "3": "Determine the optimal refactoring solution: Eliminate the smell with minimal cost while ensuring functional integrity."
                        },
                        "OUTPUT FORMAT CONSTRAINTS:",
                        "1) Return a SINGLE JSON object only. The JSON must be pretty-printed with newlines and indentation (2 spaces).",
                        "2) Field names must match exactly. Content must be in English.",
                        "3) For each API, output either:",
                        "   a) If refactoring is needed: {\"Output\":{\"detected\":\"True\",\"issue\":\"...\",\"impact\":\"...\",\"solution\":\"...\"}}",
                        "   b) If refactoring is NOT needed: {\"Output\":{\"detected\":\"False\",\"Reason\":\"...\"}}",
                        "4) The 'solution' field must contains high-level refactoring steps. Each step should be concise, imperative, and without redundant explanation."
                    ],
                    "Input":
                        {
                            f"Code before refactoring": code_snippet
                        }
                }
                return instruction
    return None

# Use Pinecone to query the most relevant smell type
def query_pinecone_for_smell_type(smell_type, index):
    query_vector = generate_openai_embedding(smell_type)  # Generate the embedding vector for the query

    # Query the Pinecone index to get the most relevant smell type
    result = index.query(
        vector=query_vector,      # Query vector
        top_k=1,                  # Retrieve the top 1 match
        include_metadata=True     # Include metadata
    )
    print('--result---')
    print(result)
    # Return the metadata of the most relevant smell type
    if result['matches']:
        return result['matches'][0]['metadata']['smell_type_name']
    return None

def get_model_response(req_type, prompt):
    response = query(req_type, json.dumps(prompt))
    answer = strip_code_fence(response).strip()
    answer_data = json.loads(answer)
    prompt["Output"] = answer_data
    return prompt

def query(req_type, prompt):

    url_map = {
        "detect": "https://u650650-b68a-5e752e46.bjb2.seetacloud.com:8443/v1/chat/detect",
        "refactor_detect": "https://u650650-b68a-5e752e46.bjb2.seetacloud.com:8443/v1/chat/refactor"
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
def strip_code_fence(text: str) -> str:
    """
    If the text is enclosed in ```json ... ``` or ``` ... ```, extract the content inside;
    otherwise, return it as is.
    """
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else text


@app.route('/analyze', methods=['POST'])
def analyze_code():
    # Get the JSON data from the request
    data = request.get_json()
    smell_type = data.get("smell_type")
    code_snippet = data.get("code_snippet")
    knowledge_base = load_knowledge_base()  # 加载知识库
    prompt = analyze_code_for_smell(smell_type, code_snippet, knowledge_base)
    print('----------PROMPT----------')
    print(prompt)
    get_model_response("detect", prompt)
    return_data = json.dumps(prompt)
    print(return_data)
    # Return the cleaned response
    return return_data

if __name__ == '__main__':
    app.run(port=5006)
