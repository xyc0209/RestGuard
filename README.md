# RestGuard: Automated Detection and Refactoring of REST API Smells in Microservices via Multi-Agent LLM Collaboration

## 📌 Overview

RestGuard is a multi-agent LLM framework for detecting and refactoring REST API smells in Java Spring/SpringCloud microservice systems. It currently supports:

- **Poor REST API Design**
- **CRUDY Interface**

It provides an end-to-end pipeline:
**Detection → Policy Enhancement → Refactoring → Assurance (Validation & Evaluation)**

---

## 🧠 Architecture

RestGuard contains five cooperating agents:

- **Analysis Agent** (`analysis_agent.py`): detects the requested REST API smell and returns structured evidence.
- **Policy Agent** (`policy_agent.py`): maps the detected issue and repair steps to REST API policies and fix intents.
- **Refactor Agent** (`refactor_agent.py`): generates refactored code. It now supports both normal policy-guided refactoring and direct-prompt repair mode for assurance loops.
- **Assurance Agent** (`assurance_agent.py`): runs post-refactoring validation loops and quality scoring.
- **Coordinator Agent** (`coordinator_agent.py`): orchestrates the full end-to-end fail-safe workflow.

The Assurance Agent uses `behavior_consistency_checker_direct_main.py` for behavior consistency checking.

---

## End-to-End Workflow

The Coordinator Agent implements the following workflow:

```text
User input
  -> Analysis Agent detects the target smell
  -> Policy Agent enhances the detection result
  -> Refactor Agent refactors the smell
  -> Analysis Agent re-checks whether the same smell remains
  -> repeat Policy -> Refactor -> Analysis up to 3 remediation iterations
  -> if the target smell is removed, call Assurance Agent
  -> Compilation validation loop
  -> Behavior consistency validation loop
  -> Other-smell validation loop
       - skipped for Poor REST API Design
       - for CRUDY Interface, checks whether Poor REST API Design is introduced
  -> Quality Scorer
  -> return detection result, validated code, assurance summary, and quality summary
```

### Fail-safe behavior

RestGuard returns no refactored code in the following cases:

1. The target smell is still detected after three remediation iterations.
2. The compilation validation loop exceeds the repair budget.
3. The behavior consistency validation loop exceeds the repair budget.
4. The other-smell validation loop exceeds the repair budget.

In these cases, the response contains only the first Analysis Agent output for the user's original code.

---

## Agent Prompts and Interfaces

This section keeps the prompt construction used by the core agents. The Assurance Agent is not a replacement for the Analysis/Policy/Refactor workflow; it is invoked only after the target smell has been removed by the remediation loop.

### Analysis Agent

Endpoint:

```text
POST http://localhost:5006/analyze
```

Input:

```json
{
  "smell_type": "Poor REST API Design | CRUDY Interface",
  "code_snippet": "<Java Spring Controller or Controller+Service code>"
}
```

Prompt structure:

```json
{
  "Instruction": [
    "You are a software engineering expert with specialized knowledge in microservices architecture, system evolution, and automated refactoring.",
    "Microservice bad smells refer to poor practices or techniques introduced during the design and development of microservices.",
    "<target smell> exhibits the following characteristics:",
    {"1": "<smell rule 1>", "2": "<smell rule 2>", "...": "..."},
    "Please analyze the following microservice code snippet and determine if it exhibits the <target smell> smell.",
    "If present, analyze it according to the following thought chain and propose a reasonable refactoring solution:",
    {
      "1": "Identify the smell and explain how the code violates the target smell rules.",
      "2": "Analyze the impact on maintainability, scalability, coupling, performance, or evolution.",
      "3": "Determine the optimal refactoring solution with minimal cost while preserving functionality."
    },
    "OUTPUT FORMAT CONSTRAINTS:",
    "Return a SINGLE JSON object only.",
    "If refactoring is needed: {\"Output\":{\"detected\":\"True\",\"issue\":\"...\",\"impact\":\"...\",\"solution\":\"...\"}}",
    "If refactoring is not needed: {\"Output\":{\"detected\":\"False\",\"Reason\":\"...\"}}"
  ],
  "Input": {
    "Code before refactoring": "<input code>"
  }
}
```

Output:

```json
{
  "Output": {
    "detected": "True",
    "issue": "<violated rule and concrete evidence>",
    "impact": "<negative effects>",
    "solution": "<high-level refactoring steps>"
  }
}
```

or:

```json
{
  "Output": {
    "detected": "False",
    "Reason": "<why the target smell is not detected>"
  }
}
```

