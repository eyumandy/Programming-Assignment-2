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


