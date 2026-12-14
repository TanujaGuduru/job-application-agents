from app.agents.graph import numbers_in, unsupported_numbers
from app.main import get_agents
from app.rag.profile_store import get_profile_store, parse_profile


def test_profile_parser_makes_one_item_per_bullet_with_section():
    items = parse_profile("# CV\n## Experience: Dev, Acme\n- Built X for 3 teams.\n- Shipped Y in 2 weeks.\n", "cv.md")
    assert [i.text for i in items] == ["Built X for 3 teams.", "Shipped Y in 2 weeks."]
    assert all(i.section == "Experience: Dev, Acme" for i in items)


def test_number_guard():
    assert numbers_in("Cut costs 35% across 12,000 calls") == {"35", "12000"}
    assert unsupported_numbers("Handled 50,000 calls", ["handling 12,000 calls"]) == {"50000"}
    assert unsupported_numbers("Handled 12,000 calls", ["handling 12,000 calls"]) == set()


def test_full_run_fans_out_one_matcher_per_requirement(jd):
    r = get_agents().run(jd("genai_engineer"))
    a = r["analysis"]
    assert a["company"].startswith("Nova Analytics")
    assert r["trace"].count("matcher") == len(a["must_have"]) + len(a["nice_to_have"])
    assert r["trace"][0] == "analyst" and r["trace"][-1] == "critic"
    assert 0 < r["match_score"] <= 1


def test_every_bullet_is_grounded_in_profile_evidence(jd):
    r = get_agents().run(jd("forward_deployed_engineer"))
    assert r["draft"]["bullets"]
    for b in r["draft"]["bullets"]:
        assert b["evidence"], b
        assert not unsupported_numbers(b["text"], [f"{e['section']} {e['text']}" for e in b["evidence"]])


def test_ml_platform_role_scores_lower_and_lists_gaps(jd):
    genai = get_agents().run(jd("genai_engineer"))["match_score"]
    ml = get_agents().run(jd("ml_platform_engineer"))
    assert ml["match_score"] < genai
    assert any("Kubernetes" in g for g in ml["gaps"])


def test_critic_rejects_invented_numbers_and_triggers_revision():
    agents = get_agents()
    ev = get_profile_store().search("voice agent calls per month", 1)[0].to_dict()
    state = {
        "analysis": {"role_title": "AI Eng", "company": "X", "must_have": ["voice"], "keywords": []},
        "matches": [{"requirement": "voice", "kind": "must", "covered": True, "evidence": [ev]}],
        "draft": {
            "summary": "",
            "bullets": [{"text": "Handled 99,999 calls per month", "evidence_ids": [ev["id"]]}],
            "cover_note": "word " * 150,
        },
        "revisions": 0,
    }
    out = agents.critic(state)
    assert out["approved"] is False
    assert any("99999" in issue for issue in out["critiques"][0]["issues"])
    assert agents.route_after_critic({**state, **out}) == "revise"
    assert agents.route_after_critic({**state, **out, "revisions": 2}) == "__end__"
