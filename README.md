# Document QA Lab

Search local documents with Python and SQLite FTS5, find relevant passages, and trace answers back to the source file and line number. An optional Ollama integration selects exact quotations from retrieved evidence.

## Quick start

Requires Python 3.11+ with SQLite FTS5. No Python packages or API keys are needed for search.

```bash
git clone https://github.com/marinadoga/document-qa-lab.git
cd document-qa-lab
python qa.py "When do I submit travel receipts?"
```

Example output (from the fictional policy in `examples/travel.md`):

```text
Search results

travel.md:5  Receipts
Submit travel receipts within 14 days of returning from a trip.
Upload each receipt as a PDF in the expenses portal.
```

The program may show up to three passages. The example above shows the first.

Use your own folder of UTF-8 Markdown or plain text documents, or request machine-readable results.

```bash
python qa.py "How do I return a monitor?" --docs examples --json
```

## Optional local LLM

Install [Ollama](https://ollama.com/) and start its local server. Download a model (for example via `ollama pull llama3.2`), then run:

```bash
python qa.py "When do I submit travel receipts?" --model llama3.2
```

The application calls the local [Ollama chat API](https://docs.ollama.com/api/chat) with a JSON schema. The model selects a passage number and a verbatim quotation. The program validates both against the supplied evidence and derives the filename and line number itself. When the model response cannot be checked, search results remain available. No model is required for basic retrieval.

## Architecture

```mermaid
flowchart TD
    A["Local documents"] --> B["Split into passages"]
    B --> C["SQLite FTS5 index"]
    Q["Question"] --> D["Normalize query terms"]
    D --> C
    C --> E["Ranked source passages"]
    E --> F{"Local model enabled?"}
    F -->|No| G["Passages with citations"]
    F -->|Yes| H["Ollama quote selection"]
    H --> I["Validate quote and citation"]
    I --> G
```

- `qa.py` implements document indexing, BM25 keyword retrieval, source references and quote selection.
- `examples/` contains two fictional policies for testing.
- `test_qa.py` exercises the CLI, search and model-response validation.

## Tests

```bash
python -m unittest -v
```

The 16 tests use the actual in-memory SQLite index and include mocked Ollama responses for exact quotations, invalid JSON, unavailable model servers and fabricated quotes. A live Ollama model is not needed to run them.

## Design choices and limitations

- The index is rebuilt on every invocation and supports top-level Markdown and text files only.
- Retrieval uses lexical matching, so paraphrases without overlapping terms may be missed. There are no embeddings.
- An optional model uses the retrieved passages as context; it can only present a verified extract, with no free-form synthesized answer.
- An exact quotation may still be irrelevant or misleading. Source validation does not establish semantic accuracy or trustworthiness. Treat imported documents as untrusted data.
- The demo includes no document-level access controls, model tool calling, or production deployment. Use only material authorized for processing. The optional model receives the retrieved text at the local Ollama endpoint.
- Live-model quality and compatibility depend on the selected model and installation. The tested model integration uses mocked responses.
