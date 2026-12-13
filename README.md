# Ellma 📵🧠

**An offline survival brain for the moment your phone says "No Service" and your brain says "panic".**

Ellma is a small, dependency-free Python tool that gives calm, step-by-step guidance for emergencies and hard places. It runs fully offline on a laptop, a Raspberry Pi or an old phone, with or without a local LLM.

> **The LLM is optional. The cards are the product.**
> An offline language model can still hallucinate, and a confident wrong medical step can hurt someone. So Ellma is built the other way round: vetted field cards come first, deterministic triage runs before any model, and the LLM only *reasons from and rephrases* what the cards say. It is never allowed to invent drug names, doses or procedures.

**Scope: emergencies and survival only.** Ellma has one job, keeping you alive until help arrives or you reach safety, and it never leaves you without a next action.

```text
$ ellma ask --no-llm "my friend got bitten by a snake and we have no signal"

LIFE THREAT DETECTED
- Snakebite: keep still, immobilise the limb, get to a hospital with antivenom.
If you have ANY signal, call emergency services: 112 (India/EU) | 911 (US/CA) | 999 (UK) | 000 (AU) | 111 (NZ).

== Snakebite ==  [medical | urgency 5/5]

DO NOW
1. Move away from the snake. Do NOT try to catch or kill it. [...]
2. Keep the person calm and still. Reassure them. Movement spreads venom faster.
3. Immobilise the bitten limb like a fracture: a splint or sling, kept at about heart level.
[...]

AVOID
- Cutting the wound, sucking the venom, tourniquets, ice, burning, electric shock, herbal pastes [...]
```

## How it works

```mermaid
flowchart LR
    Q[Your question] --> T["Triage<br/>regex red-flag rules"]
    Q --> R["BM25 retrieval<br/>over 31 field cards"]
    T -- "life threat" --> B["Banner + pinned cards<br/>(ABC priority order)"]
    R --> M[Merge and rank]
    B --> M
    M --> A{"Exact card found?"}
    A -- no --> F["Survival ladder:<br/>any-emergency + STOP + Rule of 3s"]
    A -- yes --> L{"Local LLM running?"}
    L -- yes --> G["Grounded answer, streamed<br/>+ cited source cards"]
    L -- "no / crashed" --> C["Show the cards directly"]
    F --> L
```

1. **Triage first.** Plain regexes (fast, auditable, unit-tested) spot situations like "not breathing", "blood won't stop" or "snake bit me" and print a red banner and the right card *before* any model runs. Rules are ordered by the classic priority: airway/breathing, then bleeding, then everything else.
2. **Retrieval.** A dependency-free BM25 index over hand-written cards, with a tiny stemmer and typo tolerance (`chocking` still finds the choking card).
3. **Never a dead end.** If no exact card fits, Ellma does not shrug. It works the situation through the **survival ladder** (get safe, breathing and bleeding, exposure, call or signal for help, water, stay or move) and keeps giving you the next action.
4. **Optional local LLM.** Any OpenAI-compatible local server works (Ollama, llama.cpp `llama-server`). The prompt contains only the retrieved cards, forbids inventing steps, doses or numbers, and requires a "Get professional help if" line. Output streams token by token (important on slow hardware).
5. **Graceful degradation.** Model not running, crashed or too slow? You still get the full cards. The tool never depends on the model.

## Quick start

Needs Python 3.9+ and nothing else.

```bash
git clone https://github.com/<your-username>/ellma.git
cd ellma
pip install -e .

ellma --no-llm               # cards-only chat. Zero setup. Works anywhere.
ellma ask "he is choking"    # one-shot question
ellma cards                  # browse all cards
ellma handbook > handbook.md # one printable file. Print it: paper never runs out of battery
```

### Add a local LLM (optional)

Do this **while you still have internet**, then go off-grid.

```bash
# Ollama
ollama pull llama3.2:3b       # any small instruct model works; pick a smaller one for a Pi
ellma                        # auto-detects Ollama on localhost:11434

# or llama.cpp
llama-server -m your-model.gguf --port 8080
ellma --url http://localhost:8080/v1 --model any
```

