"""LangGraph StateGraph orchestrator for CampusIQ multi-agent workflows."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from agents.state import CampusIQAgentState
from agents.tools import AgentToolBox
from llm.client import HuggingFaceLLMService, LLMConfigurationError, LLMProviderError

ALLOWED_SPECIALISTS = (
    "student_search",
    "placement_analytics",
    "ml_prediction",
    "knowledge_retrieval",
    "report_generation",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_json_block(raw: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _heuristic_extract_params(query: str) -> dict[str, Any]:
    """Deterministic parameter extractor used to sanitize/augment LLM routing params."""
    q = query.lower()
    params: dict[str, Any] = {}

    for b in ("aiml", "cse", "ece", "ds", "it", "eee", "mech"):
        if re.search(rf"\b{b}\b", q):
            params["branch"] = b.upper()
            break

    cgpa_match = re.search(r"cgpa\s*(?:above|greater than|>=|>|at least)\s*(\d+(?:\.\d+)?)", q)
    if cgpa_match:
        params["min_cgpa"] = float(cgpa_match.group(1))

    known_skills = ["Python", "SQL", "Machine Learning", "FastAPI", "Data Analytics", "React", "Docker", "Java"]
    matched_skills = [sk for sk in known_skills if sk.lower() in q]
    if matched_skills:
        params["skills"] = matched_skills

    if "unplaced" in q:
        params["placement_status"] = "Unplaced"
    elif "placed" in q and "unplaced" not in q and "placement" not in q:
        params["placement_status"] = "Placed"

    if "eligible" in q:
        params["eligible_only"] = True
    if "internship" in q:
        params["has_internship"] = True
    return params


class CampusIQAgentOrchestrator:
    """Compiles and executes the CampusIQ LangGraph workflow."""

    def __init__(self, toolbox: AgentToolBox, llm_service: HuggingFaceLLMService) -> None:
        self.toolbox = toolbox
        self.llm_service = llm_service
        self.checkpointer = MemorySaver()
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(CampusIQAgentState)

        builder.add_node("supervisor", self._supervisor_node)
        builder.add_node("student_search", self._student_search_node)
        builder.add_node("placement_analytics", self._placement_analytics_node)
        builder.add_node("ml_prediction", self._ml_prediction_node)
        builder.add_node("knowledge_retrieval", self._knowledge_retrieval_node)
        builder.add_node("report_generation", self._report_generation_node)
        builder.add_node("final_response", self._final_response_node)

        builder.set_entry_point("supervisor")
        builder.add_conditional_edges(
            "supervisor",
            self._route_next,
            {
                "student_search": "student_search",
                "placement_analytics": "placement_analytics",
                "ml_prediction": "ml_prediction",
                "knowledge_retrieval": "knowledge_retrieval",
                "report_generation": "report_generation",
                "final_response": "final_response",
            },
        )

        for specialist in ALLOWED_SPECIALISTS:
            builder.add_conditional_edges(
                specialist,
                self._route_next,
                {
                    "student_search": "student_search",
                    "placement_analytics": "placement_analytics",
                    "ml_prediction": "ml_prediction",
                    "knowledge_retrieval": "knowledge_retrieval",
                    "report_generation": "report_generation",
                    "final_response": "final_response",
                },
            )

        builder.add_edge("final_response", END)
        return builder.compile(checkpointer=self.checkpointer)

    def _route_next(self, state: CampusIQAgentState) -> str:
        if state.get("error"):
            return "final_response"
        plan = state.get("plan") or []
        idx = int(state.get("step_index", 0))
        if idx < len(plan):
            nxt = plan[idx]
            if nxt in ALLOWED_SPECIALISTS:
                return nxt
        return "final_response"

    def _supervisor_node(self, state: CampusIQAgentState) -> dict[str, Any]:
        query = state["user_query"]
        history = state.get("conversation_history") or []
        trace = list(state.get("trace_events") or [])
        trace.append({"timestamp": _now_iso(), "node": "supervisor", "status": "Planning", "detail": "Routing request"})

        supervisor_prompt = (
            "You are the CampusIQ Supervisor Agent. Route the user's request to 1 to 3 ordered specialists.\n"
            f"Allowed specialists: {list(ALLOWED_SPECIALISTS)}.\n"
            "Rules:\n"
            "- Use 'student_search' for finding/filtering students by skills, CGPA, branch, internships, or profile.\n"
            "- Use 'placement_analytics' for placement percentages, salaries, branch/company comparisons, or trends.\n"
            "- Use 'ml_prediction' for estimating placement likelihood/probability from academic metrics.\n"
            "- Use 'knowledge_retrieval' for placement policies, eligibility rules, or uploaded document questions.\n"
            "- Use 'report_generation' as a final specialist when summarizing or generating a report from search/analytics.\n"
            "Return STRICT JSON ONLY with keys: plan (list of specialist names), routing_reason (string), params (object with optional keys: branch, min_cgpa, skills, placement_status, eligible_only, has_internship, student_id, ml_features).\n"
        )
        messages = [{"role": "system", "content": supervisor_prompt}]
        for h in history[-4:]:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": query})

        try:
            resp = self.llm_service.chat_completion(messages, temperature=0.0, max_tokens=400)
        except (LLMConfigurationError, LLMProviderError) as exc:
            trace.append({"timestamp": _now_iso(), "node": "supervisor", "status": "Failed", "detail": str(exc)})
            return {"status": "Failed", "error": str(exc), "trace_events": trace, "selected_agent": "supervisor"}

        parsed = _extract_json_block(resp.content) or {}
        raw_plan = parsed.get("plan") if isinstance(parsed.get("plan"), list) else []
        plan = [p for p in raw_plan if p in ALLOWED_SPECIALISTS][:3]

        if not plan:
            # Safe keyword validation fallback only if LLM omitted structured JSON list
            ql = query.lower()
            if any(w in ql for w in ("predict", "likelihood", "probability", "chance")):
                plan = ["ml_prediction"]
            elif any(w in ql for w in ("policy", "guideline", "document", "faq", "rule")):
                plan = ["knowledge_retrieval"]
            elif any(w in ql for w in ("find", "search", "students", "who know")):
                plan = ["student_search", "report_generation"] if "summar" in ql or "report" in ql else ["student_search"]
            else:
                plan = ["placement_analytics"]

        params = parsed.get("params") if isinstance(parsed.get("params"), dict) else {}
        heuristic_params = _heuristic_extract_params(query)
        for k, v in heuristic_params.items():
            params.setdefault(k, v)

        routing_reason = str(parsed.get("routing_reason") or f"Routed to {' -> '.join(plan)}")
        trace.append(
            {
                "timestamp": _now_iso(),
                "node": "supervisor",
                "status": "Completed",
                "detail": f"Plan={plan}; Reason={routing_reason}",
            }
        )
        return {
            "plan": plan,
            "step_index": 0,
            "selected_agent": plan[0],
            "routing_reason": routing_reason,
            "extracted_params": params,
            "status": "Planning",
            "tool_calls": list(state.get("tool_calls") or []),
            "tool_results": dict(state.get("tool_results") or {}),
            "sources": list(state.get("sources") or []),
            "trace_events": trace,
            "retry_count": int(state.get("retry_count", 0)),
        }

    def _student_search_node(self, state: CampusIQAgentState) -> dict[str, Any]:
        params = state.get("extracted_params") or {}
        tool_calls = list(state.get("tool_calls") or [])
        tool_results = dict(state.get("tool_results") or {})
        sources = list(state.get("sources") or [])
        trace = list(state.get("trace_events") or [])
        trace.append({"timestamp": _now_iso(), "node": "student_search", "status": "Searching", "detail": "Running hybrid student search"})

        try:
            if params.get("student_id"):
                res = self.toolbox.get_student_profile(int(params["student_id"]))
                tool_calls.append({"tool": "get_student_profile", "args": {"student_id": params["student_id"]}, "status": "ok"})
                tool_results["student_profile"] = res
                sources.append({"type": "database", "name": "students", "detail": f"student_id={params['student_id']}"})
            else:
                search_args = {
                    "query": state["user_query"],
                    "branch": params.get("branch"),
                    "min_cgpa": params.get("min_cgpa"),
                    "skills": params.get("skills"),
                    "placement_status": params.get("placement_status"),
                    "eligible_only": params.get("eligible_only"),
                    "has_internship": params.get("has_internship"),
                }
                res = self.toolbox.search_students(**search_args)
                tool_calls.append(
                    {
                        "tool": "search_students",
                        "args": {k: v for k, v in search_args.items() if v is not None},
                        "status": "ok",
                        "result_count": res["total"],
                    }
                )
                tool_results["student_search"] = res
                sources.append({"type": "hybrid_search", "name": "MySQL + Student FAISS Index", "detail": f"{res['total']} matched"})
        except Exception as exc:
            tool_calls.append({"tool": "search_students", "status": "failed", "error": str(exc)})
            trace.append({"timestamp": _now_iso(), "node": "student_search", "status": "Failed", "detail": str(exc)})
            return {
                "error": f"Student Search Agent error: {exc}",
                "status": "Failed",
                "tool_calls": tool_calls,
                "trace_events": trace,
                "step_index": int(state.get("step_index", 0)) + 1,
            }

        trace.append({"timestamp": _now_iso(), "node": "student_search", "status": "Completed", "detail": "Search completed"})
        return {
            "selected_agent": "student_search",
            "status": "Searching",
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "sources": sources,
            "trace_events": trace,
            "step_index": int(state.get("step_index", 0)) + 1,
        }

    def _placement_analytics_node(self, state: CampusIQAgentState) -> dict[str, Any]:
        tool_calls = list(state.get("tool_calls") or [])
        tool_results = dict(state.get("tool_results") or {})
        sources = list(state.get("sources") or [])
        trace = list(state.get("trace_events") or [])
        trace.append({"timestamp": _now_iso(), "node": "placement_analytics", "status": "Retrieving data", "detail": "Querying MySQL analytics"})

        q = state["user_query"].lower()
        try:
            if "branch" in q:
                res = self.toolbox.get_branch_placement_report()
                tool_name = "get_branch_placement_report"
            elif "company" in q or "companies" in q or "drive" in q:
                res = self.toolbox.get_company_placement_report()
                tool_name = "get_company_placement_report"
            else:
                res = self.toolbox.get_placement_statistics()
                tool_name = "get_placement_statistics"

            tool_calls.append({"tool": tool_name, "args": {}, "status": "ok"})
            tool_results["placement_analytics"] = res
            sources.append({"type": "database", "name": "MySQL campusiq_db", "detail": tool_name})
        except Exception as exc:
            tool_calls.append({"tool": "placement_analytics", "status": "failed", "error": str(exc)})
            trace.append({"timestamp": _now_iso(), "node": "placement_analytics", "status": "Failed", "detail": str(exc)})
            return {
                "error": f"Placement Analytics Agent error: {exc}",
                "status": "Failed",
                "tool_calls": tool_calls,
                "trace_events": trace,
                "step_index": int(state.get("step_index", 0)) + 1,
            }

        trace.append({"timestamp": _now_iso(), "node": "placement_analytics", "status": "Completed", "detail": "Analytics retrieved"})
        return {
            "selected_agent": "placement_analytics",
            "status": "Retrieving data",
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "sources": sources,
            "trace_events": trace,
            "step_index": int(state.get("step_index", 0)) + 1,
        }

    def _ml_prediction_node(self, state: CampusIQAgentState) -> dict[str, Any]:
        params = state.get("extracted_params") or {}
        tool_calls = list(state.get("tool_calls") or [])
        tool_results = dict(state.get("tool_results") or {})
        sources = list(state.get("sources") or [])
        trace = list(state.get("trace_events") or [])
        trace.append({"timestamp": _now_iso(), "node": "ml_prediction", "status": "Running prediction", "detail": "Validating features & running ML model"})

        ml_features = params.get("ml_features") if isinstance(params.get("ml_features"), dict) else None
        if not ml_features:
            # Parse inline numbers if user provided them in text, otherwise explain required fields cleanly
            q = state["user_query"]
            cgpa_m = re.search(r"cgpa\s*[:=]?\s*(\d+(?:\.\d+)?)", q, flags=re.I)
            if cgpa_m:
                intern_m = re.search(r"internships?\s*[:=]?\s*(\d+)", q, flags=re.I)
                proj_m = re.search(r"projects?\s*[:=]?\s*(\d+)", q, flags=re.I)
                apt_m = re.search(r"aptitude\w*\s*[:=]?\s*(\d+(?:\.\d+)?)", q, flags=re.I)
                soft_m = re.search(r"soft\s*skills?\w*\s*[:=]?\s*(\d+(?:\.\d+)?)", q, flags=re.I)
                ssc_m = re.search(r"ssc\w*\s*[:=]?\s*(\d+(?:\.\d+)?)", q, flags=re.I)
                hsc_m = re.search(r"hsc\w*\s*[:=]?\s*(\d+(?:\.\d+)?)", q, flags=re.I)
                ml_features = {
                    "CGPA": float(cgpa_m.group(1)),
                    "Internships": int(intern_m.group(1)) if intern_m else 1,
                    "Projects": int(proj_m.group(1)) if proj_m else 2,
                    "Workshops/Certifications": 1,
                    "AptitudeTestScore": float(apt_m.group(1)) if apt_m else 75.0,
                    "SoftSkillsRating": float(soft_m.group(1)) if soft_m else 4.0,
                    "ExtracurricularActivities": "Yes",
                    "PlacementTraining": "Yes",
                    "SSC_Marks": float(ssc_m.group(1)) if ssc_m else 80.0,
                    "HSC_Marks": float(hsc_m.group(1)) if hsc_m else 80.0,
                }

        if not ml_features:
            msg = (
                "To estimate placement likelihood, please provide student metrics (at minimum CGPA, "
                "and optionally Internships, Projects, AptitudeTestScore, SoftSkillsRating, SSC_Marks, HSC_Marks), "
                "or use the Placement Prediction page."
            )
            tool_calls.append({"tool": "predict_placement", "status": "validation_needed"})
            tool_results["ml_prediction"] = {"validation_error": msg}
            trace.append({"timestamp": _now_iso(), "node": "ml_prediction", "status": "Completed", "detail": "Missing input features"})
            return {
                "selected_agent": "ml_prediction",
                "tool_calls": tool_calls,
                "tool_results": tool_results,
                "trace_events": trace,
                "step_index": int(state.get("step_index", 0)) + 1,
            }

        try:
            pred = self.toolbox.predict_placement(ml_features)
            tool_calls.append({"tool": "predict_placement", "args": ml_features, "status": "ok"})
            tool_results["ml_prediction"] = pred
            sources.append({"type": "ml_model", "name": pred.get("model_used", "CampusIQ ML"), "detail": "Persisted scikit-learn/XGBoost pipeline"})
        except Exception as exc:
            tool_calls.append({"tool": "predict_placement", "status": "failed", "error": str(exc)})
            trace.append({"timestamp": _now_iso(), "node": "ml_prediction", "status": "Failed", "detail": str(exc)})
            return {
                "error": f"ML Prediction Agent error: {exc}",
                "status": "Failed",
                "tool_calls": tool_calls,
                "trace_events": trace,
                "step_index": int(state.get("step_index", 0)) + 1,
            }

        trace.append({"timestamp": _now_iso(), "node": "ml_prediction", "status": "Completed", "detail": "Prediction completed"})
        return {
            "selected_agent": "ml_prediction",
            "status": "Running prediction",
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "sources": sources,
            "trace_events": trace,
            "step_index": int(state.get("step_index", 0)) + 1,
        }

    def _knowledge_retrieval_node(self, state: CampusIQAgentState) -> dict[str, Any]:
        tool_calls = list(state.get("tool_calls") or [])
        tool_results = dict(state.get("tool_results") or {})
        sources = list(state.get("sources") or [])
        trace = list(state.get("trace_events") or [])
        trace.append({"timestamp": _now_iso(), "node": "knowledge_retrieval", "status": "Retrieving data", "detail": "Searching institutional FAISS knowledge base"})

        try:
            chunks = self.toolbox.search_placement_documents(state["user_query"], top_k=5)
            tool_calls.append({"tool": "search_placement_documents", "args": {"query": state["user_query"]}, "status": "ok", "result_count": len(chunks)})
            tool_results["knowledge_retrieval"] = chunks
            for c in chunks:
                sources.append({"type": "document", "name": c["source_filename"], "location": c["location_label"], "score": c["score"]})
        except Exception as exc:
            tool_calls.append({"tool": "search_placement_documents", "status": "failed", "error": str(exc)})
            trace.append({"timestamp": _now_iso(), "node": "knowledge_retrieval", "status": "Failed", "detail": str(exc)})
            return {
                "error": f"Knowledge Retrieval Agent error: {exc}",
                "status": "Failed",
                "tool_calls": tool_calls,
                "trace_events": trace,
                "step_index": int(state.get("step_index", 0)) + 1,
            }

        trace.append({"timestamp": _now_iso(), "node": "knowledge_retrieval", "status": "Completed", "detail": f"Retrieved {len(chunks)} chunks"})
        return {
            "selected_agent": "knowledge_retrieval",
            "status": "Retrieving data",
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "sources": sources,
            "trace_events": trace,
            "step_index": int(state.get("step_index", 0)) + 1,
        }

    def _report_generation_node(self, state: CampusIQAgentState) -> dict[str, Any]:
        tool_calls = list(state.get("tool_calls") or [])
        tool_results = dict(state.get("tool_results") or {})
        trace = list(state.get("trace_events") or [])
        trace.append({"timestamp": _now_iso(), "node": "report_generation", "status": "Generating report", "detail": "Building analytical summary"})

        students = tool_results.get("student_search", {}).get("items")
        analytics = tool_results.get("placement_analytics")
        try:
            rep = self.toolbox.generate_placement_report(analytics=analytics, students=students)
            tool_calls.append({"tool": "generate_placement_report", "status": "ok"})
            tool_results["report_generation"] = rep
        except Exception as exc:
            tool_calls.append({"tool": "generate_placement_report", "status": "failed", "error": str(exc)})
            trace.append({"timestamp": _now_iso(), "node": "report_generation", "status": "Failed", "detail": str(exc)})
            return {
                "error": f"Report Generation Agent error: {exc}",
                "status": "Failed",
                "tool_calls": tool_calls,
                "trace_events": trace,
                "step_index": int(state.get("step_index", 0)) + 1,
            }

        trace.append({"timestamp": _now_iso(), "node": "report_generation", "status": "Completed", "detail": "Report summary generated"})
        return {
            "selected_agent": "report_generation",
            "status": "Generating report",
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "trace_events": trace,
            "step_index": int(state.get("step_index", 0)) + 1,
        }

    def _final_response_node(self, state: CampusIQAgentState) -> dict[str, Any]:
        trace = list(state.get("trace_events") or [])
        if state.get("error"):
            trace.append({"timestamp": _now_iso(), "node": "final_response", "status": "Failed", "detail": state["error"]})
            return {"status": "Failed", "final_answer": f"Unable to complete request: {state['error']}", "trace_events": trace}

        tool_results = state.get("tool_results") or {}
        sources = state.get("sources") or []
        history = state.get("conversation_history") or []

        system_prompt = (
            "You are CampusIQ AI Assistant. Write a clear, accurate, grounded response ONLY from the verified tool results below. "
            "Never invent student records, placement statistics, salaries, or policy rules. "
            "If document chunks were retrieved, cite their filenames and pages/sections. "
            "If ML prediction results are present, include the disclaimer that it is an estimate, not a guarantee. "
            "If a tool returned 0 matching records or empty documents, state that clearly."
        )
        messages = [{"role": "system", "content": system_prompt}]
        for h in history[-4:]:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"User Request: {state['user_query']}\n\n"
                    f"Verified Tool Results (JSON):\n{json.dumps(tool_results, default=str)[:9000]}\n\n"
                    f"Verified Sources:\n{json.dumps(sources, default=str)}"
                ),
            }
        )

        try:
            resp = self.llm_service.chat_completion(messages)
            trace.append({"timestamp": _now_iso(), "node": "final_response", "status": "Completed", "detail": "Grounded response synthesized"})
            return {"status": "Completed", "final_answer": resp.content, "trace_events": trace}
        except (LLMConfigurationError, LLMProviderError) as exc:
            trace.append({"timestamp": _now_iso(), "node": "final_response", "status": "Failed", "detail": str(exc)})
            return {"status": "Failed", "error": str(exc), "final_answer": f"LLM synthesis failed: {exc}", "trace_events": trace}

    def run(self, initial_state: CampusIQAgentState) -> dict[str, Any]:
        start = time.perf_counter()
        config = {"configurable": {"thread_id": initial_state["thread_id"]}}
        final_state = self.graph.invoke(initial_state, config=config)
        final_state["duration_ms"] = round((time.perf_counter() - start) * 1000, 2)
        return final_state
