import threading
import time
import unittest

from utils.generation_lock import generation_lock


class TestGenerationLock(unittest.TestCase):
    def test_concurrent_same_key_serializes_and_skips_second_work(self):
        created_items = []
        llm_calls = 0

        def simulate_generate(chapter_id: int):
            nonlocal llm_calls
            with generation_lock(f"topics:{chapter_id}"):
                if created_items:
                    return {"already_exists": True}
                llm_calls += 1
                time.sleep(0.05)
                created_items.extend(["Topic 1", "Topic 2"])
                return {"already_exists": False}

        results = []
        t1 = threading.Thread(target=lambda: results.append(simulate_generate(42)))
        t2 = threading.Thread(target=lambda: results.append(simulate_generate(42)))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertEqual(llm_calls, 1)
        self.assertEqual(len(created_items), 2)
        self.assertEqual(sorted(r["already_exists"] for r in results), [False, True])


if __name__ == "__main__":
    unittest.main()
