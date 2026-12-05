# Current Limitations & Research Boundaries

IntelliBid is an academic decision-support prototype. The following boundaries are documented transparently:

1. **Decision Support Only (No Auto-Award):** IntelliBid surfaces financial, technical, eligibility, and risk findings with source citations; final contract award authority always remains with human evaluators.
2. **Local Hardware Throughput:** Running `qwen3:4b` on a consumer GPU (RTX 3050, 6 GB VRAM) yields ~`19.48s` median prompt latency (`288.46s` cold vs `0.2954s` warm cache on benchmarked tasks). Larger concurrent workloads require server-grade GPUs and batched inference.
3. **Model Size Ceiling:** `qwen3:14b` and larger models were not benchmarked due to 6 GB VRAM limits.
4. **No Built-in Authentication / Cloud Hosting:** The application runs locally for a single evaluator without user login, RBAC, or public cloud deployment.
5. **Binary Server-Side Exports:** Browser print-to-PDF (`Printable Evaluation Report`) is implemented; server-side binary PDF/XLSX export packages remain planned for Phase 4.
6. **Dataset & Benchmark Scope:**
   - Real-world validation (`JSBCCL/65/2026-27`) used public issuer documents and a blank employer BOQ template (`BOQ_164128.xls`), as real competing contractor bids are confidential.
   - Multi-contractor end-to-end demonstrations use clearly labeled synthetic contractor submissions.
   - Passing automated software tests (`pytest` / `Vitest`) verifies system correctness, not a universal AI accuracy percentage.
   - Small development benchmarks (`n=4` retrieval dev set) and `FakeLLMClient` 25-contractor orchestration tests do not establish live large-scale throughput.
