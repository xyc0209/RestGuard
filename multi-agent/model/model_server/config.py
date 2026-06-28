CONFIG = {
    "base_model_path": "/root/autodl-tmp/Qwen/Qwen2___5-Coder-14B-Instruct", # Qwen
    # "base_model_path": "/root/autodl-tmp/AI-ModelScope/CodeLlama-13b-Instruct-hf", # CodeLlama
    # "base_model_path": "/root/autodl-tmp/deepseek-ai/DeepSeek-Coder-V2-Lite-Instruct", # DeepSeek
    "adapters": {
        "detect": "/root/autodl-tmp/LlamaFactory-0.9.3/saves/Qwen2.5-Coder-14B-Instruct/lora/detect",
        "refactor": "/root/autodl-tmp/LlamaFactory-0.9.3/saves/Qwen2.5-Coder-14B-Instruct/lora/refactor",
    },
    "model_name": "Qwen2.5-Coder-14B-Instruct",
    "template": "qwen",
    "host": "0.0.0.0",
    "port": 6406,
    "max_new_tokens": 8192,
    "temperature": 0.1,
    "top_p": 0.9,
}