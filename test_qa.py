import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from qa import EXAMPLES, ask, build_index, passages, search, select_quote


def model_response(content):
    return io.BytesIO(json.dumps({"message": {"content": json.dumps(content)}}).encode())


class DocumentSearchTests(unittest.TestCase):
    def setUp(self):
        self.db = build_index(EXAMPLES)
        self.addCleanup(self.db.close)

    def test_receipt_retrieval_and_citation(self):
        hit = search(self.db, "When do I submit travel receipts?")[0]
        self.assertEqual(hit["file"], "travel.md")
        self.assertEqual(hit["line"], 5)
        self.assertEqual(hit["section"], "Receipts")
        self.assertIn("14 days", hit["body"])
        self.assertTrue((EXAMPLES / hit["file"]).read_text().splitlines()[4].startswith("Submit"))

    def test_equipment_retrieval(self):
        self.assertEqual(search(self.db, "damaged laptop")[0]["file"], "equipment.md")

    def test_no_matches(self):
        self.assertEqual(ask(self.db, "astronaut launch")["status"], "No matching passages")

    def test_empty_query(self):
        self.assertEqual(search(self.db, "??? the is"), [])

    def test_fts_query_operators_treated_as_text(self):
        results = search(self.db, 'receipts" OR (laptop*) NEAR')
        self.assertGreater(len(results), 0)

    def test_search_only(self):
        with patch("qa.urlopen") as mock:
            self.assertIsNone(ask(self.db, "travel receipts")["answer"])
            mock.assert_not_called()

    def test_passage_split_preserves_line_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.txt"
            path.write_text("# Notes\n\n" + "\n".join(f"line {n}" for n in range(10)))
            self.assertEqual([start for _, start, _ in passages(path)], [3, 11])

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build_index(Path(tmp))

    def test_text_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.txt"
            path.write_text("An invoice must be signed.\n", encoding="utf-8")
            (Path(tmp) / "skip.csv").write_text("invoice")
            with closing(build_index(Path(tmp))) as index:
                self.assertEqual([h["file"] for h in search(index, "invoice")], ["notes.txt"])

    def test_cli_json(self):
        output = subprocess.check_output([sys.executable, str(EXAMPLES.parent / "qa.py"),
                                          "damaged laptop", "--json"], text=True)
        self.assertEqual(json.loads(output)["matches"][0]["file"], "equipment.md")


class ModelIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = build_index(EXAMPLES)
        self.addCleanup(self.db.close)
        self.hits = search(self.db, "travel receipts")

    @patch("qa.urlopen")
    def test_exact_quote_and_line(self, request):
        quote = "Upload each receipt as a PDF in the expenses portal."
        request.return_value = model_response({"source": 1, "quote": quote})
        result = select_quote("How do I upload a receipt?", self.hits, "test-model")
        self.assertEqual(result, {"file": "travel.md", "line": 6, "quote": quote})
        payload = json.loads(request.call_args.args[0].data)
        self.assertEqual(payload["model"], "test-model")
        self.assertFalse(payload["stream"])
        self.assertIn("passages", json.loads(payload["messages"][1]["content"]))

    @patch("qa.urlopen")
    def test_reject_invented_quote(self, request):
        request.return_value = model_response({"source": 1, "quote": "Submit in 90 days."})
        self.assertIsNone(select_quote("When?", self.hits, "test-model"))

    @patch("qa.urlopen")
    def test_reject_invalid_source(self, request):
        for source in (0, 100, -1, True):
            with self.subTest(source=source):
                request.return_value = model_response({"source": source, "quote": "travel receipts"})
                self.assertIsNone(select_quote("When?", self.hits, "test-model"))

    @patch("qa.urlopen", side_effect=OSError("offline"))
    def test_network_failure_fallback(self, request):
        result = ask(self.db, "travel receipts", "test-model")
        self.assertIn("Model unavailable", result["status"])
        self.assertIsNone(result["answer"])
        self.assertTrue(result["matches"])

    @patch("qa.urlopen")
    def test_invalid_model_payload_fallback(self, request):
        request.return_value = io.BytesIO(b'{"message":{"content":"invalid json"}}')
        result = ask(self.db, "travel receipts", "test-model")
        self.assertIn("invalid response", result["status"])

    @patch("qa.urlopen")
    def test_no_model_call_when_no_evidence(self, request):
        self.assertIsNone(ask(self.db, "unrelated spacecraft", "test-model")["answer"])
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
