import json

from castfit import demo, models
from castfit import projection as fit_module
from tests.fakedb import FakeSession, FakeTx


def test_demo_seed_creates_active_projections_and_fit_works(monkeypatch):
    session = FakeSession()
    fake_tx = FakeTx(session)
    import castfit.projections as projections
    monkeypatch.setattr(projections, "tx", fake_tx)
    monkeypatch.setattr("castfit.projection.tx", fake_tx)

    def fake_all_slots(db):
        return [dict(row, occupied_by=None)
                for row in sorted(session.tables["foam_slots"].values(),
                                  key=lambda r: (r["chest"], r["code"]))]

    monkeypatch.setattr(models, "all_slots", fake_all_slots)

    counts = demo.seed(session)
    assert counts["teaching_casts"] >= 9
    assert session.tables["jaw_states"]["L"]["active_version"] == "L-P01"
    assert session.tables["jaw_states"]["R"]["active_version"] == "R-P01"
    active = session.tables["projection_versions"]["L-P01"]
    assert active["status"] == "active" and json.loads(active["artifact"])["components"]

    # 再跑一次 seed 必须幂等，不会重复插版本
    demo.seed(session)
    left_versions = [v for v in session.tables["projection_versions"].values() if v["jaw"] == "L"]
    assert len(left_versions) == 1

    # 用种子生成的在用版完成一次托槽比对
    result = fit_module.fit_slots({"cast": "E-12", "projection_version": "L-P01"})
    assert result["projection_version"] == "L-P01"
    assert result["candidates"] and result["jaw"] == "L"
