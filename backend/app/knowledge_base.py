"""Cross-lingual multi-source hybrid RAG engine across SOPs, Tickets, Wikis, Chats, and Shift KB."""

from __future__ import annotations

import math
import re
import time
from collections import Counter
from typing import Any

from .enterprise_db import EnterpriseDB

# Maps vernacular / code-switched shop-floor terms (Hinglish, Hindi, Tanglish, Marathi) -> English technical concepts
VERNACULAR_SYNONYMS: dict[str, list[str]] = {
    # Thermal / Cooling (Hindi, Hinglish, Tanglish, Marathi)
    "garam": ["overheat", "thermal", "temperature", "hot", "spindle"],
    "garmi": ["overheat", "thermal", "temperature"],
    "tapman": ["temperature", "thermal", "overheat"],
    "taap": ["temperature", "thermal", "overheat"],
    "soodu": ["overheat", "thermal", "hot", "temperature"],
    "thanda": ["cooling", "chiller", "coolant"],
    "paani": ["coolant", "flow", "fluid"],
    "thanni": ["coolant", "flow", "fluid"],
    "tel": ["oil", "hydraulic", "lubrication"],
    "ennai": ["oil", "hydraulic", "lubrication"],
    # Pressure / Drop / Sound / Chatter
    "kam": ["drop", "low", "variance", "pressure"],
    "kami": ["drop", "low", "pressure"],
    "gir": ["drop", "low"],
    "padle": ["dropped", "stopped", "tripped", "fault"],
    "awaaz": ["noise", "chatter", "sound", "knocking", "vibration"],
    "shor": ["noise", "chatter"],
    "khatkhat": ["chatter", "knocking", "vibration"],
    "satham": ["chatter", "noise", "sound"],
    "kekkudha": ["sound", "chatter"],
    "kekkudhu": ["sound", "chatter"],
    "yetoy": ["occurring", "coming", "sound", "drift"],
    # Status / Jam / Belt / Film / Packaging (Hindi, Tanglish, Marathi)
    "band": ["stopped", "tripped", "alarm", "LOTO"],
    "ninnuduchu": ["stopped", "tripped", "alarm"],
    "ruk": ["stopped", "tripped", "sticking"],
    "atak": ["sticking", "clogging", "jammed"],
    "chalu": ["running", "start", "bypass"],
    "oduthu": ["running", "operation"],
    "patta": ["belt", "timing", "HTD-5M"],
    "belttu": ["belt", "timing", "HTD-5M"],
    "dhila": ["loose", "tension", "drift"],
    "dhile": ["loose", "tension", "drift"],
    "hotoy": ["drift", "occurring", "slip", "tension"],
    "khinchav": ["tension", "web", "drift"],
    "ghis": ["worn", "wear", "teeth", "belt"],
    "chipak": ["seal", "sticking", "misalignment"],
    # Actions & Safety
    "jaanch": ["inspect", "check", "verify"],
    "badalna": ["replace", "swap"],
    "badal": ["replace", "swap"],
    "banao": ["create", "work order"],
    "bachao": ["reserve", "stock"],
    "suraksha": ["safety", "LOTO", "lockout", "isolation"],
    # Line & Equipment Shorthand
    "spindle": ["spindle", "CNC-L3-02", "ALM-402"],
    "press": ["HYD-L2-01", "hydraulic", "HYD-118", "ram"],
    "packaging": ["PKG-L1-04", "PKG-309", "blister", "film"],
    "line3": ["CNC-L3-02", "Line 3"],
    "line2": ["HYD-L2-01", "Line 2"],
    "line1": ["PKG-L1-04", "Line 1"],
}

CODE_PATTERN = re.compile(r"\b(?:ALM-\d+|HYD-\d+|PKG-\d+|CNC-L\d+-\d+|HYD-L\d+-\d+|PKG-L\d+-\d+|PV-\d+|PRV-\d+|TS-\d+|FLT-CH\d+|SEAL-HP\d+|ENC-S\d+|BLT-HTD\d+M|TKT-\d+|SOP-[A-Z0-9-]+|WIKI-[A-Z0-9-]+)\b", re.IGNORECASE)


def _tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", " ", text.lower())
    return [tok for tok in cleaned.split() if len(tok) >= 2]