### Policy Agent

Endpoint:

```text
POST http://localhost:5007/policy
```

The Policy Agent enriches the Analysis Agent result with REST API policy identifiers and structured fix intents. It does not re-detect the smell. Instead, it maps the `solution` field to explicit policies such as:

```json
{
  "policy_ids": [
    "R1_METHOD_SEMANTICS",
    "R2_RESOURCE_URI_MODELING"
  ],
  "fix_intents": [
    {
      "policy": "R1_METHOD_SEMANTICS",
      "action": "REMAP_HTTP_METHOD",
      "params": {
        "from": "GET",
        "to": "DELETE",
        "old_endpoint": "/orders/delete/{id}"
      }
    },
    {
      "policy": "R2_RESOURCE_URI_MODELING",
      "action": "RENAME_URI",
      "params": {
        "from": "/orders/delete/{id}"
      }
    }
  ]
}
```

The enhanced result is passed to the Refactor Agent so that code generation is guided by explicit REST API constraints.

### Refactor Agent

Endpoint:

```text
POST http://localhost:5008/refactor
```

Normal policy-guided input:

```json
{
  "smell_type": "Poor REST API Design | CRUDY Interface",
  "Instruction": [],
  "Input": {
    "analysis": {
      "detected": "True",
      "issue": "...",
      "impact": "...",
      "solution": "...",
      "policy_ids": [],
      "fix_intents": []
    },
    "sources": [
      {
        "Code before refactoring": "<code to refactor>"
      }
    ],
    "dependencyContext": []
  }
}
```

Prompt structure:

```json
{
  "Instruction": [
    "You are a software refactoring expert for REST APIs in Java Spring (Spring Boot/Spring Cloud).",
    "Microservice bad smells refer to poor practices or techniques introduced during the design and development of microservices.",
    "<target smell description>",
    "A code snippet exhibits the <target smell> smell if it satisfies at least one of the following rules:",
    {"<rule id>": "<rule text>"},
    "Please only use the provided Analysis to decide what to change. Do not re-judge whether this smell exists.",
    "Refactor with minimal necessary changes to eliminate the smell while preserving behavior and security logic.",
    "Return only the final JSON object.",
    "The JSON object must have this schema: { \"Output\": { \"Code after refactoring\": \"<FULL_SOURCE_CODE>\" } }",
    "Do not output anything else. No explanations, no comments, no metadata.",
    "If \"detected\" is \"False\", keep the \"Code after refactoring\" unchanged, identical to \"Code before refactoring\"."
  ],
  "Input": {
    "analysis": "<Analysis Agent output, optionally enhanced by Policy Agent>",
    "sources": [
      {
        "Code before refactoring": "<code to refactor>"
      }
    ],
    "dependencyContext": "<project context, such as related service/interface/repository/entity snippets>"
  }
}
```

Output:

```json
{
  "Output": {
    "Code after refactoring": "<full refactored code>"
  }
}
```

Direct-prompt repair mode:

```json
{
  "direct_prompt": {
    "Instruction": [
      "<assurance feedback mode instructions>"
    ],
    "Input": {
      "analysis": {},
      "sources": [
        {
          "Code before refactoring": "<latest failed code>"
        }
      ],
      "dependencyContext": [],
      "originalCodeBeforeAnyRefactoring": "<original code>",
      "assuranceFeedback": {
        "stage": "compilation_validation | behavior_consistency_validation | other_smell_validation",
        "attempt_index": 0,
        "failure_info": {}
      }
    }
  }
}
```

This mode is used only inside Assurance Agent loops. It asks the Refactor Agent to repair the latest failed code with minimal changes, while preserving target-smell removal, compilability, and behavior consistency.

### Assurance Agent

The Assurance Agent exposes:

```text
POST http://localhost:5009/assure
```

Input fields:

```json
{
  "smell_type": "Poor REST API Design | CRUDY Interface",
  "original_code": "<code before refactoring>",
  "refactored_code": "<target-smell-free code generated by Refactor Agent>",
  "initial_analysis": {"Output": {"detected": "True", "issue": "...", "impact": "...", "solution": "..."}},
  "compile_request": {},
  "dependencyContext": []
}
```

Output when accepted:

```json
{
  "accepted": true,
  "final_code": "<validated refactored code>",
  "compile_summary": {},
  "behavior_summary": {},
  "other_smell_summary": {},
  "quality_summary": {}
}
```

Output when rejected:

