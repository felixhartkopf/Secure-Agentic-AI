# Journal

## Day 1 – 2026-12-02: Inference setup

### Done
- Compared LLM inference engines: vLLM, Ollama and llama.cpp server.
- Set up the HP ZBook Fury 15 G7 (i7-10850H, 32 GB RAM, Quadro T2000 with 4 GB VRAM) as an inference server: installed the NVIDIA driver and CUDA toolkit, verified with `nvidia-smi`, built llama.cpp with CUDA support.
- Running Qwen3.6-35B-A3B (Q4_K_S, [GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF)) with `llama-server` on the ZBook, bound to localhost. Accessing it from my developing laptop via an SSH tunnel (local port forwarding).

### Decisions
- **llama.cpp server instead of vLLM:** vLLM is optimised for high-throughput serving on GPUs with plenty of VRAM. A 4 GB GPU cannot hold a useful model, whereas llama.cpp splits a model between GPU and system RAM.
- **llama.cpp server instead of Ollama:** Ollama uses llama.cpp under the hood but hides many settings behind defaults. I need direct control over the GPU/RAM split of the MoE experts, context size, parallel slots and sampling, plus a pinned model file and build for
  reproducible measurements.
- **Qwen3.6-35B-A3B:** a mixture-of-experts model that activates only about 3B parameters per token. It runs acceptably on CPU-heavy hardware while being far stronger than small dense models. According to Qwen, it is tuned for coding and agentic tasks ([blog](https://qwen.ai/blog?id=qwen3.6-35b-a3b)).
- **Security:** the model endpoint is not exposed on the network; it is only reachable
  through the SSH tunnel.
