[English](README.en.md) | [中文](README.md)

# 干中学 (Learning by Doing)

> **Cures vibe-coding: your shipped output keeps growing, but your understanding doesn't keep up.**
>
> A Claude Code skill that turns real AI-shipped changes you were present for into durable understanding — via Socratic probing, a cold-reading sub-agent, and a persistent local understanding map (`~/.gan-zhong-xue/map.md` + `map.jsonl`).

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Claude Code Plugin](https://img.shields.io/badge/Claude%20Code-Plugin%20Marketplace-black)](#try-it-in-30-seconds)
[![Domain Checklists](https://img.shields.io/badge/Domain%20Checklists-3%20Included-green)](#fork--domain-reference-checklists)

![gan-zhong-xue demo — Socratic probing on a real diff, surfacing blind spots, and updating the local understanding map](assets/demo.gif)

You ship fast with Claude Code. Some of what you shipped, you let the AI do hands-off and never truly understood — even though it explained while working. This skill doesn't re-explain. It is a **cognitive gym, not an answer bot.** It makes you guess first, pushes you to think, and doesn't hand you the answer — **the effort is the feature, not a bug.**

> The skill body is authored in Chinese (including its philosophy anchors like *绝知此事要躬行* / "to truly know it, you must do it yourself"). Claude follows those rules in any language — **talk to it in English, and it runs the entire session in English.**

---

## Try It in 30 Seconds

```bash
/plugin marketplace add ly8427/gan-zhong-xue
/plugin install gan-zhong-xue@gan-zhong-xue
```

Then, mid-task or after a commit — **three ways to trigger** (most → least reliable):

- **Most reliable**: type `/gan-zhong-xue` (slash commands match the ASCII name only)
- **Natural**: say something specific: *"help me actually understand what you just did"* / *"I can't explain this commit"*; mid-task works too: *"wait, I didn't follow that step"* / *"why did you change it this way"*
- ⚠️ Vague *"I don't get it, explain"* may not trigger — the skill targets understanding a **real change you were part of**, not generic codebase Q&A.

Pair it with a **strong model** (Opus-class recommended) so probing stays sharp instead of dumping walls of text. And **say "I don't know" honestly** — bluffing only corrupts your understanding map.

---

## How Is This Different from Asking AI to Explain a Repo?

| Dimension | Generic AI Explanation | 干中学 (`/gan-zhong-xue`) |
|---|---|---|
| Posture | Spoon-feeds answers; illusion of competence | Forces you to predict first, exposes blind spots on your real diff |
| Persistence | Ephemeral chat history | Cross-session local map (`~/.gan-zhong-xue/map.md` + `map.jsonl`) |
| Verification | None | Timestamps + "pending re-verification" falsified by future behavior |
| Bias Isolation | Same conversation leaks answers | **Cold sub-agent** without chat history prevents author blind spots |

**Two Modes**:
- **Steer** (mid-task): pause and interrogate a step before the AI digs into the wrong direction.
- **Learn** (post-commit): close the gap on what you just shipped.

---

## Fork & Domain Reference Checklists

`templates/` includes 3 **domain concept reference checklists / seed guides** for common vibe-coding blind spots. **Important:** these files are **reference checklists — they are NOT auto-loaded by the skill on startup** (do not simply copy them into `~/.gan-zhong-xue/` expecting auto-initialization). Instead, reference a checklist item while running `/gan-zhong-xue` on a real commit; after the round finishes, the skill itself appends the verified abstract node into `~/.gan-zhong-xue/map.md` (detailed notes) and `~/.gan-zhong-xue/map.jsonl` (structured index):

- **[Model Post-Training Checklist](templates/post-training-map.md)**: SFT loss masking, LoRA scaling, DPO `beta`, GRPO group advantage, RLVR verifier anti-hacking, and eval leakage.
- **[C++ & Systems Engineering Checklist](templates/cpp-systems-map.md)**: ownership/lifetimes, memory ordering, CMake ABI boundaries, async backpressure, and cache layout.
- **[AI Agent & MCP Engineering Checklist](templates/agent-engineering-map.md)**: protocol-level enforcement vs. prompt etiquette, cold-context isolation, idempotency, and sandbox boundaries.

PRs for new domain checklists are very welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Privacy Boundary (Persistence Layer vs. LLM Inference)

Designed to run on **real work code** — please note the exact boundary between local persistence and model inference:
- **Local persistence (`~/.gan-zhong-xue/`)**: `map.md`, `map.jsonl`, and `pending.md` are stored **strictly on local disk** (`chmod 700`), with zero telemetry or upload by the skill itself. Concrete identifiers (chip models, register addresses, IPs, secrets, company/product names, internal paths) are **strictly forbidden** in persisted notes — only abstracted concepts are recorded.
- **Underlying LLM inference**: Because this is a Claude Code skill operating on your real diffs, prompts and code context in your active session are still processed by whichever model provider you configured in Claude Code. Follow your organization's policy for sending code to that provider.

---

## Feedback & Further Reading

After running one round, please open an issue using the [feedback template](.github/ISSUE_TEMPLATE/feedback.md) — especially the line *"What I hadn't realized about this change was ___"*.

- [中文说明](README.md)
- [Real round example](examples/real-round-1.md)
- [Design notes](docs/design.md)
- [Contributing](CONTRIBUTING.md)

## License

[MIT](LICENSE)