Environment variables: `ELLMA_LLM_URL`, `ELLMA_MODEL`. Inside the chat: `/cards`, `/show <id>`, `/sos` (STOP checklist + emergency numbers), `/quit`.

## What is in the knowledge base

31 cards across mindset, communication, medical, disaster, water, shelter and navigation: the survival ladder for any emergency, STOP and the Rule of 3s, severe bleeding, shock, CPR, choking, recovery position and seizures, head injury, burns and electrical injury, fractures, snakebite, anaphylaxis, drowning, hypothermia, heat stroke, rehydration, animal bites and rabies, wound care, water purification, shelter, fire, floods, earthquakes, lightning, carbon monoxide, fire and smoke escape, lost-and-navigation, phone-without-signal, signalling, and emergency numbers. Defaults lean towards India (112, snakebite, rabies, monsoon floods) but are easy to localise: cards are plain Markdown.

## Safety design

| Risk | Mitigation |
|---|---|
| Model invents a step or dose | Answers are grounded in retrieved cards only. Strict system prompt, low temperature, source cards always listed. |
| Life threat buried in a paragraph | Deterministic red-flag banner and pinned cards, printed before the model starts. |
| Model is down, slow or crashed | Cards-only mode. The cards *are* the answer. |
| Situation that is on no card | Never a dead end: falls back to the survival ladder and the safest general actions. The model may not invent drug names, doses or procedures. |
| Dangerous myths (cutting a snakebite, butter on burns, tourniquet on a bite) | Every life-saving medical card must have an `## Avoid` section, enforced by tests. |
| A card edit quietly breaks retrieval | `ellma eval` runs in CI as a quality gate. |
| Cards go stale or are wrong | Each card has a `reviewed` flag. Contributions must cite widely published guidance. |

## Evaluation

```text
$ ellma eval
Situations tested    : 50
  top-1 accuracy     : 98%
  top-3 accuracy     : 100%
Life-threat queries  : 20
  right card first   : 100%
```

The set mixes direct emergencies ("blood won't stop"), typos ("my frend is chocking"), and unusual situations with no dedicated card ("trapped in a lift during a blackout", "boat capsized far from shore"). Those must land on the survival ladder or the nearest relevant card.

Honest caveats: the query set is small and written by the author, so treat it as a **regression test, not a benchmark**. In CI the LLM path is tested against a local stub of the OpenAI-compatible API, not a real model.

## Project layout

```text
src/ellma/
  knowledge/    31 Markdown field cards (the actual product)
  cards.py      card format + validation
  retrieval.py  BM25, stemmer, typo tolerance (stdlib only)
  triage.py     deterministic red-flag rules and banner
  llm.py        OpenAI-compatible client over urllib (Ollama / llama.cpp)
  prompts.py    grounded prompt builder
  brain.py      orchestration: triage -> retrieve -> survival ladder -> LLM -> degrade
  cli.py        chat REPL, ask, cards, show, handbook, eval
  evaluation.py retrieval eval harness
tests/          40 tests incl. a stub model server
```

## Roadmap

- [ ] Clinician / first-aid-trainer review of every card (flip `reviewed: true`)
- [ ] Optional embedding retriever as a second signal (keep BM25 as the always-works fallback)
- [ ] Hindi and other Indian-language cards and queries
- [ ] Voice in/out with an offline speech stack (Vosk or whisper.cpp + Piper)
- [ ] Android via Termux (pure standard library, but untested there so far)
- [ ] Region packs: local emergency numbers, venomous species, hazards
- [ ] Tiny offline web UI

## Skills this project demonstrates

Offline-first system design · retrieval and RAG without frameworks · LLM guardrails and graceful degradation · safety-critical UX · Python packaging (src layout, console script, zero dependencies) · automated testing, evaluation and CI.

## Disclaimer

Ellma is an educational decision aid. It is **not** a medical device, a doctor or a rescue service, and its cards have **not yet been clinically reviewed**. If you can reach emergency services, call them first. Training beats text: take a certified first-aid course.

## License

MIT. Built by Gudivada Akash ([LinkedIn](https://www.linkedin.com/in/gudivada-akash)).
