from tiktok_pipeline.checklist import build_checklist
from tiktok_pipeline.schemas import Script


def test_checklist_contents(product, script_dict):
    md = build_checklist(Script.model_validate(script_dict), product, duration_s=24.0, n_visuals=5,
                         used_placeholders=False, voice="ms-MY-YasminNeural")
    for must in ["AI-generated content label ON", "Commercial Music Library", "mine or licensed",
                 "disclosure", "#jujurketak", "RM39.90", script_dict["caption"].splitlines()[0]]:
        assert must in md, must
    assert "PLACEHOLDER" not in md


def test_checklist_warns_on_placeholders_and_duration(product, script_dict):
    md = build_checklist(Script.model_validate(script_dict), product, duration_s=48.0, n_visuals=1,
                         used_placeholders=True, voice="v")
    assert "do NOT post" in md and "outside the 15–35s" in md and "Only 1 visual" in md
