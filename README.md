# leanrea

**One 8 KB skill file that does what [REA](https://github.com/morluto/rea) does: no MCP server, no 207 tools, no setup.**

REA (Reverse Engineer Anything) puts an MCP layer between your agent and tools it can already use: asar, otool, nm, `go version -m`, jadx, apktool, Ghidra, tshark, binwalk, sqlite3. leanrea drops that layer. It tells the agent which command is fastest for each kind of target, gives it ready-to-paste recon commands, and lists the traps that REA's code handles for you. The agent then runs the real tools itself.

|  | REA 6.5.0 | leanrea |
|---|---|---|
| What gets installed | 25 MB npm package + MCP server | one `SKILL.md` |
| Instructions | 23.5 KB skill + 48.8 KB references | 8 KB |
| Tools added to the agent | 207 (3.35 MB of definitions) | 0 (uses Bash) |
| Context for "Reply OK", all tools loaded | 400.7k tokens, $1.60 | 34.5k tokens, $0.09 |

## Benchmark

Claude Code headless (`claude -p`), Sonnet 5.5, macOS arm64. 4 reverse-engineering tasks × 3 reps × 3 arms, with the arms run side by side. Answers are graded against hand-made keys.

| arm | total wall time | cost | turns | tokens | score |
|---|---|---|---|---|---|
| **leanrea** | **388 s** | **$2.17** | **55** | **2.40 M** | 74/75 |
| no skill | 479 s | $2.21 | 81 | 3.11 M | 67/75 (one refusal) |
| REA (MCP + its skill) | 627 s | $3.36 | 124 | 5.93 M | 75/75 |

Against REA, leanrea had **38% less wall time, 35% lower cost, 56% fewer turns and 60% fewer tokens, at the same accuracy**. Its one partial miss named an older IPC channel instead of the v2 one (both channels exist).

The tasks:
- **electron**: trace a feature through a real Electron app's app.asar (native function → main-process class → IPC channels).
- **native**: inventory the exports, a TCC permission check and the single-instance lock of that app's native addon (`.node`).
- **go**: toolchain and dependency versions of a stripped `gh` binary.
- **deep**: from disassembly alone, the exact socket path format, wire protocol and peer authentication of that lock.

The same operation run through REA's CLI vs the raw command:

| operation | REA | raw |
|---|---|---|
| Go build info | 0.56 s | `go version -m`: 0.06 s |
| Mach-O overview | 3.32 s | otool + dyld_info + nm: 0.04 s |
| Electron app analysis (real desktop app) | fails on asar integrity until you pass a flag, then **47.9 s and 140 MB of JSON** | asar extract + `rg -uu`: 4.8 s, 24 KB |

Full tables, the context-overhead runs and caveats: [bench/BENCHMARK.md](bench/BENCHMARK.md). Raw per-run metrics: [bench/results/final.jsonl](bench/results/final.jsonl).

**Caveats:**
- Only 3 reps per cell, one model, one machine.
- REA was tested in its best case: Claude Code's deferred tool search loads MCP tools on demand. Agents that load every tool pay the 400k-token row.
- Ghidra, Hopper and jadx weren't installed, so the native tasks ran on Xcode tools for both arms.
- The plain model is already good at this. leanrea's gain over no skill (about 19% faster, 32% fewer turns) is smaller than its gain over REA.

## Install

```sh
npx skills add aicodeking/leanrea
```

This uses the [skills CLI](https://skills.sh). It finds the `leanrea` skill and asks which agents to install it for: Claude Code, Codex, Cursor, Gemini CLI, OpenCode and the others it supports.

Common variants:
```sh
npx skills add aicodeking/leanrea -g                    # install for your user, in every project
npx skills add aicodeking/leanrea -a claude-code -y     # Claude Code only, no prompts
npx skills add aicodeking/leanrea -g -a '*' -y          # every supported agent, user level
npx skills update leanrea                               # pull the latest version later
```

Manual install, if you prefer:
```sh
git clone https://github.com/aicodeking/leanrea
mkdir -p ~/.claude/skills && cp -R leanrea/leanrea ~/.claude/skills/
```
If an agent has no skills support, paste `leanrea/SKILL.md` into its rules or system prompt; it is plain text.

Use it:
```
/leanrea How does the search feature in Foo.app work? Show the evidence.
```

## What's in the skill

- **Rules:**
  - Work on a copy.
  - Route by `file` and magic bytes first.
  - Slice minified files instead of reading them.
  - Batch probes into one shell call.
  - Search extracted trees with `rg -uu`, because bundlers hide code in dot-folders like `.webpack/`.
  - Mark each claim as seen, inferred or unknown.
- **Router:** the fastest command for each target type:
  - Electron/asar (IPC, preload, `contextBridge`, fuses)
  - minified web bundles and source maps
  - Hermes/bytenode
  - Mach-O (exports, imports, entitlements, ObjC/Swift)
  - native disassembly, ELF/PE
  - Go buildinfo, Rust cargo-auditable, .NET, Android APKs, the Flutter snapshot hash
  - WASM, SQLite, plists, pcap/HAR, firmware
  - websites and runtime tracing
- **First moves:** one paste-and-run command each for native binaries and Electron apps. Each gets the whole inventory in a single tool call.
- **Speed patterns:** start from strings and imports, find a string's function through the otool literal-pool comments, read call sequences rather than every instruction, and diff inventories before diffing code.

## Reproduce the benchmark

Needs macOS with the target Electron app installed (see `bench/setup.sh`), `gh` from Homebrew, Node, and Claude Code logged in.
```sh
cd bench
./setup.sh        # installs rea-agents@6.5.0, copies the targets into bench/work (gitignored)
./run_all.sh      # 36 runs, about $8 on Sonnet
./ctx.sh          # context-overhead probe
python3 mcp_list.py node work/rea-install/node_modules/rea-agents/scripts/rea.mjs --mcp   # REA tool count + size
```
The answer keys in `tasks.json` match the app versions used here and a `gh` built with go1.27.1. Other versions need new keys.

## Credit

REA is an impressive, well-documented project by the morluto team. Most of the gotchas in this skill came from reading their code and docs. leanrea isn't affiliated with REA. It is just a test of whether a model with plain tools and a short note can do the same work faster.

MIT licensed.

---

## Also in this repo: healing-comic

A second, unrelated skill that applies the same "one small file, no MCP" idea to a different problem: turning a long Chinese guide/PDF into a 6–9 page Xiaohongshu-style cute healing comic plus a slideshow video. The skill covers the full pipeline — content planning (topic selection, hooks, trigger→guidance dialogue design, publish copy), layout (Chinese-OCR-measured replica of a reference post with per-bubble anchors, or a taste-skill-audited poster mode), textless art generation, scripted Chinese composition with per-page OCR verification, an ffmpeg slideshow recipe, and publishing compliance. Start at [healing-comic/README.md](healing-comic/README.md), the skill itself at [healing-comic/SKILL.md](healing-comic/SKILL.md), or open [the replica gallery](healing-comic/examples/pages-xhs3/preview.html).

## docs（额外）

一个零依赖的情侣记录静态站：时间轴、相册、纪念日、清单、小纸条，数据全在 `docs/data/content.js`。部署方式见 [docs/README.md](docs/README.md)。

## Image conversion tools

`image_converter/` provides a reusable [image-to-4K skill](image_converter/SKILL.md), batch resizing with no fixed script-level image-count cap (bounded by runtime, storage and upload resources), and crop-focused bead-chart comparison tooling. See [the conversion README](image_converter/README.md).

## Scientific vector figure

`cloud-gpu/figures/amp_mechanisms_review_vector.svg` is an original, editable SVG schematic of AMP membrane models and intracellular targets. It is conceptually informed by Brogden, *Nature Reviews Microbiology* (2005), DOI [10.1038/nrmicro1098](https://doi.org/10.1038/nrmicro1098); it is not a reproduction of the published figures.

## TPU-only catmouse batch

`cloud-gpu/scripts/kaggle_catmouse_focus_beads_tpu.py` hard-fails without a verified JAX TPU, disables GPU allocation, processes the ten Drive originals to 3840 px long-edge, and makes three focused bead-chart variants for photo 01 with one optional/authorized vision-model crop suggestion. Upscaling is interpolative, not generative restoration. The complete Drive source folder has ten images; actual batch size remains resource-limited, not capped by the reusable converter. Current branch: [arena/b6ff0b95-leanrea](https://github.com/hukeying85-ux/leanrea/tree/arena/b6ff0b95-leanrea).