```json
{
  "accepted": false,
  "failure_stage": "compilation_validation | behavior_consistency_validation | other_smell_validation",
  "failure": {}
}
```

### Validation loops

- **Compilation validation loop**: calls the configured compile service. If compilation fails, Maven output is summarized when an OpenAI-compatible API key is configured, and the Refactor Agent is asked to repair the code.
- **Behavior consistency validation loop**: checks Controller-to-Service calls, branch/validation preservation, response-body consistency, and Repository/DAO call consistency.
- **Other-smell validation loop**: only runs after CRUDY Interface remediation. It extracts the Controller-level scope and detects whether Poor REST API Design has been introduced. If so, it asks the Refactor Agent to repair the Poor smell and then revalidates compilation and behavior consistency.
- **Quality Scorer**: performs multi-dimensional scoring after all validation loops pass.

---

## Runtime Configuration

The agents use environment variables for service URLs and model endpoints.

```bash
export RESTGUARD_MODEL_DETECT_URL="http://127.0.0.1:6406/v1/chat/detect"
export RESTGUARD_MODEL_REFACTOR_URL="http://127.0.0.1:6406/v1/chat/refactor"

export RESTGUARD_ANALYSIS_AGENT_URL="http://localhost:5006/analyze"
export RESTGUARD_POLICY_AGENT_URL="http://localhost:5007/policy"
export RESTGUARD_REFACTOR_AGENT_URL="http://localhost:5008/refactor"
export RESTGUARD_ASSURANCE_AGENT_URL="http://localhost:5009/assure"

export RESTGUARD_COMPILE_URL="http://localhost:8080/code-patch/apply"
export RESTGUARD_MCP_SCORE_TOOL_URL="http://127.0.0.1:8086/mcp"

export RESTGUARD_MAX_REMEDIATION_ITERATIONS=3
export RESTGUARD_MAX_VALIDATION_REPAIRS=3
export RESTGUARD_USE_LLM_FOR_BEHAVIOR=true

export OPENAI_API_KEY="<your-openai-compatible-api-key>"
export OPENAI_BASE_URL="https://aihubmix.com/v1"
```

`compile_request` is forwarded to the compilation service together with the current `code` field. If your compile service requires project-specific fields such as project path, target file, module, or patch mode, include them in `compile_request` in the Coordinator request.

---

## Launch Order

Start the model server and auxiliary services first, then launch agents:

```bash
# 1. model server
cd RestGuard/multi-agent/model/model_server
python app.py

# 2. quality metric service if used
cd RestGuard/EvaluateLLM/target
java -jar EvaluateLLM.jar

# 3. agents
cd RestGuard/multi-agent
python analysis_agent.py
python policy_agent.py
python refactor_agent.py
python assurance_agent.py
python restGuard_mcp_server.py
python coordinator_agent.py
```

---

## Coordinator API

```text
POST http://localhost:5005/detect_smell
```

### Structured request

```json
{
  "smell_type": "Poor REST API Design",
  "code": "@PostMapping(\"/addElasticSearchIndexByUid\") public String addElasticSearchIndexByUid(@RequestParam String uid) { ... }",
  "compile_request": {},
  "dependencyContext": []
}
```

### Legacy query request

```json
{
  "query": "Does this code snippet exhibit Poor REST API Design smell? code: @PostMapping(\"/addElasticSearchIndexByUid\") public String addElasticSearchIndexByUid(@RequestParam String uid) { ... }"
}
```

### Successful response

```json
{
  "status": "completed",
  "smell_type": "Poor REST API Design",
  "Detection result": {},
  "Code before refactoring": "<original code>",
  "Code after refactoring": "<validated refactored code>",
  "Target-smell remediation summary": {},
  "Consistency validation summary": {
    "compilation": {},
    "behavior_consistency": {},
    "other_smell": {}
  },
  "Quality evaluation summary": {}
}
```

### Fail-safe response

```json
{
  "status": "target_smell_not_removed | assurance_failed",
  "smell_type": "CRUDY Interface",
  "Code before refactoring": "<original code>",
  "Detection result": {},
  "message": "No refactored code is returned because RestGuard only returns code after target-smell removal and assurance validation pass."
}
```

---

## Project Structure

```text
RestGuard/
├── EvaluateLLM/                  # quality metric service
├── MicroserviceRefactor/         # compilation verification service
├── multi-agent/
│   ├── analysis_agent.py
│   ├── policy_agent.py
│   ├── refactor_agent.py
│   ├── assurance_agent.py
│   ├── coordinator_agent.py
│   ├── behavior_consistency_checker_direct_main.py
│   ├── restGuard_mcp_server.py
│   ├── knowledge_base.json
│   ├── model/
│   └── data/
└── README.md
```

