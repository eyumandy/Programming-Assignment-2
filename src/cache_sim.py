import sys
from collections import deque, OrderedDict


# ─────────────────────────────────────────────────────────────────────────────
# Abstract base: all policies share the same public interface
# ─────────────────────────────────────────────────────────────────────────────

class CachePolicy:
    """
    Abstract base class for cache eviction policies.

    Parameters
    ----------
    capacity : int
        Maximum number of items the cache may hold at once (k >= 1).
    """

    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            raise ValueError(f"Cache capacity must be >= 1, got {capacity}")
        self.capacity = capacity
        self.cache: set = set()        # items currently resident in cache
        self.misses: int = 0

    # ------------------------------------------------------------------
    def access(self, item: int, **ctx) -> bool:
        """
        Process one cache request.

        Parameters
        ----------
        item : int
            The requested item ID.
        **ctx : dict
            Extra context a policy may need (e.g., future request list for OPTFF).

        Returns
        -------
        bool
            True  → cache hit (item already present)
            False → cache miss (item had to be fetched / loaded)
        """
        if item in self.cache:
            self._on_hit(item, **ctx)
            return True

        self.misses += 1
        if len(self.cache) == self.capacity:
            victim = self._choose_eviction(**ctx)
            self.cache.remove(victim)
            self._post_evict(victim, **ctx)

        self.cache.add(item)
        self._on_insert(item, **ctx)
        return False

    # ------------------------------------------------------------------
    # Hooks — subclasses override only what they need
    # ------------------------------------------------------------------

    def _on_hit(self, item: int, **ctx) -> None:
        """Called when item is already cached (a hit)."""

    def _choose_eviction(self, **ctx) -> int:
        """Return the item to evict. Must be overridden by each policy."""
        raise NotImplementedError

    def _post_evict(self, victim: int, **ctx) -> None:
        """Called right after eviction (cleanup hook)."""

    def _on_insert(self, item: int, **ctx) -> None:
        """Called when item is inserted into the cache."""


# ─────────────────────────────────────────────────────────────────────────────
# FIFO — First-In First-Out
# ─────────────────────────────────────────────────────────────────────────────

class FIFOCache(CachePolicy):
    """
    FIFO eviction: the item that has resided in the cache the longest is
    always the next candidate for eviction.

    Internal state
    --------------
    _queue : deque[int]
        Insertion-ordered queue; leftmost = oldest resident.
    """

    def __init__(self, capacity: int) -> None:
        super().__init__(capacity)
        self._queue: deque = deque()   # tracks insertion order

    def _choose_eviction(self, **ctx) -> int:
        # The front of the queue is the item that arrived earliest
        return self._queue[0]

    def _post_evict(self, victim: int, **ctx) -> None:
        self._queue.popleft()

    def _on_insert(self, item: int, **ctx) -> None:
        self._queue.append(item)


# ─────────────────────────────────────────────────────────────────────────────
# LRU — Least Recently Used
# ─────────────────────────────────────────────────────────────────────────────

class LRUCache(CachePolicy):
    """
    LRU eviction: the item whose most-recent access is furthest in the past
    is chosen for eviction.

    Implementation uses an OrderedDict as an O(1) ordered map:
    - move_to_end()  on every hit/insert → MRU end
    - popitem(last=False) to evict LRU item from the front
    """

    def __init__(self, capacity: int) -> None:
        super().__init__(capacity)
        self._order: OrderedDict = OrderedDict()

    def _on_hit(self, item: int, **ctx) -> None:
        # Refresh recency — move to the "most recently used" end
        self._order.move_to_end(item)

    def _choose_eviction(self, **ctx) -> int:
        # Peek at least-recently-used (front of OrderedDict)
        lru_item = next(iter(self._order))
        return lru_item

    def _post_evict(self, victim: int, **ctx) -> None:
        self._order.popitem(last=False)

    def _on_insert(self, item: int, **ctx) -> None:
        # New arrivals are most recently used
        self._order[item] = None


# ─────────────────────────────────────────────────────────────────────────────
# OPTFF — Belady's Farthest-in-Future (offline optimal)
# ─────────────────────────────────────────────────────────────────────────────

