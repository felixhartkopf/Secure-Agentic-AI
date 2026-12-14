# Journal

## Day 1 – 2026-12-02: Inference setup

### Done
- Compared LLM inference engines: vLLM, Ollama and llama.cpp server.
- Set up the HP ZBook Fury 15 G7 (i7-10850H, 32 GB RAM, Quadro T2000 with 4 GB VRAM) as an inference server: installed the NVIDIA driver and CUDA toolkit, verified with `nvidia-smi`, built llama.cpp with CUDA support.
- Running Qwen3.6-35B-A3B (Q4_K_S, [GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF)) with `llama-server` on the ZBook, bound to localhost. Accessing it from my developing laptop via an SSH tunnel (local port forwarding).
- Functionality was verified via `curl --request GET  --url http://localhost:8080/v1/health`

### Decisions
- **llama.cpp server instead of vLLM:** vLLM is optimised for high-throughput serving on GPUs with plenty of VRAM. A 4 GB GPU cannot hold a useful model, whereas llama.cpp splits a model between GPU and system RAM.
- **llama.cpp server instead of Ollama:** Ollama uses llama.cpp under the hood but hides many settings behind defaults. I need direct control over the GPU/RAM split of the MoE experts, context size, parallel slots and sampling, plus a pinned model file and build for
  reproducible measurements.
- **Qwen3.6-35B-A3B:** a mixture-of-experts model that activates only about 3B parameters per token. It runs acceptably on CPU-heavy hardware while being far stronger than small dense models. According to Qwen, it is tuned for coding and agentic tasks ([blog](https://qwen.ai/blog?id=qwen3.6-35b-a3b)).
- **Security:** the model endpoint is not exposed on the network; it is only reachable
  through the SSH tunnel.


## Day 2 – 2026-12-05: LLM client and evaluation fixtures

### Done
- Explored the [llama.cpp server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) HTTP API and its parameters from Python, writing a minimal client by hand to learn the functionality from scratch.
- Connected to the LLM server and compared token usage and response time, with and without reasoning.
- Generated the evaluation fixtures with claude code: seven small repositories under `target_repos/` that embed realistic vulnerabilities and inert malicious example code, built by a deterministic generator (`fixtures/generate_repos.py`) and covered by a pytest acceptance suite. See `fixtures/README.md` for the corpus and safety rules.

### Decisions
- **httpx instead of a vendor SDK (e.g. the OpenAI library):** keeps the client dependency-light and lets me see the raw requests and responses while learning the API.
- **Build the harness from scratch** instead of relying on a ready-made one, then compare against ready-to-use harnesses afterwards.


## Day 3 – 2026-12-07: Starting with the agentic loop from scratch

### Done
- Studied Hermes-style function/tool calling (the format Qwen3 is tuned for) and chose it for the loop. (https://www.alibabacloud.com/help/en/model-studio/qwen-function-calling)
- Wrote the first tool as a plain Python function (`count_file_suffixes(directory)`), described it in the request's `tools` schema so the prompt advertises it, and let the model decide when to call it.
- Closed the loop end to end against the local llama.cpp server: prompt in → the server returns a `tool_call` → I parse the arguments and execute the function, here on `target_repos/envstack`.

### Notes
- Tool descriptions are just text in the prompt, so they are themselves an attack surface — a malicious repo could try to steer them. Worth keeping in mind as I add the next tools.


## Day 4 – 2026-12-08: OpenCode and first analysis functions

### Done
- Installed OpenCode as a ready-to-use harness and configured Qwen3.6 as a locally available model.
- Played around with OpenCode and defined some agents, e.g. one that reviews each of my commits to this project for issues and sensitive information.
- Started to add some functions (read_file, search_code) the agent can use to evaluate a repository.
- Requested access to and downloaded the Backstabber's Knife Collection dataset.

### Decisions
- OpenCode as a ready-to-use harness.


## Day 5 – 2026-12-10: Analysis tools and sandbox architecture

### Done
- Implemented, with Claude, more Python functions that the agent can access as tools during the analysis (find_references, git_log, git_blame, git_diff, get_repo_meta, check_dependencies, get_file_hash, get_file_metadata).
- Implemented wrappers through which the agent can execute ready-to-use tools (Semgrep, strings, VirusTotal, FLOSS, capa, YARA).
- Planned the final architecture, i.e., where the real-world repositories should be cloned, how the agent will access them, etc.

### Decisions
- Functions (get_file_metadata, git_diff, git_blame, git_log, etc.) and tools to execute (strings, VirusTotal, FLOSS, capa, YARA).
- Microsandbox is used to clone the repository being examined locally. Microsandbox provides hardware-level isolation (microVMs) and already comes with an agentic interface, which allows the agent to create a sandbox as a tool: **Agent → Python Tool → Microsandbox SDK → Isolated MicroVM → Git Clone → Agent analyses the repo leveraging the other tools → Redacted JSON Results → Sandbox Cleanup → AI Agent → Security Report**
