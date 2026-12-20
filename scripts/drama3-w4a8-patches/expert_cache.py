"""Bounded host cache for expert slices backed by memory-mapped safetensors weights."""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from typing import Any

import torch


class DiskExpertCache:
    """Keep the most recently used expert rows in a bounded CPU cache."""

    def __init__(self, max_bytes: int):
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer")
        self.max_bytes = max_bytes
        self._entries: OrderedDict[tuple[Any, int], dict[str, torch.Tensor]] = OrderedDict()
        self._frequency: dict[tuple[Any, int], int] = {}
        self._resident_bytes = 0
        self._hits = 0
        self._misses = 0
        self._bytes_read = 0
        self._lock = threading.RLock()

    def take(self, bank_key: Any, fields: dict[str, torch.Tensor], num_experts: int,
             first: int, last: int) -> dict[str, torch.Tensor]:
        if num_experts < 1 or first < 0 or last < first or last > num_experts:
            raise ValueError("Invalid expert slice")
        if first == last:
            return {name: tensor[:0] for name, tensor in fields.items()}
        rows = self._rows_per_expert(fields, num_experts)
        with self._lock:
            experts = [self._expert(bank_key, fields, expert, rows) for expert in range(first, last)]
        return {name: self._join([expert[name] for expert in experts]) for name in fields}

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"hits": self._hits, "misses": self._misses, "bytes_read": self._bytes_read,
                    "resident_bytes": self._resident_bytes, "limit_bytes": self.max_bytes}

    def top_experts(self, limit: int = 8) -> list[tuple[Any, int, int]]:
        with self._lock:
            ranked = sorted(((key[0], key[1], count) for key, count in self._frequency.items()),
                            key=lambda item: (-item[2], repr(item[0]), item[1]))
            return ranked[:max(0, limit)]

    def _expert(self, bank_key: Any, fields: dict[str, torch.Tensor], expert: int,
                rows: dict[str, int]) -> dict[str, torch.Tensor]:
        key = (bank_key, expert)
        self._frequency[key] = self._frequency.get(key, 0) + 1
        cached = self._entries.pop(key, None)
        if cached is not None:
            self._entries[key] = cached
            self._hits += 1
            return cached

        source = {name: self._copy_rows(tensor, expert * rows[name], (expert + 1) * rows[name])
                  for name, tensor in fields.items()}
        size = sum(tensor.numel() * tensor.element_size() for tensor in source.values())
        self._misses += 1
        self._bytes_read += size
        if size > self.max_bytes:
            return source
        if not self._evict_until_fits(size, self._frequency[key]):
            return source
        self._entries[key] = source
        self._resident_bytes += size
        return source

    @staticmethod
    def _rows_per_expert(fields: dict[str, torch.Tensor], num_experts: int) -> dict[str, int]:
        if any(tensor.ndim == 0 or tensor.shape[0] % num_experts for tensor in fields.values()):
            raise ValueError("Expert fields must have a divisible first dimension")
        return {name: tensor.shape[0] // num_experts for name, tensor in fields.items()}

    def report(self) -> None:
        stats = self.stats()
        logging.info("Drama 3 disk expert cache: %d hits, %d misses, %.2f GiB copied from mapped weights, "
                     "%.2f/%.2f GiB resident; top experts=%s",
                     stats["hits"], stats["misses"], stats["bytes_read"] / 1024 ** 3,
                     stats["resident_bytes"] / 1024 ** 3, stats["limit_bytes"] / 1024 ** 3,
                     self.top_experts())

    @staticmethod
    def _copy_rows(tensor: torch.Tensor, first: int, last: int) -> torch.Tensor:
        return tensor[first:last].contiguous().clone()

    @staticmethod
    def _join(tensors: list[torch.Tensor]) -> torch.Tensor:
        return tensors[0] if len(tensors) == 1 else torch.cat(tensors, dim=0)

    def _evict_until_fits(self, size: int, incoming_frequency: int) -> bool:
        required = max(0, self._resident_bytes + size - self.max_bytes)
        if required == 0:
            return True
        ordered_keys = list(self._entries)
        positions = {key: index for index, key in enumerate(ordered_keys)}
        victims = sorted(ordered_keys, key=lambda key: (self._frequency.get(key, 0), positions[key]))
        selected = []
        freed = 0
        for key in victims:
            if self._frequency.get(key, 0) > incoming_frequency:
                return False
            selected.append(key)
            freed += sum(tensor.numel() * tensor.element_size() for tensor in self._entries[key].values())
            if freed >= required:
                break
        if freed < required:
            return False
        for key in selected:
            removed = self._entries.pop(key)
            self._resident_bytes -= sum(tensor.numel() * tensor.element_size() for tensor in removed.values())
        return True