---

## 📦 Dataset Organization

### multi-agent/data/

Stores intermediate and final artifacts generated throughout the pipeline:

- `context/`: dependency context of each samples
- `detect/`: outputs from the detection stage
- `full_data/`: complete dataset for analysis and refactor
- `iteration/`: results related to remediation loop & assurance validator loop
- `policy/`: policy-enhanced analysis results
- `refactor/`: refactored code generated by the Refactor Agent
- `refactor_detect/`: detection results after refactoring
- `score/`: multi-dimensional evaluation results

### multi-agent/model/data/

Datasets used for model development:

- `all/`: complete datasets (detection + refactoring)
- `train/`: datasets used for fine-tuning
- `test/`: datasets used for evaluation




## ⚙️ Training Configuration

The `multi-agent/model/training_args/` directory contains model-specific training configurations:

- `CodeLlama-13b-Instruct-hf/`
- `DeepSeek-Coder-V2-Lite-Instruct/`
- `Qwen2.5-Coder-14B-Instruct/`

## 🚀 Model Serving

The `multi-agent/model/model_server/` directory provides a Flask-based inference service:

- `config.py`: configuration of model paths and runtime parameters
- `model_loader.py`: model and checkpoint loading logic
- `app.py`: HTTP API for inference





## ⚙️ Setup

### Install dependencies (pip)

```
pip install -r requirements.txt
```

### Install environment (conda)

```
conda env create -f environment.yaml
```

>⚠️ Warning: This configuration belongs to the `base` environment. To prevent breaking your Conda installation, **always create a new isolated environment** for your project dependencies.

------

## 🚀 Execution Workflow

### Step 1: Start Model Server

```
cd multi-agent/model/model_server/
```

Modify model paths in `config.py`, then run:

```
python app.py
```


### Step 2: Start Evaluation Microservice (EvaluateLLM)

`EvaluateLLM` is a Spring-based microservice that provides quality metric computation.

Ensure the project has been packaged, then run:

```bash
cd EvaluateLLM/target
java -jar EvaluateLLM.jar
```

### Step 3: Start Compilation Microservice (MicroserviceRefactor)

`MicroserviceRefactor` is a Spring-based microservice that provides compilation validation.

Ensure the project has been packaged, then run:

```bash
cd MicroserviceRefactor/target
java -jar MicroserviceRefactor.jar
```

### Step 4
: Configure API Endpoints

Update `url_map` in the following files:

- `analysis_agent.py`
- `refactor_agent.py`
- `assurance_agent.py`

```
url_map = {
    "detect": "YOUR_URL",
    "refactor_detect": "YOUR_URL"
}
```

------

### Step 5: Launch Agents

Run the following scripts sequentially:

```
python analysis_agent.py
python policy_agent.py
python refactor_agent.py
python assurance_agent.py
python restGuard_mcp_server.py
python coordinator_agent.py
```

------

### Step 6: Send Request

```
POST http://localhost:5005/detect_smell
```

### Example Request

```
{
  "query": "Does this code snippet exhibit Poor REST API Design smell? code: @PostMapping(\"/addElasticSearchIndexByUid\") public String addElasticSearchIndexByUid(@RequestParam(required = true) String uid) { String result = webFeignClient.getBlogByUid(uid); Blog eblog = WebUtils.getData(result, Blog.class); if (eblog == null) { return ResultUtil.result(SysConf.ERROR, MessageConf.INSERT_FAIL); } ESBlogIndex blog = searchService.buidBlog(eblog); blogRepository.save(blog); return ResultUtil.result(SysConf.SUCCESS, MessageConf.INSERT_SUCCESS); }"
}
```

------

## 📊 Evaluation Metrics

### Static Code Metrics

- Lint Score
- Halstead Complexity
- McCabe Complexity

### LLM-based Metrics

- Completeness
- Conciseness
- Correctness
- Readability
- Security

------

## 🎯 Key Features

- Multi-agent collaborative architecture
- Automated REST API smell detection and refactoring
- Policy-guided remediation loop
- Multi-dimensional quality evaluation
- Support for fine-tuned LLM deployment

------

## 📚 Use Cases

- Microservice quality analysis
- REST API design validation
- Automated code refactoring
- AI-assisted software engineering

------

## 📎 Reproducibility

All datasets, models, and code are provided to ensure reproducibility of the experimental results.
