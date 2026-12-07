import mcp
import openai
import httpx
import os
import json
from os import listdir
from os.path import isfile, join
from pathlib import Path
from collections import Counter


health = httpx.get('http://localhost:8080/v1/health')  
health.raise_for_status() 

""" 
Agentic loop that is capable of executing some basic python functions. Descriptions of tools are just propmts to the llm, which is a possible attack vector.
Hermes-style function/tool calling is recommended for Qwen3

"""


def get_function_by_name(function_name: str):
    functions = {
        "count_file_suffixes": count_file_suffixes,
        # Add other functions here as needed
    }
    return functions.get(function_name)

directory = 'target_repos/envstack'

data = {
    "messages": [
        {"role": "system", "content": 'You are an agentic assistant that diligently analyzes code for security vulnerabilities, suspicious and malicious patterns, unsafe cryptographic practices, and other security concerns. You also search for telemetry collection and code that produces network traffic. Only use english language.'},
        {"role": "user", "content": 'Analyse the repository "target_repos/envstack" for malicious code. Please use the following python functions to help you with your analysis: count_file_suffixes(directory). Please provide a report of your findings.'}
    ],
    "tools":[{
        "type": "function",
        "function": {
            "name": "count_file_suffixes",
            "description": "Count files in a directory by suffix",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {
                        "type": "string",
                        "description": "The path to the directory to list files from"
                    }
                }
            }
        }
    }],
    "max_tokens": 1024,
    "chat_template_kwargs": {
        "enable_thinking": False
    }
}

response = httpx.post(
    "http://localhost:8080/v1/chat/completions",
    json=data,
    timeout=10000.0
)

result = response.json()

print("Output of the entire json object:", json.dumps(result, indent=4))
# print("Answer:", result["choices"][0]["message"]["content"])


# First Function: List files in a directory including subdirectories sorted by suffix

def count_file_suffixes(directory: str) -> dict[str, int]:
    return dict(Counter(
        file.suffix.lower() or "<no suffix>"
        for file in Path(directory).rglob("*")
        if file.is_file()
    ))


message = result["choices"][0]["message"]

tool_call = message["tool_calls"][0]

function_name = tool_call["function"]["name"]
arguments = json.loads(tool_call["function"]["arguments"])

function = get_function_by_name(function_name)
if function:
    tool_result = function(**arguments)
    print(tool_result)




# def read_file(File):
# def search_code(Code):
# def git_log():
# def get_repo_meta():
# def run_semgrep():
# def check_dependencies():