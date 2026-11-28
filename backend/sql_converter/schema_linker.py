import re
from typing import Dict, List, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class SchemaLinker:
    """
    Lightweight RAG Schema Linker.

    Ranks database tables against the natural language query using TF-IDF
    (word + character n-gram similarity plus exact identifier matching) and
    expands selected tables along 1-hop foreign key relationships so multi-table
    JOIN paths remain intact.
    """

    def __init__(self, top_k: int = 4, expand_fk_hops: int = 1):
        self.top_k = top_k
        self.expand_fk_hops = expand_fk_hops

    @staticmethod
    def _build_table_document(table_name: str, table_data: dict, relationships: List[dict]) -> str:
        parts = [table_name.replace("_", " "), table_name]
        for col in table_data.get("columns", []):
            col_name = col.get("Field", "")
            parts.append(col_name.replace("_", " "))
            parts.append(col_name)
        for rel in relationships:
            if rel.get("source_table") == table_name:
                parts.append(rel.get("target_table", "").replace("_", " "))
            elif rel.get("target_table") == table_name:
                parts.append(rel.get("source_table", "").replace("_", " "))
        return " ".join(parts)

    def link(self, nl_query: str, schema: dict) -> Tuple[List[str], Dict[str, float]]:
        """
        Return (selected_table_names, relevance_scores) for the given query.
        """
        tables = schema.get("tables", {})
        relationships = schema.get("relationships", [])

        if not tables:
            return [], {}

        table_names = list(tables.keys())
        if len(table_names) <= self.top_k:
            return table_names, {name: 1.0 for name in table_names}

        docs = [
            self._build_table_document(name, tables[name], relationships)
            for name in table_names
        ]

        # Compute word + char_wb TF-IDF similarity for lexical and morphological overlap
        query_norm = nl_query.lower()
        word_vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))

        try:
            w_matrix = word_vec.fit_transform(docs + [query_norm])
            w_scores = cosine_similarity(w_matrix[-1], w_matrix[:-1]).flatten()
        except ValueError:
            w_scores = [0.0] * len(table_names)

        c_matrix = char_vec.fit_transform(docs + [query_norm])
        c_scores = cosine_similarity(c_matrix[-1], c_matrix[:-1]).flatten()

        query_tokens = set(re.findall(r"[a-z0-9_]+", query_norm))
        scores: Dict[str, float] = {}

        for idx, name in enumerate(table_names):
            exact_bonus = 0.0
            name_lower = name.lower()
            singular = name_lower[:-1] if name_lower.endswith("s") else name_lower
            if name_lower in query_tokens or singular in query_tokens:
                exact_bonus += 0.35

            for col in tables[name].get("columns", []):
                col_lower = col.get("Field", "").lower()
                if col_lower in query_tokens or col_lower.replace("_", " ") in query_norm:
                    exact_bonus += 0.15

            scores[name] = round(float(0.55 * w_scores[idx] + 0.45 * c_scores[idx] + exact_bonus), 4)

        ranked = sorted(table_names, key=lambda t: scores[t], reverse=True)
        selected = set(ranked[: self.top_k])

        # Expand 1-hop along FK graph to preserve join paths
        for _ in range(self.expand_fk_hops):
            neighbors = set()
            for rel in relationships:
                src = rel.get("source_table")
                tgt = rel.get("target_table")
                if src in selected and tgt:
                    neighbors.add(tgt)
                if tgt in selected and src:
                    neighbors.add(src)
            selected.update(neighbors)

        ordered_selected = [t for t in table_names if t in selected]
        return ordered_selected, scores
