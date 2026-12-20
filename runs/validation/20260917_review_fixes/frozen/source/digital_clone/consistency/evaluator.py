"""Observable response checks; no claim of general persona or tone understanding."""
from evaluation.heuristics import make_result


class ConsistencyEvaluator:
    def score(self, persona, text, user_text="", retrieved_memories=None, prompt_components=None):
        memories = retrieved_memories or []
        checks = {
            "nonempty_answer": bool(text.strip()),
            "not_dummy_echo": "[DummyLLM]" not in text,
            "no_reasoning_channel": not any(marker in text for marker in
                ("<|channel>thought", "Thinking Process:", "<think>")),
        }
        result = make_result(checks)
        result["method"] = "observable_response_checks_v2"
        result["scope"] = "Sanity checks only; behavioral persona fidelity requires labeled evaluation cases."
        # Correct paraphrases need not repeat an entire archived message verbatim.
        result["evidence"] = {
            "retrieval_grounding": any(memory in text for memory in memories),
            "retrieved_count": len(memories),
        }
        return result
