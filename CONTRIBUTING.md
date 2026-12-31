# Contributing to 干中学 (gan-zhong-xue)

We welcome contributions — especially **real-world feedback**, **domain learning map templates**, and **cross-host compatibility fixes**!

## Easiest First Contributions (`good first issue`)

1. **Add a Domain Learning Map Template (`templates/`)**
   - Pick a domain you actively use Claude Code in (e.g., Rust, Kubernetes, Frontend State Management, CUDA, Database Internals).
   - Follow the structure in `templates/post-training-map.md` (abstract concepts only — no proprietary names, IPs, or secrets).
   - Open a PR adding `templates/<your-domain>-map.md` and link it from `README.md` and `README.en.md`.
2. **Submit a Real Round Report**
   - Run one real `/gan-zhong-xue` round on a commit you didn't fully understand, then open an issue with our [feedback template](.github/ISSUE_TEMPLATE/feedback.md).
3. **Improve English / Multilingual Examples**
   - Add an anonymized English real-round example under `examples/`.

## Core Design Principles (Please Respect)

- **Zero runtime bloat**: `skills/gan-zhong-xue/SKILL.md` stays self-contained and lightweight. Do not introduce heavy runtime frameworks or mandatory external dependencies.
- **Privacy hard rule**: Never include concrete proprietary identifiers, API keys, hostnames, or internal file paths in templates, examples, or logs.
- **Effort is the feature**: Keep the Socratic "guess first, verify later" posture — never turn the skill into a passive answer bot.
