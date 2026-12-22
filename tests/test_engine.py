"""Regressione del motore CAI: dalle pagine dell'Albo salvate a settembre deve riottenere
esattamente enti, Paesi e coppie già validati. Se la CAI cambia formato e il motore si rompe,
questo test (e soprattutto la validazione interna del motore) lo segnala."""
import json, os, re, warnings
from conftest import GOLDEN

warnings.filterwarnings("ignore")
ROLE = {"albo-degli-enti-autorizzati": "ALBO_ACCREDITATI_OPERATIVI",
        "albo-elenco-altri-paesi-autorizzati": "AUTORIZZAZIONI_NON_ACCREDITATE_O_NON_OPERATIVE"}


def test_motore_riproduce_albo_validato():
    from pipeline.cai_source_registry import build_cai_source_registry
    from pipeline.cai_parser import extract_all_entity_blocks
    from pipeline.cai_entity_registry import build_cai_entity_registry
    from pipeline.cai_country_lexicon import build_country_lexicon
    from pipeline.cai_relation_registry import build_cai_relation_registry
    from pipeline.cai_country_registry import build_cai_country_registry
    J = lambda f: json.load(open(os.path.join(GOLDEN, f), encoding="utf-8"))
    gf, ge, gp, gr = J("fonti.json")["sources"], J("enti.json")["entities"], J("paesi.json")["countries"], J("ente_paese.json")["relations"]
    fetched = []
    for s in gf:
        role = [v for k, v in ROLE.items() if k in s["url"]][0]
        names = re.findall(r"^### (.+)$", s["raw_content"], flags=re.M)
        fetched.append(dict(source_name=s["titolo"], url=s["url"], title=s["titolo"], raw_content=s["raw_content"],
                            source_role=role, entity_count=len(names), entity_names=names, html_sha256="0" * 64))
    sources = build_cai_source_registry(fetched)
    blocks = extract_all_entity_blocks(sources)
    entities = build_cai_entity_registry(blocks, sources)
    lex = build_country_lexicon()
    rr = build_cai_relation_registry(blocks, entities, lex)
    countries = build_cai_country_registry(rr["relations"], lex)
    assert rr["semantic_queue"] == [] and rr["structural_errors"] == []
    assert len(entities) == 43 and len(rr["relations"]) == 414 and len(countries) == 85
    assert {e["entity_id"] for e in entities} == {e["entity_id"] for e in ge}
    assert {c["country_id"] for c in countries} == {c["country_id"] for c in gp}
    k = lambda r: (r["entity_id"], r["country_id"], r["marker"], r["source_role"], r["stato"])
    assert sorted(map(k, rr["relations"])) == sorted(map(k, gr))
