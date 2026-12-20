from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from dna.genome import Genome


class GenomeStore:
    """Filesystem genome store: genomes/<id>.json, lineage.jsonl, current.json pointer."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        (self.root / "genomes").mkdir(parents=True, exist_ok=True)
        self._load_index()

    def path_for(self, genome_id: str) -> Path:
        return self.root / "genomes" / f"{genome_id}.json"

    def put(self, genome: Genome, individual_id: Optional[str] = None) -> str:
        """Store a genome and record one pedigree event for this individual.

        ZH（2026-11-28 修正，Grok Bot ALife Project - Andreeva）：genome 檔以 genome_id（只雜湊可遺傳內容）
        定址，首次出現時寫入、之後**不再覆蓋**（舊版會用第二個個體的 parents 覆蓋原檔）。lineage.jsonl
        改為**每個個體都記一筆**（舊版只在 genome_id 首次出現時寫，基因型相同、父母不同的個體會丟失親代）。
        同一個個體重送（individual_id 相同）是冪等的，不重複記錄。
        EN (fix 2026-11-28): the genome file is content-addressed and written on first appearance only,
        never overwritten (the old code overwrote it with a later individual's parents). lineage.jsonl now
        gets one record per individual (the old code wrote it only on a genome_id's first appearance, so a
        same-genotype individual with different parents lost its parent record). Re-putting the same
        individual (same individual_id) is idempotent. Without individual_id the identity key is
        (genome_id, parents, generation, op, created_at), so putting the same Genome object twice is a no-op.
        """
        gid = genome.genome_id
        path = self.path_for(gid)
        first = not path.exists()
        if first:
            genome.save(path)
        iid = individual_id or self._default_individual_id(genome)
        if iid in self._individual_ids():
            return gid
        rec = {"genome_id": gid, "individual_id": iid, "parents": list(genome.parents),
               "generation": genome.generation, "fitness": genome.fitness, "op": genome.meta.get("op"),
               "first_appearance_of_genome": first, "recorded_at": datetime.now(timezone.utc).isoformat()}
        with (self.root / "lineage.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._ids_cache.add(iid)
        self._parents_cache.setdefault(gid, [])
        for par in genome.parents:
            if par not in self._parents_cache[gid]:
                self._parents_cache[gid].append(par)
        return gid

    @staticmethod
    def _default_individual_id(genome: Genome) -> str:
        key = json.dumps([genome.genome_id, list(genome.parents), genome.generation,
                          genome.meta.get("op"), genome.created_at], sort_keys=True)
        return "i-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]

    def _load_index(self) -> None:
        self._ids_cache = set()
        self._parents_cache = {}
        for rec in self.lineage():
            self._ids_cache.add(rec.get("individual_id") or f"legacy:{rec['genome_id']}")
            lst = self._parents_cache.setdefault(rec["genome_id"], [])
            for par in rec.get("parents") or []:
                if par not in lst:
                    lst.append(par)

    def _individual_ids(self) -> set:
        return self._ids_cache

    def parents_of(self, genome_id: str) -> List[str]:
        """Union of the parents recorded for every individual carrying this genome (pedigree, not file)."""
        out = list(self._parents_cache.get(genome_id, []))
        if not out and self.path_for(genome_id).exists():
            out = list(self.get(genome_id).parents)
        return out

    def individuals(self, genome_id: str) -> List[Dict]:
        return [r for r in self.lineage() if r["genome_id"] == genome_id]

    def get(self, genome_id: str) -> Genome:
        return Genome.load(self.path_for(genome_id))

    def set_current(self, genome_id: str) -> None:
        if not self.path_for(genome_id).exists():
            raise KeyError(genome_id)
        (self.root / "current.json").write_text(json.dumps({"genome_id": genome_id}), encoding="utf-8")

    def current(self) -> Optional[Genome]:
        ptr = self.root / "current.json"
        if not ptr.exists():
            return None
        return self.get(json.loads(ptr.read_text(encoding="utf-8"))["genome_id"])

    def lineage(self) -> List[Dict]:
        path = self.root / "lineage.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def ancestry(self, genome_id: str) -> List[str]:
        """Breadth-first list of ancestor ids present in the store (parents taken from every recorded
        individual of a genome, so a second pedigree for the same genotype is not lost)."""
        seen: List[str] = []
        frontier = [genome_id]
        while frontier:
            gid = frontier.pop(0)
            if gid in seen or not self.path_for(gid).exists():
                continue
            seen.append(gid)
            frontier.extend(self.parents_of(gid))
        return seen