class CrossLingualKnowledgeBase:
    """Hybrid lexical + vernacular-expanded retriever across enterprise knowledge sources."""

    def __init__(self, db: EnterpriseDB) -> None:
        self.db = db

    def _all_documents(self) -> list[dict[str, Any]]:
        seed = self.db.load_seed()
        docs = list(seed.get("knowledge_documents", []))

        # Include live captured shift insights so newly spoken tribal knowledge is immediately searchable
        state = self.db.get_full_state()
        for ins in state.get("shift_insights", []):
            docs.append(
                {
                    "doc_id": ins["insight_id"],
                    "source_type": "SHIFT_KB",
                    "title": f"Captured Shift Insight — {ins['title']}",
                    "language": ins["language_origin"],
                    "machine_ids": [ins["machine_id"]],
                    "alarm_codes": [],
                    "tags": ["tribal-knowledge", "shift-insight", ins["machine_id"]],
                    "updated_at": ins["created_at"],
                    "content": f"{ins['observation']} (Captured by {ins['captured_by']})",
                }
            )
        return docs

    def expand_query(self, query: str) -> dict[str, Any]:
        tokens = _tokenize(query)
        detected_codes = sorted({m.group(0).upper() for m in CODE_PATTERN.finditer(query)})
        expanded_terms: list[str] = list(tokens)
        mapped_concepts: dict[str, list[str]] = {}

        # Normalize spaced phrases like "line 3" -> "line3"
        compact = query.lower().replace("line 3", "line3").replace("line 2", "line2").replace("line 1", "line1")
        for tok in _tokenize(compact):
            if tok in VERNACULAR_SYNONYMS:
                syns = VERNACULAR_SYNONYMS[tok]
                mapped_concepts[tok] = syns
                expanded_terms.extend([s.lower() for s in syns])

        return {
            "raw_query": query,
            "detected_codes": detected_codes,
            "vernacular_mappings": mapped_concepts,
            "expanded_tokens": list(dict.fromkeys(expanded_terms)),
        }

    def search(
        self,
        query: str,
        machine_id: str | None = None,
        alarm_code: str | None = None,
        source_filter: str | None = None,
        top_k: int = 4,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        docs = self._all_documents()
        if source_filter and source_filter.upper() != "ALL":
            docs = [d for d in docs if d["source_type"].upper() == source_filter.upper()]

        expansion = self.expand_query(query)
        query_tokens = expansion["expanded_tokens"]
        detected_codes = set(expansion["detected_codes"])
        if machine_id:
            detected_codes.add(machine_id.strip().upper())
        if alarm_code:
            detected_codes.add(alarm_code.strip().upper())

        # Compute corpus IDF for BM25-like weighting
        doc_tokens_list: list[list[str]] = []
        df: Counter[str] = Counter()
        for d in docs:
            full_text = " ".join(
                [
                    d["doc_id"],
                    d["title"],
                    d["content"],
                    " ".join(d.get("tags", [])),
                    " ".join(d.get("machine_ids", [])),
                    " ".join(d.get("alarm_codes", [])),
                ]
            )
            toks = _tokenize(full_text)
            doc_tokens_list.append(toks)
            for unique_tok in set(toks):
                df[unique_tok] += 1

        n_docs = max(len(docs), 1)
        avg_len = sum(len(t) for t in doc_tokens_list) / n_docs

        scored: list[tuple[float, dict[str, Any]]] = []
        for doc, d_toks in zip(docs, doc_tokens_list):
            tf = Counter(d_toks)
            d_len = max(len(d_toks), 1)
            score = 0.0

            # BM25 lexical relevance
            k1, b = 1.4, 0.75
            for qt in query_tokens:
                if qt in tf:
                    idf = math.log(1 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
                    freq = tf[qt]
                    denom = freq + k1 * (1 - b + b * (d_len / max(avg_len, 1.0)))
                    score += idf * ((freq * (k1 + 1)) / denom)

            # High-precision entity/code boosts
            doc_codes = {c.upper() for c in doc.get("machine_ids", []) + doc.get("alarm_codes", []) + doc.get("tags", [])}
            doc_codes.add(doc["doc_id"].upper())
            overlap_codes = detected_codes & doc_codes
            score += 6.0 * len(overlap_codes)

            if machine_id and machine_id.strip().upper() in {m.upper() for m in doc.get("machine_ids", [])}:
                score += 4.0
            if alarm_code and alarm_code.strip().upper() in {a.upper() for a in doc.get("alarm_codes", [])}:
                score += 5.0

            if score > 0.2:
                scored.append(
                    (
                        score,
                        {
                            "doc_id": doc["doc_id"],
                            "source_type": doc["source_type"],
                            "title": doc["title"],
                            "language": doc["language"],
                            "machine_ids": doc.get("machine_ids", []),
                            "alarm_codes": doc.get("alarm_codes", []),
                            "updated_at": doc.get("updated_at"),
                            "relevance_score": round(score, 2),
                            "matched_codes": sorted(overlap_codes),
                            "excerpt": doc["content"],
                        },
                    )
                )

        scored.sort(key=lambda item: -item[0])
        top_results = [item[1] for item in scored[:top_k]]
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "understanding": {
                "raw_query": query,
                "detected_codes": sorted(detected_codes),
                "vernacular_mappings": expansion["vernacular_mappings"],
                "expanded_terms_count": len(query_tokens),
                "source_types_hit": sorted({r["source_type"] for r in top_results}),
            },
            "results": top_results,
            "count": len(top_results),
            "rag_ms": elapsed_ms,
        }
