"""Session-only demo progress and contextual Streamlit actions."""

import streamlit as st

import demo_prompts as demo
from agent import MOCK_SCENARIOS, QUESTIONS, Mode
from ui import LABELS, render_impact

STEPS = ("음식 영양성분 계산", "섭취 기록 확정", "영양 목표 설정", "남은 목표에 맞춰 저녁 추천",
         "추천 식단 음식 대체", "영양 가이드 검색", "모호한 중량 처리")
DEMO_GOALS = {"kcal": 820.0, "protein_g": 60.0}


def prefill_chat(prompt):
    st.session_state["nutriagent_chat"] = prompt


def prompt_button(label, prompt, mode, key):
    if mode != Mode.MOCK or prompt in MOCK_SCENARIOS:
        st.button(label, key=key, on_click=prefill_chat, args=(prompt,))


def latest_meal(turns):
    return next((reply.meal for _, reply in reversed(turns) if reply.meal), None)


def can_swap(turns):
    meal = latest_meal(turns)
    return meal is not None and any(line.food["name"] == "닭가슴살" for line in meal.lines)


def progress(turns, active_ids, goals):
    replies = [reply for _, reply in turns]
    return (
        any(reply.kind == "intake" and reply.meal for reply in replies),
        bool(active_ids),
        any(value is not None for value in goals.values()),
        any(reply.candidates for reply in replies),
        any(reply.previous_meal and reply.meal for reply in replies),
        any(reply.hits for reply in replies),
        any(reply.needs_clarification and reply.text == QUESTIONS["quantity"] for reply in replies),
    )


def set_flag(key, value):
    st.session_state[key] = value


def stop_guide():
    set_flag("demo_active", False)
    set_flag("demo_goal_editor", False)


def apply_demo_goals():
    for key, value in DEMO_GOALS.items():
        widget_key = f"goal-{key}"
        if st.session_state.get(widget_key) is None:
            st.session_state[widget_key] = value


def _save_inline_goals():
    for key in LABELS:
        st.session_state[f"goal-{key}"] = st.session_state[f"demo-goal-{key}"]
    set_flag("demo_goal_editor", False)


def _open_inline_goals():
    for key in LABELS:
        st.session_state[f"demo-goal-{key}"] = st.session_state.get(f"goal-{key}")
    set_flag("demo_goal_editor", True)


def goal_action(*, key):
    st.button("영양 목표 설정하기", key=key, on_click=_open_inline_goals)


def render_inline_goals():
    if st.session_state.get("demo_goal_editor"):
        with st.form("demo-inline-goals"):
            for key, label in LABELS.items():
                st.number_input(label, min_value=0.01, value=None, step=1.0, key=f"demo-goal-{key}")
            st.form_submit_button("목표 저장", on_click=_save_inline_goals)
        st.button("목표 입력 닫기", on_click=set_flag, args=("demo_goal_editor", False))


def pdf_notice(status, mirror):
    st.info(f"영양 가이드 PDF · {status}. 검증된 사본을 data/reference.pdf에 저장한 뒤 다시 검색하세요.")
    st.link_button("검증된 PDF 다운로드", mirror)


