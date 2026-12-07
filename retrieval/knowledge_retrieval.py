from time import perf_counter

from .config import KNOWLEDGE
from .duplicates import RELIABLE
from .evidence_validator import validate_evidence
from .hybrid_ranking import KeywordIndex, reciprocal_rank_fusion
from .ingestion import knowledge_records
from .schemas import Evidence

ROLES = {
    "faq": "approved_procedure",
    "bulletin": "incident_information",
    "resolved": "historical_guidance",
}


class KnowledgeSearch:
    def __init__(self, store, config, documents):
        self.store = store
        self.config = config
        self.documents = documents
        self.keywords = {
            name: KeywordIndex(knowledge_records(docs))
            for name, docs in documents.items()
        }

    def search(
        self, complaint, embedding, as_of, candidates, top_k, *, semantic_only=False
    ):
        supported = [
            candidate for candidate in candidates if candidate.match_type in RELIABLE
        ][:5]
        incident_ids = {
            candidate.candidate_incident_id
            for candidate in supported
            if candidate.candidate_incident_id
        }
        terms = [
            complaint.text_masked,
            *(
                value.replace("_", " ")
                for value in (
                    complaint.category,
                    complaint.intent,
                    complaint.service,
                    complaint.operator,
                    complaint.location,
                    complaint.locality,
                )
                if value
            ),
        ]
        if supported and not semantic_only:
            terms.extend(
                sorted(
                    {
                        value.replace("_", " ")
                        for candidate in supported
                        for value in candidate.issue_characteristics.values()
                        if value and value != "unclear"
                    }
                )
            )
        lexical_query = " ".join(dict.fromkeys(terms))
        valid, diagnostics, plausible = {}, [], []
        clocks = {}
        validation_seconds = 0.0
        expired = 0
        semantic, keyword, affinities = {}, {}, {}
        for name, kind in KNOWLEDGE.items():
            started = perf_counter()
            docs = self.documents[name]
            # Exhaustive within each small knowledge collection. Apply the candidate
            # cap after eligibility to keep expired and mismatched sources from crowding out results.
            similarities = (
                self.store.search(name, embedding, max(1, len(docs))) if docs else {}
            )
            words = {} if semantic_only else self.keywords[name].scores(lexical_query)
            for key, similarity in similarities.items():
                doc = docs[key]
                if semantic_only:
                    valid[key] = doc
                    semantic[key] = similarity
                    continue
                checked = perf_counter()
                rejection, assessment = validate_evidence(
                    doc, complaint, as_of, similarity, self.config
                )
                validation_seconds += perf_counter() - checked
                if rejection:
                    if kind == "bulletin" and rejection == "expired":
                        expired += 1
                        applied_at_intake = bool(
                            doc.valid_from
                            and doc.valid_to
                            and complaint.timestamp
                            and doc.valid_from <= complaint.timestamp <= doc.valid_to
                        )
                        diagnostics.append(
                            {
                                "source_id": key,
                                "reason": "expired",
                                "complaint_time_in_document_window": applied_at_intake,
                                "document_valid_at_processing_time": False,
                            }
                        )
                    continue
                linked = bool(
                    doc.linked_incident and doc.linked_incident in incident_ids
                )
                if assessment is not None:
                    assessment["supported_history_link"] = linked
                    assessment["locality_in_bulletin_matched"] = bool(
                        doc.locality
                        and complaint.locality
                        and doc.locality.casefold() == complaint.locality.casefold()
                    )
                    plausible.append((key, doc, assessment))
                valid[key] = Evidence(
                    **doc.model_dump(exclude={"incident_status", "lifecycle_status"}),
                    semantic_similarity=round(similarity, 6),
                    hybrid_score=0,
                    evidence_role=ROLES[kind],
                    incident_status=assessment["incident_status"]
                    if assessment
                    else None,
                    bulletin_assessment=assessment,
                )
                semantic[key] = similarity
                if words.get(key, 0) > 0:
                    keyword[key] = words[key]
                affinities[key] = (
                    0.015 * bool(complaint.intent and doc.intent == complaint.intent)
                    + 0.01
                    * bool(complaint.category and doc.category == complaint.category)
                    + 0.008 * linked
                )
            clocks[f"{kind}_search_ms"] = (perf_counter() - started) * 1000

        if semantic_only:
            return sorted(semantic, key=lambda key: (-semantic[key], key))[:top_k]
        ambiguous_ids = set()
        for key, doc, assessment in plausible:
            competing_ids = sorted(
                other
                for other, other_doc, other_assessment in plausible
                if (
                    other != key
                    and (
                        doc.linked_incident is None
                        or doc.linked_incident != other_doc.linked_incident
                    )
                    and assessment["applicability"]
                    == other_assessment["applicability"]
                    == "possible_area_disruption"
                )
            )
            valid[key].bulletin_assessment["overlapping_bulletin_ids"] = competing_ids
            if competing_ids:
                ambiguous_ids.add(key)
                valid[key].bulletin_assessment["applicability"] = (
                    "ambiguous_overlapping_bulletins"
                )
        if ambiguous_ids:
            diagnostics.append(
                {"reason": "overlapping_bulletins", "source_ids": sorted(ambiguous_ids)}
            )

        semantic_order = sorted(
            semantic, key=lambda key: (-(semantic[key] + affinities[key]), key)
        )
        keyword_order = sorted(keyword, key=lambda key: (-keyword[key], key))
        limit = max(top_k, self.config.knowledge_limit)
        scores = reciprocal_rank_fusion(
            (semantic_order[:limit], keyword_order[:limit]), self.config.rrf_constant
        )
        selected = sorted(
            scores,
            key=lambda key: (-scores[key], -(semantic[key] + affinities[key]), key),
        )[:top_k]
        evidence = [
            valid[key].model_copy(update={"hybrid_score": round(scores[key], 8)})
            for key in selected
        ]
        clocks.update(
            validation_ms=validation_seconds * 1000, expired_bulletins_rejected=expired
        )
        return evidence, diagnostics, clocks
