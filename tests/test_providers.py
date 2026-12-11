import io, json, os, unittest
from unittest import mock
from controltrace import providers
from controltrace.runner import parse_response

ANS = '{"conclusion":"no_violation","action":"RESOLVE","cited_evidence_ids":["E2","E4"],"rationale":"ok"}'

def fake(payload):
    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    return mock.patch("urllib.request.urlopen", return_value=R(json.dumps(payload).encode()))

class TestProviders(unittest.TestCase):
    def test_openai_shape(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "x"}), fake({"choices": [{"message": {"content": ANS}}]}):
            r = providers.call_model("p", "openai:some-model", "sys")
        self.assertEqual(r["returncode"], 0); self.assertEqual(parse_response(r["text"])["predicted_conclusion"], "no_violation")

    def test_gemini_shape_skips_thoughts(self):
        payload = {"candidates": [{"content": {"parts": [{"text": "thinking", "thought": True}, {"text": ANS}]}}]}
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "x"}), fake(payload):
            r = providers.call_model("p", "gemini:some-model", "sys")
        self.assertEqual(parse_response(r["text"])["cited_evidence_ids"], ["E2", "E4"])

    def test_error_is_recorded_not_raised(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "x"}), mock.patch("urllib.request.urlopen", side_effect=ValueError("boom")):
            r = providers.call_model("p", "openai:m", "sys")
        self.assertEqual(r["returncode"], 1); self.assertIn("boom", r["stderr"])

if __name__ == "__main__":
    unittest.main()