def render_guide(turns, records, active_ids, goals, mode, pdf_status, mirror):
    done = progress(turns, active_ids, goals)
    skipped = st.session_state.get("demo_skip_pdf") and pdf_status != "SHA-256 일치" and not done[5]
    outstanding = next((index for index, value in enumerate(done) if not value and not (index == 5 and skipped)), None)
    st.progress(sum(done) / len(STEPS), text=f"단계별 체험 · {sum(done)} / {len(STEPS)} 완료")
    if outstanding is None:
        st.success("단계별 체험 완료" if not skipped else "PDF 검색을 제외한 체험 완료")
    else:
        st.markdown(f"**{outstanding + 1}. {STEPS[outstanding]}**")
        if outstanding == 0:
            prompt_button("시연 음식 계산하기", demo.CALCULATE, mode, "guided-calculate")
        elif outstanding == 1:
            if any(reply.kind == "intake" and reply.meal and index not in records
                   for index, (_, reply) in enumerate(turns)):
                st.info("계산 결과 아래의 **오늘 섭취 기록에 추가** 버튼으로 기록을 확정하세요.")
            else:
                st.info("오늘 유효한 기록이 없습니다. 음식을 다시 계산하고 새 결과에서 기록을 확정하세요.")
                prompt_button("시연 음식 계산하기", demo.CALCULATE, mode, "guided-recalculate")
        elif outstanding == 2:
            st.caption("열량 820 kcal와 단백질 60 g은 기능 체험용이며 하루 권장 섭취량이 아닙니다.")
            st.button("시연용 영양 목표 적용하기", on_click=apply_demo_goals)
            goal_action(key="guided-goals")
        elif outstanding == 3:
            prompt_button("남은 영양 목표에 맞춰 저녁 추천받기", demo.RECOMMEND, mode, "guided-recommend")
        elif outstanding == 4:
            if can_swap(turns):
                prompt_button("추천 식단의 음식 바꾸기", demo.SWAP, mode, "guided-swap")
            else:
                st.caption("예시 대체에는 기준 식단에 닭가슴살이 필요합니다.")
                prompt_button("닭가슴살이 포함된 식단 계산하기", demo.ADD_FOOD, mode, "guided-swap-reference")
        elif outstanding == 5:
            if pdf_status == "SHA-256 일치":
                prompt_button("영양 가이드 검색하기", demo.GUIDE, mode, "guided-pdf")
            else:
                pdf_notice(pdf_status, mirror)
                st.button("PDF 검색 건너뛰기", on_click=set_flag, args=("demo_skip_pdf", True))
        else:
            prompt_button("모호한 중량 입력 체험하기", demo.CLARIFY, mode, "guided-clarify")
    st.button("체험 종료 · 일반 채팅 계속하기", key="demo-stop", on_click=stop_guide)
    return outstanding


def render_followups(turns, records, active_ids, goals, mode, pdf_status, mirror, guide_step=None):
    turn_id = len(turns) - 1
    question, reply = turns[turn_id]
    st.markdown("**다음으로 무엇을 하시겠어요?**")
    if reply.kind == "intake":
        saved = records.get(turn_id)
        if not saved:
            st.caption("오늘의 누적값에 반영하려면 위의 **오늘 섭취 기록에 추가** 버튼으로 확정하세요.")
        elif turn_id in active_ids:
            st.caption("섭취 기록이 완료되었습니다. 오늘의 영양 목표를 설정하면 부족한 영양소에 맞춰 다음 식사를 추천받을 수 있습니다.")
        else:
            st.caption("이 계산은 오늘 섭취 기록에 포함되지 않습니다. 기록하려면 음식을 다시 계산하세요.")
    if reply.previous_meal and reply.meal:
        st.caption("위 대체 전후의 영양소 변화와 목표 영향을 확인하세요. 대체 결과는 확정 섭취 기록에 반영되지 않았습니다.")
    if reply.candidates:
        if guide_step != 4 and can_swap(turns):
            prompt_button("추천 식단의 음식 바꾸기", demo.SWAP, mode, "next-swap")
        with st.expander("추천 전후 영양 목표 비교하기"):
            render_impact(reply)
    if reply.needs_clarification:
        if mode == Mode.OLLAMA:
            st.caption("질문에 나온 음식 이름이나 중량을 채팅으로 보충하세요.")
        else:
            prompt_button("중량을 명시한 예시 사용하기", demo.CORRECT_AMOUNT, mode, "next-correction")
    if reply.hits:
        prompt_button("다른 영양 가이드 키워드 검색", demo.OTHER_GUIDE, mode, "next-other-pdf")
        if st.session_state.get("demo_active"):
            if all(progress(turns, active_ids, goals)):
                st.button("단계별 체험 완료", on_click=stop_guide)
            elif guide_step != 6:
                prompt_button("모호한 중량 입력 체험하기", demo.CLARIFY, mode, "next-clarify")
    if not any(value is not None for value in goals.values()):
        if guide_step != 2:
            goal_action(key="next-goals")
    elif guide_step != 3 and not reply.candidates:
        prompt_button("남은 영양 목표에 맞춰 저녁 추천받기", demo.RECOMMEND, mode, "next-recommend")
    prompt_button("다른 음식 추가하기", demo.ADD_FOOD, mode, "next-food")
    if guide_step != 5 and not reply.hits:
        attempted_pdf = question in {demo.GUIDE, demo.OTHER_GUIDE} or any(
            call["tool"] == "search_guidelines" for call in reply.tool_log
        )
        if attempted_pdf and pdf_status != "SHA-256 일치":
            pdf_notice(pdf_status, mirror)
        else:
            prompt_button("영양 가이드 검색하기", demo.GUIDE, mode, "next-pdf")