class OPTFFCache(CachePolicy):
    """
    Belady's optimal offline algorithm: evict the cache resident whose
    *next* access occurs farthest in the future.  Items that are never
    requested again are treated as having their next access at infinity.

    OPTFF requires advance knowledge of the full request sequence, making
    it impractical online but theoretically optimal for any fixed sequence.

    Parameters
    ----------
    capacity : int
        Cache capacity k.
    requests : list[int]
        The complete request sequence (used to pre-compute next-use indices).
    """

    def __init__(self, capacity: int, requests: list) -> None:
        super().__init__(capacity)
        # Pre-compute for each position i: the next position j > i
        # where requests[j] == requests[i].  O(m) time.
        self._next_use: list = self._build_next_use_table(requests)

    # ------------------------------------------------------------------
    @staticmethod
    def _build_next_use_table(requests: list) -> list:
        """
        Build a look-ahead table such that next_use[i] is the smallest
        index j > i where requests[j] == requests[i], or len(requests)
        (a sentinel for "never") if no such j exists.

        Parameters
        ----------
        requests : list[int]
            Full request sequence of length m.

        Returns
        -------
        list[int]
            next_use table of length m.

        Example
        -------
        requests  = [1, 2, 1, 3, 2]
        next_use  = [2, 4, 5, 5, 5]   (5 == sentinel "infinity")
        """
        m = len(requests)
        next_use = [m] * m            # default: never again (sentinel = m)
        last_seen: dict = {}          # item → most recent index (scanning RTL)

        for i in range(m - 1, -1, -1):
            item = requests[i]
            if item in last_seen:
                next_use[i] = last_seen[item]
            last_seen[item] = i

        return next_use

    # ------------------------------------------------------------------
    def access(self, item: int, step: int, **ctx) -> bool:
        """
        Override access to thread the current step index through to
        _choose_eviction.

        Parameters
        ----------
        item : int
            Requested item ID.
        step : int
            Index of the current request in the sequence (0-based).

        Returns
        -------
        bool
            True on hit, False on miss.
        """
        return super().access(item, step=step)

    # ------------------------------------------------------------------
    def _on_hit(self, item: int, **ctx) -> None:
        pass   # OPTFF needs no hit-time bookkeeping

    def _choose_eviction(self, **ctx) -> int:
        """
        Among all cached items, find the one whose next use index is largest
        (ties broken arbitrarily).

        Parameters
        ----------
        **ctx : expects 'step' (int) — the current request position.

        Returns
        -------
        int
            The item to evict.
        """
        step: int = ctx["step"]
        # For each cached item, its "next use" from the current position
        # is stored at next_use[step] — but we need next use *after* step.
        # We already stored the pre-computed table; look up next use of each
        # cached item starting from step + 1.
        # We handle this by pre-computing next_use from the full sequence at
        # construction time, and here we query next_use[step] which already
        # encodes the correct future index for the item at position `step`.
        # For items in the cache (not the item being requested), we find their
        # next use by scanning the table from `step+1` onward — but because
        # the table was built right-to-left, next_use[i] gives the NEXT
        # occurrence after index i.  We instead store per-item the next
        # occurrence after the current step by doing a direct look-up below.

        sentinel = len(self._next_use)   # == m, represents "never"

        farthest_item   = None
        farthest_index  = -1

        for cached_item in self.cache:
            # Binary-search or linear scan to find next occurrence after `step`
            # For simplicity and correctness we use a helper; O(|cache|) fine.
            nxt = self._next_occurrence_after(cached_item, step)
            if nxt > farthest_index:
                farthest_index = nxt
                farthest_item  = cached_item

        return farthest_item

    def _next_occurrence_after(self, item: int, step: int) -> int:
        """
        Return the first index j > step where requests[j] == item,
        or len(requests) (sentinel) if none exists.

        Uses the pre-computed next_use table by walking forward from
        any occurrence of `item` at or before `step`.

        Parameters
        ----------
        item : int
            The item to look up.
        step : int
            Current position (exclusive lower bound).

        Returns
        -------
        int
            Next occurrence index, or sentinel if never.
        """
        sentinel = len(self._next_use)
        requests_ref = getattr(self, "_requests_ref", None)
        if requests_ref is not None:
            for j in range(step + 1, len(requests_ref)):
                if requests_ref[j] == item:
                    return j
        return sentinel

    def _post_evict(self, victim: int, **ctx) -> None:
        pass

    def _on_insert(self, item: int, **ctx) -> None:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# Faster OPTFF using pre-built per-item occurrence lists + bisect
# ─────────────────────────────────────────────────────────────────────────────

