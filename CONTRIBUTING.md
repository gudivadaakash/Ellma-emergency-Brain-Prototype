# Contributing

The most valuable contribution is **a better or new field card**. No code needed.

## Add or improve a card

1. Copy any file in `src/ellma/knowledge/` and edit it. The format:

   ```markdown
   ---
   id: my-card            # unique, kebab-case, matches the file name
   title: Human title
   category: medical      # mindset | comms | medical | disaster | water | shelter | navigation
   urgency: 4             # 1 routine ... 5 can kill within minutes
   keywords: words, people, would, actually, type, when, scared
   reviewed: false        # set to true only after a qualified person has checked it
   ---
   ## Do now
   1. Short imperative steps. Plain words.

   ## Avoid
   - The common myths and mistakes.

   ## Escalate
   When this stops being a self-help situation.
   ```

2. Write for a frightened person with one working thumb: short sentences, numbered steps, the most urgent action first.
3. Prefer the widely published consensus (Red Cross, WHO, AHA, wilderness-medicine societies). Put the source in your pull request description.
4. Life-saving medical cards (urgency 5) **must** have an `## Avoid` section. Tests enforce this.
5. Keep cards under ~2,600 characters so they fit a small model's context window.
6. If your card should catch a specific phrasing, add it to `keywords` and add a case to `src/ellma/data/eval_cases.json`.

## Run the checks

```bash
pip install -e .
python -m unittest discover -s tests -v
python -m ellma eval
```

## Changing triage rules

Red-flag rules live in `src/ellma/triage.py`. Every rule needs a positive test and, where a false alarm is plausible, a negative test (see `tests/test_retrieval_triage.py`).
