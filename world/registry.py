"""Entity identity registry (Plan 49 §5): array slots may be reused, IDs never.

D0 enables no organisms; this registry is the P0 identity contract and is
exercised by tests only. Logical IDs come from a deterministic counter, never
from wall time or UUIDs.
"""
from __future__ import annotations

from typing import Dict, List


class RegistryError(ValueError):
    pass


class EntityRegistry:
    def __init__(self, capacity: int):
        self.capacity = int(capacity)
        self.next_id = 1
        self.free_slots: List[int] = list(range(self.capacity - 1, -1, -1))
        self.slot_of: Dict[int, int] = {}
        self.retired: set = set()

    def allocate(self) -> tuple:
        if not self.free_slots:
            raise RegistryError("capacity exhausted")
        slot = self.free_slots.pop()
        eid = self.next_id
        self.next_id += 1
        self.slot_of[eid] = slot
        return eid, slot

    def retire(self, eid: int) -> int:
        if eid not in self.slot_of:
            raise RegistryError(f"id {eid} not live")
        slot = self.slot_of.pop(eid)
        self.retired.add(eid)
        self.free_slots.append(slot)
        return slot

    def to_dict(self) -> dict:
        return {"capacity": self.capacity, "next_id": self.next_id,
                "free_slots": list(self.free_slots),
                "slot_of": {str(k): v for k, v in sorted(self.slot_of.items())},
                "retired": sorted(self.retired)}

    @classmethod
    def from_dict(cls, d: dict) -> "EntityRegistry":
        r = cls(d["capacity"])
        r.next_id = d["next_id"]
        r.free_slots = list(d["free_slots"])
        r.slot_of = {int(k): v for k, v in d["slot_of"].items()}
        r.retired = set(d["retired"])
        return r
