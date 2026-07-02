from __future__ import annotations

import pandas as pd
import requests
import streamlit as st


TRACE_STEPS = ["query_understanding", "query_planning", "sql_generation"]


def main() -> None:
    st.set_page_config(page_title="NL2SQL", layout="wide")

    api_base_url = st.sidebar.text_input("API Base URL", "http://127.0.0.1:8000")
    debug = st.sidebar.checkbox("Debug", value=False)
    log_view = st.sidebar.radio(
        "当前查询日志",
        ["不查看", "Trace 日志", "Query Plan", "生成 SQL", "校验结果"],
    )

    if "question" not in st.session_state:
        st.session_state.question = ""

    with st.form("query_form", clear_on_submit=False):
        question = st.text_area(
            "输入问题",
            key="question",
            height=110,
            placeholder="例如：哪个电影类型收入最高？",
            label_visibility="collapsed",
        )
        submitted = st.form_submit_button("查询", type="primary", use_container_width=True)

    if submitted:
        if not question.strip():
            st.warning("请输入问题。")
        else:
            with st.spinner("正在查询..."):
                data = _call_query(api_base_url, question.strip(), debug)
            st.session_state.last_response = data

    data = st.session_state.get("last_response")
    if not data:
        return

    _render_sidebar_logs(data, log_view)

    if data.get("error"):
        st.error(data["error"])
        return

    if data.get("rows"):
        df = pd.DataFrame(data["rows"], columns=data.get("columns") or None)
        st.dataframe(df, use_container_width=True)
    elif data.get("columns"):
        st.dataframe(pd.DataFrame(columns=data["columns"]), use_container_width=True)

    if data.get("explanation"):
        st.write(data["explanation"])
    elif not data.get("rows") and not data.get("columns"):
        st.info("没有返回结果。")


def _call_query(api_base_url: str, question: str, debug: bool) -> dict:
    try:
        response = requests.post(
            f"{api_base_url.rstrip('/')}/query",
            json={"question": question, "debug": debug},
            timeout=120,
        )
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        return {
            "trace_id": None,
            "question": question,
            "sql": None,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "result_type": None,
            "explanation": None,
            "validation": {},
            "query_plan": {},
            "trace": {"trace_id": None, "events": []},
            "error": str(exc),
        }


def _render_trace(trace: dict) -> None:
    events = {event.get("step"): event for event in trace.get("events", [])}
    for step in TRACE_STEPS:
        event = events.get(step)
        label = step
        if event and event.get("status") == "failed":
            label = f"{step} - failed"
        with st.expander(label, expanded=bool(event and event.get("status") == "failed")):
            if not event:
                st.info("暂无该阶段日志。")
                continue
            if event.get("status") == "failed":
                st.error(event.get("error") or "阶段执行失败")
            st.write(f"status: {event.get('status')}")
            st.write(f"latency_ms: {event.get('latency_ms')}")
            st.json(
                {
                    "input": event.get("input"),
                    "output": event.get("output"),
                    "error": event.get("error"),
                }
            )


def _render_sidebar_logs(data: dict, log_view: str) -> None:
    if log_view == "不查看":
        return

    st.sidebar.divider()
    st.sidebar.caption(f"trace_id: {data.get('trace_id')}")

    if log_view == "Trace 日志":
        with st.sidebar:
            _render_trace(data.get("trace") or {})
    elif log_view == "Query Plan":
        st.sidebar.json(data.get("query_plan") or {})
    elif log_view == "生成 SQL":
        sql = data.get("sql")
        if sql:
            st.sidebar.code(sql, language="sql")
        else:
            st.sidebar.info("暂无 SQL。")
    elif log_view == "校验结果":
        st.sidebar.json(data.get("validation") or {})


if __name__ == "__main__":
    main()
