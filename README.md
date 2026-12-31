# AI-2 · Compliance AI Inspection Agent

Proofline is a local review desk. It checks English policy text against 10 illustrative
rules, locates evidence, and leaves the decision to a person. No paid API or API key is needed.

## Run

Use Python 3.10+ and a running local Ollama installation. In PowerShell, from this folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
ollama pull qwen2.5:3b
.venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8012
```

Skip the pull if the model is already installed. If the local Ollama service is stopped,
start it in the desktop app or run `ollama serve` in another terminal. To use another
installed model with structured outputs, set `$env:AI2_MODEL` before starting the server.

Open http://127.0.0.1:8012. The sample runs automatically. Look for shared credentials,
indefinite record retention and untested backups. A cold model can take a minute.

- Choose **New document** to paste text or open one UTF-8 .txt or .md file
  (up to 400,000 bytes and 100,000 characters). The file itself stays in the browser.
  Only the review text and a document ID go to the local service.
- Select a finding to jump to its quote. Select its rule ID to see the policy.
  **Highlights** toggles the marks without changing the document.
- If a section fails or suggestions are discarded, review the text manually or retry.
  **Stop** stops waiting in this tab; an in-flight request may finish on the server.
- **Review decision** opens a separate human confirmation. Only the reviewer can
  choose Approve or Reject. This local decision is never sent to the agent.
  It survives retries but resets on reload or a new document. No external approval
  is issued. This is a single-user assessment project, not an authenticated records system.

## API

POST JSON to `/api/inspect`:

```json
{"documentId":"policy-1","text":"All support staff share one password for the customer portal."}
```

A report includes verified flags, the active rule snapshot, section count, failed section
numbers (one-based), discarded count, coverage, model ID, prompt version and cache status.
Example finding:

```json
{
  "rule_id": "SEC-01",
  "passage": "All support staff share one password for the customer portal.",
  "reason": "Sharing account credentials prevents individual access tracking.",
  "severity": "High",
  "start": 0,
  "end": 61
}
```

Offsets are **zero-based Unicode code points, end exclusive**. In Python,
`text[start:end] == passage`. JavaScript uses `Array.from(text)` before slicing.
The original line endings are preserved for untouched files. For edited or pasted
text, offsets refer to the submitted textarea value.

## How inspection works

1. `inspection.py` splits at blank lines and Markdown headings and caps long sections at
   3,500 characters. It selects active rules from `rules.json` using topic terms.
   Sections without a matching rule need no model call.
2. `agent.py` sends each applicable section once to local Ollama with a strict JSON
   Schema. The only allowed output is a flags array with four required fields per item.
   Retry 429s after 0.5 and 1 second. Repair code fences and trailing commas outside
   quoted strings only. Reject malformed envelopes and duplicate keys.
3. Each proposal must match the schema, the rule's severity and a relevant rule term.
   Its quote must occur uniquely within that section and exactly at the computed
   document offsets. Wrong, ambiguous or duplicate findings cannot add extra highlights.
   The displayed explanation comes from the fixed rule, never from untrusted model prose.
4. `service.py` bounds work at 90 seconds per section and 180 seconds per inspection.
   A failed section cannot erase other verified flags. A process-local 32-entry LRU
   stores clean reports and source text by (documentId, promptVersion, modelId).
   Changed text or rules invalidate reuse. A changed rule book mid-run returns HTTP 409.
   Restart the service to clear memory. Bump PROMPT_VERSION when changing the prompt.
5. The browser checks every range and rule again, displays text without interpreting
   HTML and splits overlapping highlights at their shared boundaries.

**Limits:** Exact matches establish the source of evidence, not the correctness of
the interpretation. Keyword retrieval can miss synonyms. Negation, paraphrases,
very long clauses and cross-section dependencies can confuse the model. No flags
does not imply approval. The fixture is for testing, not a legal standard.

## Tests

Install Google Chrome, then run:

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

The automated tests use mock model responses and real browser rendering. No live
server is needed. To test the real model, run the app and inspect the sample.