class OPTFFCacheFast(CachePolicy):
    """
    Faster variant of Belady's OPTFF using per-item sorted occurrence lists
    and binary search to answer "next occurrence after step" in O(log m).

    This is the version actually used by run_simulation().

    Parameters
    ----------
    capacity : int
        Cache capacity k.
    requests : list[int]
        Full request sequence.
    """

    def __init__(self, capacity: int, requests: list) -> None:
        super().__init__(capacity)
        self._m = len(requests)
        # Build occurrence index: item → sorted list of all positions
        self._occurrences: dict = {}
        for idx, item in enumerate(requests):
            self._occurrences.setdefault(item, []).append(idx)

    def access(self, item: int, step: int, **_) -> bool:
        return super().access(item, step=step)

    def _on_hit(self, item: int, **ctx) -> None:
        pass

    def _choose_eviction(self, **ctx) -> int:
        import bisect
        step = ctx["step"]
        sentinel = self._m   # "infinity"

        farthest_item  = None
        farthest_index = -1

        for cached_item in self.cache:
            occ_list = self._occurrences.get(cached_item, [])
            # Find first occurrence strictly after `step`
            pos = bisect.bisect_right(occ_list, step)
            nxt = occ_list[pos] if pos < len(occ_list) else sentinel
            if nxt > farthest_index:
                farthest_index = nxt
                farthest_item  = cached_item

        return farthest_item

    def _post_evict(self, victim: int, **ctx) -> None:
        pass

    def _on_insert(self, item: int, **ctx) -> None:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# Simulation driver
# ─────────────────────────────────────────────────────────────────────────────

def run_simulation(capacity: int, requests: list) -> tuple:
    """
    Run all three eviction policies over the same request sequence.

    Parameters
    ----------
    capacity : int
        Cache size k.
    requests : list[int]
        Sequence of m integer item IDs.

    Returns
    -------
    tuple[int, int, int]
        (fifo_misses, lru_misses, optff_misses)
    """
    fifo  = FIFOCache(capacity)
    lru   = LRUCache(capacity)
    optff = OPTFFCacheFast(capacity, requests)

    for step, item in enumerate(requests):
        fifo.access(item)
        lru.access(item)
        optff.access(item, step=step)

    return fifo.misses, lru.misses, optff.misses


# ─────────────────────────────────────────────────────────────────────────────
# I/O helpers
# ─────────────────────────────────────────────────────────────────────────────

def parse_input(filepath: str) -> tuple:
    """
    Read the problem input file.

    Expected format:
        k m
        r1 r2 r3 ... rm

    Parameters
    ----------
    filepath : str
        Path to the input file.

    Returns
    -------
    tuple[int, list[int]]
        (capacity k, request sequence as list of ints)

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    ValueError
        If the file is malformed (wrong token counts, non-integers, etc.).
    """
    with open(filepath, "r") as fh:
        lines = [ln.strip() for ln in fh if ln.strip()]

    if len(lines) < 2:
        raise ValueError("Input file must contain at least two non-empty lines.")

    header_tokens = lines[0].split()
    if len(header_tokens) != 2:
        raise ValueError(f"First line must contain exactly 'k m', got: {lines[0]!r}")

    k, m = int(header_tokens[0]), int(header_tokens[1])

    requests = list(map(int, " ".join(lines[1:]).split()))
    if len(requests) != m:
        raise ValueError(
            f"Expected {m} requests, but parsed {len(requests)}."
        )

    return k, requests


def print_results(fifo: int, lru: int, optff: int) -> None:
    """
    Print miss counts in the required output format.

    Parameters
    ----------
    fifo  : int  — FIFO miss count
    lru   : int  — LRU miss count
    optff : int  — OPTFF miss count
    """
    print(f"FIFO  : {fifo}")
    print(f"LRU   : {lru}")
    print(f"OPTFF : {optff}")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    CLI entry point.

    Usage
    -----
        python cache_sim.py <input_file>

    Example
    -------
        python cache_sim.py ../data/example.in
    """
    if len(sys.argv) != 2:
        print("Usage: python cache_sim.py <input_file>", file=sys.stderr)
        sys.exit(1)

    filepath = sys.argv[1]
    k, requests = parse_input(filepath)
    fifo_m, lru_m, optff_m = run_simulation(k, requests)
    print_results(fifo_m, lru_m, optff_m)


if __name__ == "__main__":
    main()