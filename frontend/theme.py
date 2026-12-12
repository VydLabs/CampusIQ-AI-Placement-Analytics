"""Centralized visual theme tokens and reusable UI components for CampusIQ.

Note: No external visual reference image was attached; this uses a neutral,
cohesive institutional-analytics design system configured via central tokens
so it can be updated in one place when a reference image is supplied.
"""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

PALETTE = {
    "bg_page": "#F8FAFC",
    "bg_card": "#FFFFFF",
    "bg_sidebar": "#0F172A",
    "border": "#E2E8F0",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
    "primary": "#2563EB",
    "primary_soft": "#EFF6FF",
    "success": "#059669",
    "success_soft": "#ECFDF5",
    "warning": "#D97706",
    "warning_soft": "#FFFBEB",
    "danger": "#DC2626",
    "danger_soft": "#FEF2F2",
    "accent": "#0EA5E9",
}

PLOTLY_COLORS = ["#2563EB", "#0EA5E9", "#10B981", "#F59E0B", "#6366F1", "#EC4899"]


def inject_theme_css() -> None:
    """Inject consistent CampusIQ CSS tokens and card/sidebar styles."""
    st.markdown(
        f"""
<style>
.stApp {{
    background-color: {PALETTE['bg_page']};
    color: {PALETTE['text_primary']};
}}
.stMainBlockContainer, .block-container {{
    max-width: 1380px !important;
    padding-top: 3.25rem !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
}}
[data-testid="stSidebar"] {{
    background-color: {PALETTE['bg_sidebar']};
}}
[data-testid="stSidebar"] * {{
    color: #E2E8F0;
}}
[data-testid="stSidebar"] .stSelectbox label,
[data-testid="stSidebar"] .stRadio label {{
    color: #CBD5E1 !important;
}}
[data-testid="stSidebar"] button {{
    background-color: #1E293B !important;
    color: #F8FAFC !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
}}
[data-testid="stSidebar"] button:hover {{
    background-color: {PALETTE['primary']} !important;
    border-color: {PALETTE['primary']} !important;
    color: #FFFFFF !important;
}}
[data-testid="stSidebar"] button * {{
    color: #F8FAFC !important;
}}
.ciq-header {{
    background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%);
    color: #FFFFFF;
    padding: 1.25rem 1.5rem;
    border-radius: 14px;
    margin-bottom: 1.25rem;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
}}
.ciq-header h1 {{
    margin: 0;
    font-size: 1.55rem;
    font-weight: 700;
    color: #FFFFFF;
}}
.ciq-header p {{
    margin: 0.3rem 0 0 0;
    font-size: 0.92rem;
    color: #CBD5E1;
}}
.ciq-card {{
    background-color: {PALETTE['bg_card']};
    border: 1px solid {PALETTE['border']};
    border-radius: 12px;
    padding: 1rem 1.15rem;
    margin-bottom: 0.9rem;
    box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
    min-height: 112px;
}}
.ciq-kpi-label {{
    font-size: 0.78rem;
    font-weight: 600;
    color: {PALETTE['text_muted']};
    text-transform: uppercase;
    letter-spacing: 0.04em;
}}
.ciq-kpi-value {{
    font-size: 1.32rem;
    font-weight: 700;
    color: {PALETTE['text_primary']};
    margin-top: 0.25rem;
    overflow-wrap: anywhere;
}}
.ciq-kpi-sub {{
    font-size: 0.78rem;
    color: {PALETTE['text_secondary']};
    margin-top: 0.2rem;
}}
.ciq-badge {{
    display: inline-block;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    margin-right: 0.35rem;
    margin-bottom: 0.35rem;
}}
.ciq-badge-blue {{ background: {PALETTE['primary_soft']}; color: {PALETTE['primary']}; }}
.ciq-badge-green {{ background: {PALETTE['success_soft']}; color: {PALETTE['success']}; }}
.ciq-badge-amber {{ background: {PALETTE['warning_soft']}; color: {PALETTE['warning']}; }}
.ciq-badge-red {{ background: {PALETTE['danger_soft']}; color: {PALETTE['danger']}; }}
</style>
""",
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str, badge: str | None = None) -> None:
    badge_html = f'<span class="ciq-badge ciq-badge-blue">{html.escape(badge)}</span>' if badge else ""
    html_block = (
        f'<div class="ciq-header">'
        f"{badge_html}"
        f"<h1>{html.escape(title)}</h1>"
        f"<p>{html.escape(subtitle)}</p>"
        f"</div>"
    )
    st.markdown(html_block, unsafe_allow_html=True)


def render_kpi_card(label: str, value: Any, subtitle: str = "") -> None:
    val_str = "N/A" if value is None else str(value)
    html_block = (
        f'<div class="ciq-card">'
        f'<div class="ciq-kpi-label">{html.escape(label)}</div>'
        f'<div class="ciq-kpi-value">{html.escape(val_str)}</div>'
        f'<div class="ciq-kpi-sub">{html.escape(subtitle)}</div>'
        f"</div>"
    )
    st.markdown(html_block, unsafe_allow_html=True)


def apply_plotly_theme(fig: Any, height: int = 360) -> Any:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=24, r=24, t=44, b=24),
        font=dict(color=PALETTE["text_primary"], size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=PLOTLY_COLORS,
    )
    return fig
