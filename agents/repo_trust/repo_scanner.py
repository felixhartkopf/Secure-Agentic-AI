import mcp
import openai
import httpx
import requests
import json
from os import listdir
from os.path import isfile, join

import tools
from tool_schemas import tool_schema


health = httpx.get('http://localhost:8080/v1/health')  
health.raise_for_status() 

""" 
Agentic loop that is capable of executing some basic python functions. Descriptions of tools are just propmts to the llm, which is a possible attack vector.

Now we have one agent that calls one functions a time. In the final version we will have multiple agents with dedicated subtasks that can call multiple functions in one go.

Hermes-style function/tool calling is recommended for Qwen3. The three main components of this are:
- <tools> — declares available functions.
- <tool_call> — requests execution of a function.
- <tool_response> — returns the execution result.

"""

directory = 'target_repos/envstack'


# The tools the agent may use: their definitions are sent to the model, and only these can be called.
TOOLS = [
    tools.count_file_suffixes, tools.list_files, tools.read_file, tools.search_code, tools.find_references,
    tools.git_log, tools.git_blame, tools.git_diff, tools.get_repo_meta, tools.check_dependencies,
    tools.get_file_hash, tools.get_file_metadata, tools.run_semgrep, tools.run_strings,
    tools.check_virustotal, tools.run_capa, tools.run_floss, tools.run_yara,
]


def get_function_by_name(function_name: str):
    functions = {function.__name__: function for function in TOOLS}
    return functions.get(function_name)

data = {
    "messages": [
        {"role": "system", "content": 'You are an agentic assistant that diligently analyzes code for security vulnerabilities, suspicious and malicious patterns, unsafe cryptographic practices, and other security concerns. You also search for telemetry collection and code that produces network traffic. You may use the following tools to assist you with your analysis. Please provide a concise report of your findings.'}, # Add more information about the function once there are complete
        {"role": "user", "content": (
            'Analyse the repository "target_repos/envstack" for malicious code.\n'
            '- Overview: count_file_suffixes, list_files, get_repo_meta, check_dependencies\n'
        )} # Needs to be adjusted once the loop is finished
    ],
    "tools": [tool_schema(function) for function in TOOLS], # Declare available tools, generated from the type hints and docstrings in tools.py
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
print("Answer:", result["choices"][0]["message"]["content"])


# Agentic loop to process the response and execute functions based on the llm's output


# Model generates a function call and the runtime executes it, then feeds the result back to the model for further reasoning.

message = result["choices"][0]["message"]

tool_call = message["tool_calls"][0]

function_name = tool_call["function"]["name"]
arguments = json.loads(tool_call["function"]["arguments"])

function = get_function_by_name(function_name)
if function:
    tool_result = function(**arguments)
    print(tool_result)


# Multiple tool calling should be possible.

#