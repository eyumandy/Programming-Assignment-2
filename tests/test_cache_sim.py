import sys
import os
import unittest

# Allow imports from src/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from cache_sim import (
    FIFOCache,
    LRUCache,
    OPTFFCacheFast,
    run_simulation,
    parse_input,
)


class TestFIFO(unittest.TestCase):
    """Tests for FIFOCache eviction logic."""

    def test_no_eviction_while_under_capacity(self):
        """Items should accumulate without eviction until cache is full."""
        fifo = FIFOCache(3)
        for item in [1, 2, 3]:
            fifo.access(item)
        self.assertEqual(fifo.misses, 3)
        self.assertEqual(fifo.cache, {1, 2, 3})

    def test_evicts_oldest_item(self):
        """After filling cache [1,2,3], requesting 4 evicts 1 (oldest)."""
        fifo = FIFOCache(3)
        for item in [1, 2, 3, 4]:
            fifo.access(item)
        self.assertNotIn(1, fifo.cache)
        self.assertIn(4, fifo.cache)

    def test_hit_does_not_change_queue_order(self):
        """A hit on item 1 should NOT move it to the back of the FIFO queue."""
        fifo = FIFOCache(3)
        for item in [1, 2, 3]:
            fifo.access(item)
        fifo.access(1)       # hit — should not refresh 1's position
        fifo.access(4)       # miss → evict oldest = 1
        self.assertNotIn(1, fifo.cache)

    def test_miss_count_known_sequence(self):
        """Manually-verified miss count for a small sequence."""
        # k=2, requests=[1,2,1,3,2,1,2]
        # trace: 1(m),2(m),1(h),3(m,evict1),2(m,evict2)…
        _, _, _ = 0, 0, 0   # placeholders
        fifo = FIFOCache(2)
        seq = [1, 2, 1, 3, 2, 1, 2]
        for item in seq:
            fifo.access(item)
        self.assertEqual(fifo.misses, 5)


class TestLRU(unittest.TestCase):
    """Tests for LRUCache eviction logic."""

    def test_evicts_least_recently_used(self):
        """After [1,2,3], hit on 1 makes 2 the LRU → 4 evicts 2."""
        lru = LRUCache(3)
        for item in [1, 2, 3]:
            lru.access(item)
        lru.access(1)    # refresh 1
        lru.access(4)    # 2 is now LRU → evicted
        self.assertNotIn(2, lru.cache)
        self.assertIn(1, lru.cache)
        self.assertIn(4, lru.cache)

    def test_repeated_hits_dont_inflate_misses(self):
        """Hitting the same item repeatedly must count as 1 miss total."""
        lru = LRUCache(3)
        for _ in range(10):
            lru.access(42)
        self.assertEqual(lru.misses, 1)

    def test_miss_count_known_sequence(self):
        """LRU miss count for k=2, [1,2,1,3,2,1,2] = 5."""
        lru = LRUCache(2)
        for item in [1, 2, 1, 3, 2, 1, 2]:
            lru.access(item)
        self.assertEqual(lru.misses, 5)


class TestOPTFF(unittest.TestCase):
    """Tests for OPTFFCacheFast (Belady's algorithm)."""

    def _make_optff(self, k, seq):
        cache = OPTFFCacheFast(k, seq)
        for step, item in enumerate(seq):
            cache.access(item, step=step)
        return cache

    def test_evicts_item_not_used_again(self):
        """Item never requested again should be evicted before one with future use."""
        # seq=[1,2,3,1] k=2: after caching 1,2 → request 3 → evict 2 (no future use)
        # then request 1 → hit
        seq = [1, 2, 3, 1]
        cache = OPTFFCacheFast(2, seq)
        for step, item in enumerate(seq):
            cache.access(item, step=step)
        self.assertEqual(cache.misses, 3)   # 1(m),2(m),3(m,evict2),1(h)

    def test_optff_leq_fifo(self):
        """OPTFF must never exceed FIFO miss count on any sequence."""
        import random
        random.seed(2026)
        for _ in range(50):
            k = random.randint(2, 5)
            seq = [random.randint(1, 8) for _ in range(40)]
            fifo_m, _, optff_m = run_simulation(k, seq)
            self.assertLessEqual(optff_m, fifo_m,
                msg=f"OPTFF > FIFO on k={k}, seq={seq}")

    def test_optff_leq_lru(self):
        """OPTFF must never exceed LRU miss count on any sequence."""
        import random
        random.seed(7)
        for _ in range(50):
            k = random.randint(2, 5)
            seq = [random.randint(1, 8) for _ in range(40)]
            _, lru_m, optff_m = run_simulation(k, seq)
            self.assertLessEqual(optff_m, lru_m,
                msg=f"OPTFF > LRU on k={k}, seq={seq}")


class TestRunSimulation(unittest.TestCase):
    """Integration tests for run_simulation()."""

    def test_all_hits_after_warmup(self):
        """If m <= k, every item is a cold miss exactly once."""
        fifo_m, lru_m, opt_m = run_simulation(5, [1, 2, 3, 4, 5])
        self.assertEqual(fifo_m, 5)
        self.assertEqual(lru_m, 5)
        self.assertEqual(opt_m, 5)

    def test_single_item_repeated(self):
        """Requesting the same item repeatedly: only 1 miss for all policies."""
        fifo_m, lru_m, opt_m = run_simulation(3, [7] * 20)
        self.assertEqual((fifo_m, lru_m, opt_m), (1, 1, 1))

    def test_ide_session_example(self):
        """
        Hand-crafted 'IDE session' sequence: k=4, 21 requests across 8 file IDs.
        Models a developer rotating between feature files, a debug log, tests,
        a utility module, and docs — producing all-distinct miss counts.
        Known answers: FIFO=13, LRU=16, OPTFF=11.
        """
        seq = [1, 2, 3, 4, 2, 1, 3, 5, 6, 1, 2, 5, 7, 3, 1, 8, 2, 6, 3, 7, 1]
        fifo_m, lru_m, opt_m = run_simulation(4, seq)
        self.assertEqual(fifo_m, 13)
        self.assertEqual(lru_m, 16)
        self.assertEqual(opt_m, 11)
        # All three policies must produce distinct counts on this sequence
        self.assertEqual(len({fifo_m, lru_m, opt_m}), 3)


class TestParseInput(unittest.TestCase):
    """Tests for the file parser."""

    def _write_tmp(self, content: str) -> str:
        import tempfile
        f = tempfile.NamedTemporaryFile(mode="w", suffix=".in", delete=False)
        f.write(content)
        f.close()
        return f.name

    def test_valid_file(self):
        path = self._write_tmp("3 5\n1 2 3 1 2\n")
        k, req = parse_input(path)
        self.assertEqual(k, 3)
        self.assertEqual(req, [1, 2, 3, 1, 2])
        os.unlink(path)

    def test_wrong_request_count_raises(self):
        path = self._write_tmp("3 10\n1 2 3\n")
        with self.assertRaises(ValueError):
            parse_input(path)
        os.unlink(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)