from pathlib import Path

import agent
import demo_prompts as demo
from guided_demo import apply_demo_goals
from streamlit.testing.v1 import AppTest


def start(monkeypatch):
    monkeypatch.setenv("NUTRIAGENT_MODE", "MOCK")
    return AppTest.from_file("app.py", default_timeout=15).run()


def click(screen, label):
    next(button for button in screen.button if button.label == label).click().run()


def send(screen, key, prompt):
    screen.button(key=key).click().run()
    assert screen.chat_input[0].value == prompt
    screen.chat_input[0].set_value(prompt).run()
    assert not screen.exception


def test_guided_demo_end_to_end(monkeypatch):
    screen = start(monkeypatch)
    screen.button(key="demo-start").click().run()
    screen.button(key="guided-calculate").click().run()
    assert screen.chat_input[0].value == demo.CALCULATE and not screen.session_state.turns
    screen.chat_input[0].set_value(demo.CALCULATE).run()
    assert not screen.session_state.records
    assert any("2. 섭취 기록 확정" in item.value for item in screen.markdown)
    assert not any(button.key == "guided-recommend" for button in screen.button)
    screen.button(key="record-0").click().run()
    screen.run()
    assert list(screen.session_state.records) == [0]
    assert not any(button.key == "record-0" for button in screen.button)
    assert screen.session_state.records[0].meal.totals["kcal"] == 371
    click(screen, "시연용 영양 목표 적용하기")
    assert screen.number_input(key="goal-kcal").value == 820
    assert screen.number_input(key="goal-protein_g").value == 60
    send(screen, "guided-recommend", demo.RECOMMEND)
    assert screen.session_state.turns[-1][1].candidates[0].name == "닭가슴살과 잡곡밥"
    send(screen, "guided-swap", demo.SWAP)
    assert screen.session_state.turns[-1][1].meal.lines[0].grams == 150
    assert screen.session_state.records[0].meal.totals["kcal"] == 371
    # The PDF is tested with a fake path in a separate test. Continue with real MOCK clarification.
    screen.chat_input[0].set_value(demo.CLARIFY).run()
    assert screen.session_state.turns[-1][1].needs_clarification
    screen.button(key="next-correction").click().run()
    assert screen.chat_input[0].value == demo.CORRECT_AMOUNT
    assert demo.CORRECT_AMOUNT in agent.MOCK_SCENARIOS
    screen.button(key="demo-stop").click().run()
    assert not screen.session_state.demo_active and screen.chat_input


def test_demo_defaults_never_overwrite_configured_goals(monkeypatch):
    state = {"goal-kcal": 1200.0, "goal-carbs_g": 140.0}
    monkeypatch.setattr("guided_demo.st.session_state", state)
    apply_demo_goals()
    assert state == {"goal-kcal": 1200.0, "goal-carbs_g": 140.0, "goal-protein_g": 60.0}


def test_manual_inline_goals_save_with_sidebar_keys(monkeypatch):
    screen = start(monkeypatch)
    screen.chat_input[0].set_value(demo.CALCULATE).run()
    screen.button(key="next-goals").click().run()
    screen.number_input(key="demo-goal-kcal").set_value(1000)
    click(screen, "목표 저장")
    assert screen.number_input(key="goal-kcal").value == 1000
    assert not screen.session_state.demo_goal_editor


def test_no_swap_action_without_the_example_food_and_missing_pdf_is_explained(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "PDF_PATH", Path(tmp_path / "missing.pdf"))
    screen = start(monkeypatch)
    screen.number_input(key="goal-kcal").set_value(400).run()
    screen.chat_input[0].set_value(demo.RECOMMEND).run()
    meal = screen.session_state.turns[-1][1].meal
    assert meal and all(line.food["name"] != "닭가슴살" for line in meal.lines)
    assert not any(button.key == "next-swap" for button in screen.button)
    assert any(item.label == "추천 전후 영양 목표 비교하기" for item in screen.expander)
    send(screen, "next-pdf", demo.GUIDE)
    assert not screen.session_state.turns[-1][1].hits
    assert any("파일 없음" in item.value and "data/reference.pdf" in item.value for item in screen.info)
