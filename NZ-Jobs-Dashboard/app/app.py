import json
import os
import re
import pandas as pd
import streamlit as st
from pathlib import Path
from build_info import LAST_SYNC

st.set_page_config(
    page_title="NZ Analyst Jobs Explorer",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
DATA_PATH = PROJECT_DIR / "data" / "gold" / "analyst_roles.parquet"
DATASET_URL = "https://openjobdata.com"
DOCS_URL = "https://openjobdata.com/documentation"

SOURCE_LABELS = {
    "seek": "SEEK NZ",
    "trademe": "Trade Me Jobs",
    "linkedin": "LinkedIn NZ",
    "govt": "NZ Government",
    "hf": "Cached mirror",
}

ACCENT = "#2dd4bf"
ACCENT_2 = "#60a5fa"
INK = "#0a0f1c"


def inject_custom_css():
    st.markdown(
        """
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

            .stApp {
                background: #0a0f1c;
                color: #e6eaf2;
            }

            .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6,
            .stApp p, .stApp span, .stApp label {
                font-family: 'Inter', 'Helvetica Neue', sans-serif;
            }

            section[data-testid="stSidebar"] {
                background: #0d1426;
                border-right: 1px solid rgba(148, 163, 184, 0.12);
            }

            section[data-testid="stSidebar"] p,
            section[data-testid="stSidebar"] span,
            section[data-testid="stSidebar"] label {
                color: #94a3b8;
            }

            /* Hero */
            .hero {
                padding: 1.4rem 0 0.6rem 0;
            }
            .hero-pill {
                display: inline-flex;
                align-items: center;
                gap: 8px;
                padding: 6px 14px;
                border-radius: 999px;
                border: 1px solid rgba(45, 212, 191, 0.35);
                background: rgba(45, 212, 191, 0.08);
                color: #5eead4;
                font-size: 0.7rem;
                font-weight: 700;
                letter-spacing: 0.14em;
                text-transform: uppercase;
            }
            .hero h1 {
                font-size: 2.5rem;
                font-weight: 800;
                letter-spacing: -0.02em;
                line-height: 1.08;
                margin: 0.9rem 0 0.5rem;
                background: linear-gradient(92deg, #5eead4 10%, #60a5fa 90%);
                -webkit-background-clip: text;
                background-clip: text;
                color: transparent;
            }
            .hero p {
                color: #94a3b8;
                font-size: 1.02rem;
                line-height: 1.55;
                margin: 0;
                max-width: 760px;
            }

            /* KPI cards */
            .kpi-card {
                background: linear-gradient(155deg, rgba(45, 212, 191, 0.09), rgba(96, 165, 250, 0.05) 55%, rgba(148, 163, 184, 0.05));
                border: 1px solid rgba(148, 163, 184, 0.16);
                border-radius: 18px;
                padding: 1.05rem 1.15rem 0.9rem;
                box-shadow: 0 10px 30px rgba(2, 6, 23, 0.35);
            }
            .kpi-label {
                font-size: 0.68rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.1em;
                color: #94a3b8;
            }
            .kpi-value {
                font-size: 2rem;
                font-weight: 800;
                color: #5eead4;
                margin-top: 0.2rem;
                line-height: 1.05;
                font-variant-numeric: tabular-nums;
            }
            .kpi-sub {
                font-size: 0.78rem;
                color: #64748b;
                margin-top: 0.25rem;
            }

            /* Freshness strip */
            .meta-strip {
                border: 1px solid rgba(148, 163, 184, 0.18);
                background: rgba(148, 163, 184, 0.05);
                border-radius: 14px;
                padding: 0.7rem 1rem;
                font-size: 0.88rem;
                color: #94a3b8;
            }
            .meta-strip strong {
                color: #cbd5e1;
            }
            .meta-sep {
                margin: 0 8px;
                color: #475569;
            }
            .dot {
                display: inline-block;
                width: 9px;
                height: 9px;
                border-radius: 50%;
                background: #2dd4bf;
                box-shadow: 0 0 10px #2dd4bf;
                margin-right: 8px;
            }

            /* Chart cards */
            .card-title {
                font-size: 1.02rem;
                font-weight: 700;
                color: #f1f5f9;
                margin-bottom: 0.35rem;
                letter-spacing: -0.01em;
            }
            .chart-empty {
                color: #64748b;
                font-size: 0.9rem;
                padding: 2rem 0;
                text-align: center;
            }
            .section-note {
                color: #94a3b8;
                font-size: 0.94rem;
                line-height: 1.5;
            }
            .footer-note {
                text-align: center;
                color: #64748b;
                font-size: 0.8rem;
                padding: 1.8rem 0 1rem;
            }

            /* Tabs */
            .stTabs [data-baseweb="tab-list"] {
                gap: 8px;
            }
            .stTabs [data-baseweb="tab"] {
                border-radius: 10px;
                padding: 8px 18px;
                font-weight: 600;
            }

            /* Buttons */
            .stButton button,
            .stDownloadButton button,
            .stForm button {
                border-radius: 10px;
                font-weight: 600;
            }

            /* Sidebar widgets */
            section[data-testid="stSidebar"] input[type="text"],
            section[data-testid="stSidebar"] input[type="date"],
            section[data-testid="stSidebar"] select,
            section[data-testid="stSidebar"] textarea {
                background: #0a0f1c;
                color: #e6eaf2;
                border: 1px solid rgba(148, 163, 184, 0.25);
                border-radius: 10px;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_file_timestamp(file_mtime: float) -> str:
    return (
        pd.to_datetime(file_mtime, unit="s", utc=True)
        .tz_convert("Pacific/Auckland")
        .strftime("%Y-%m-%d %H:%M NZ")
    )


def format_date(value) -> str:
    if pd.isna(value):
        return "N/A"
    return pd.to_datetime(value).strftime("%Y-%m-%d")


@st.cache_data
def load_data(path_str: str, file_mtime: float) -> pd.DataFrame:
    _ = file_mtime
    df = pd.read_parquet(path_str)

    for col in ["Date Posted", "Date Closed"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    text_cols = [
        "Source",
        "Company",
        "Job Group",
        "Job Title",
        "Department",
        "Job Type",
        "Work Setup",
        "Remote",
        "Job Status",
        "Application Link",
    ]
    for col in text_cols:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str)

    return df


JOB_HUNT_SCORES_PATH = Path(os.environ.get("NZ_JOBS_SCORES", str(PROJECT_DIR / "nz-job-hunt" / "scores.json")))
JOB_HUNT_TRACKER_PATH = Path(os.environ.get("NZ_JOBS_TRACKER", str(PROJECT_DIR / "nz-job-hunt" / "applications.xlsx")))


@st.cache_data
def load_tracker_file(path_str: str, file_mtime: float) -> pd.DataFrame | None:
    _ = file_mtime
    try:
        return pd.read_excel(path_str, sheet_name="Applications")
    except Exception:
        return None


def read_tracker_upload(uploaded) -> pd.DataFrame | None:
    try:
        return pd.read_excel(uploaded, sheet_name="Applications")
    except Exception:
        return None


def tracker_recommendation(fit, ats) -> str:
    try:
        fit = float(fit)
    except (TypeError, ValueError):
        fit = 0.0
    if fit >= 75:
        base = "Apply"
    elif fit >= 60:
        base = "Consider"
    else:
        base = "Skip"
    try:
        ats = float(ats)
    except (TypeError, ValueError):
        ats = None
    if ats is not None and ats < 60 and base != "Skip":
        return "Tailor first"
    return base


@st.cache_data
def _job_key(v) -> str:
    s = str(v or "").strip()
    m = re.search(r"/job/(\d+)", s)
    return m.group(1) if m else s.lower()


def load_job_hunt_scores() -> dict:
    path = JOB_HUNT_SCORES_PATH
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    items = data if isinstance(data, list) else [data]
    lookup: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        jd_key = str(item.get("jd") or "").strip()
        if not jd_key:
            continue
        lookup[jd_key] = item
        jid = _job_key(jd_key)
        if jid:
            lookup["job:" + jid] = item
    return lookup


def recommend_action(band: str, fit_score, ats_score) -> str:
    band_l = str(band or "").strip().lower()
    if band_l == "strong":
        return "Apply"
    if band_l == "possible":
        return "Consider"
    if band_l == "skip":
        return "Skip"
    try:
        fit = float(fit_score or 0)
    except (TypeError, ValueError):
        fit = 0.0
    if fit >= 75:
        return "Apply"
    if fit >= 60:
        return "Consider"
    return "Skip"


def apply_scores(df: pd.DataFrame, scores: dict) -> pd.DataFrame:
    if df.empty or not scores:
        return df
    scored = df.copy()
    ats_values: list = []
    rec_values: list = []
    for _, row in scored.iterrows():
        link = str(row.get("Application Link") or "").strip()
        entry = scores.get(_job_key(link))
        if entry is None:
            entry = scores.get(link) or {}
        ats = entry.get("ats_score")
        fit = entry.get("fit_score")
        ats_values.append(int(round(float(ats))) if ats is not None else None)
        rec_values.append(recommend_action(str(entry.get("band") or ""), fit, ats) if entry else None)
    scored["ATS Score"] = ats_values
    scored["Recommended Fit"] = rec_values
    return scored


FILTER_DEFAULTS = {
    "search_text": "",
    "date_posted_range": None,
    "job_groups": [],
    "job_types": [],
    "work_setups": [],
    "remote_values": [],
    "statuses": ["Active"],
    "sources": [],
    "sort_option": "Newest posted",
}


def _reset_filters():
    for key in FILTER_DEFAULTS:
        st.session_state.pop(key, None)


def render_sidebar_filters(df: pd.DataFrame) -> dict:
    st.sidebar.title("Filters")
    st.sidebar.caption("Default view shows active roles only.")

    with st.sidebar.form("filters_form"):
        search_text = st.text_input("Search job title", key="search_text")

        posted_dates = (
            df["Date Posted"].dropna()
            if "Date Posted" in df.columns
            else pd.Series(dtype="datetime64[ns]")
        )

        selected_range = None
        if not posted_dates.empty:
            min_posted = posted_dates.min().date()
            max_posted = posted_dates.max().date()
            selected_range = st.date_input(
                "Date posted range",
                value=(min_posted, max_posted),
                min_value=min_posted,
                max_value=max_posted,
                format="YYYY-MM-DD",
                key="date_posted_range",
            )

        job_groups = st.multiselect(
            "Job Group",
            sorted([x for x in df["Job Group"].unique() if x]) if "Job Group" in df.columns else [],
            key="job_groups",
        )
        if "Source" in df.columns:
            sources = st.multiselect(
                "Job board",
                sorted([x for x in df["Source"].unique() if x]),
                format_func=lambda value: SOURCE_LABELS.get(value, value),
                key="sources",
            )
        else:
            sources = []
        job_types = st.multiselect(
            "Job Type",
            sorted([x for x in df["Job Type"].unique() if x]) if "Job Type" in df.columns else [],
            key="job_types",
        )
        work_setups = st.multiselect(
            "Work Setup",
            sorted([x for x in df["Work Setup"].unique() if x]) if "Work Setup" in df.columns else [],
            key="work_setups",
        )
        remote_values = st.multiselect(
            "Remote",
            sorted([x for x in df["Remote"].unique() if x]) if "Remote" in df.columns else [],
            key="remote_values",
        )

        statuses_available = (
            sorted([x for x in df["Job Status"].unique() if x]) if "Job Status" in df.columns else []
        )
        statuses = st.multiselect(
            "Job Status",
            statuses_available,
            default=["Active"] if "Active" in statuses_available else [],
            key="statuses",
        )

        sort_option = st.selectbox(
            "Sort by",
            ["Newest posted", "Oldest posted", "Recently closed", "Job title A-Z"],
            key="sort_option",
        )

        submitted = st.form_submit_button("Apply filters", width="stretch")

    st.sidebar.markdown("---")
    st.sidebar.subheader("Source")
    st.sidebar.markdown(f"[OpenJobData]({DATASET_URL})")
    st.sidebar.markdown(f"[Documentation]({DOCS_URL})")
    st.sidebar.markdown("**Live boards:** SEEK NZ, Trade Me Jobs, LinkedIn NZ and NZ Government jobs are synced daily. Indeed (Cloudflare) and ZEIL (unreachable) are not yet automated, but any role you find there works through the apply-link workflow.")
    st.sidebar.button("Reset filters", on_click=_reset_filters, width="stretch")

    return {
        "search_text": search_text,
        "selected_range": selected_range,
        "job_groups": job_groups,
        "job_types": job_types,
        "work_setups": work_setups,
        "remote_values": remote_values,
        "statuses": statuses,
        "sources": sources,
        "sort_option": sort_option,
        "submitted": submitted,
    }


def apply_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    filtered = df.copy()

    selected_range = filters.get("selected_range")
    if isinstance(selected_range, tuple) and len(selected_range) == 2 and "Date Posted" in filtered.columns:
        start_date, end_date = selected_range
        filtered = filtered[
            filtered["Date Posted"].dt.date.between(start_date, end_date)
        ]

    search_text = filters.get("search_text")
    if search_text and "Job Title" in filtered.columns:
        filtered = filtered[
            filtered["Job Title"].str.contains(search_text, case=False, na=False)
        ]

    for col_name, selected_values in [
        ("Job Group", filters.get("job_groups")),
        ("Job Type", filters.get("job_types")),
        ("Work Setup", filters.get("work_setups")),
        ("Remote", filters.get("remote_values")),
        ("Job Status", filters.get("statuses")),
        ("Source", filters.get("sources")),
    ]:
        if selected_values and col_name in filtered.columns:
            filtered = filtered[filtered[col_name].isin(selected_values)]

    sort_option = filters.get("sort_option", "Newest posted")
    if sort_option == "Newest posted" and "Date Posted" in filtered.columns:
        filtered = filtered.sort_values("Date Posted", ascending=False, na_position="last")
    elif sort_option == "Oldest posted" and "Date Posted" in filtered.columns:
        filtered = filtered.sort_values("Date Posted", ascending=True, na_position="last")
    elif sort_option == "Recently closed" and "Date Closed" in filtered.columns:
        filtered = filtered.sort_values("Date Closed", ascending=False, na_position="last")
    elif sort_option == "Job title A-Z" and "Job Title" in filtered.columns:
        filtered = filtered.sort_values("Job Title", ascending=True, na_position="last")

    return filtered.reset_index(drop=True)


def render_header():
    st.markdown(
        """
        <div class="hero">
            <div class="hero-pill"><span class="dot"></span>Live data · NZ job boards</div>
            <h1>Find your next analyst role</h1>
            <p>
                Jobs for data, analytics, BI and reporting roles across New
                Zealand — synced daily from SEEK NZ, Trade Me Jobs, LinkedIn NZ
                and NZ Government jobs, with Indeed and ZEIL roles added through
                apply links. Filter by board, group, type, work setup and status,
                then open any listing to decide if it is worth tailoring your CV
                for.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_cards(df: pd.DataFrame) -> None:
    total_jobs = len(df)
    active_jobs = int((df["Job Status"] == "Active").sum()) if "Job Status" in df.columns else 0
    closed_jobs = int((df["Job Status"] == "Closed").sum()) if "Job Status" in df.columns else 0
    latest_posted = df["Date Posted"].max() if "Date Posted" in df.columns and not df.empty else pd.NaT

    cards = [
        ("Filtered jobs", f"{total_jobs:,}", "shown through current filters"),
        ("Active jobs", f"{active_jobs:,}", "actively hiring now"),
        ("Closed jobs", f"{closed_jobs:,}", "recently closed listings"),
        ("Latest job posted", format_date(latest_posted), "newest job posting in view"),
    ]

    cols = st.columns(4)
    for col, (label, value, sub) in zip(cols, cards):
        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{label}</div>
                    <div class="kpi-value">{value}</div>
                    <div class="kpi-sub">{sub}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def freshness_strip(df: pd.DataFrame, file_updated_text: str):
    latest_posted = df["Date Posted"].max() if "Date Posted" in df.columns and not df.empty else pd.NaT
    tone = "ok"
    days_old = 99
    if pd.notna(latest_posted):
        days_old = int((pd.Timestamp.now(tz="UTC").date() - pd.Timestamp(latest_posted).date()).days)
        tone = "ok" if days_old <= 3 else "warn"
    dot_color = "#2dd4bf" if tone == "ok" else "#fbbf24"
    st.markdown(
        f"""
        <div class="meta-strip">
            <span class="dot" style="background: {dot_color}; box-shadow: 0 0 10px {dot_color};"></span>
            <strong>Data file updated:</strong> {file_updated_text}
            <span class="meta-sep">|</span>
            <strong>Workflow sync marker:</strong> {LAST_SYNC}
            <span class="meta-sep">|</span>
            <strong>Latest job posted:</strong> {format_date(latest_posted)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def top_n_with_other(df: pd.DataFrame, column: str, top_n: int = 10) -> pd.DataFrame:
    if column not in df.columns or df.empty:
        return pd.DataFrame(columns=[column, "Jobs"])

    chart_df = (
        df[df[column].astype(str).str.strip() != ""]
        .groupby(column, dropna=False)
        .size()
        .reset_index(name="Jobs")
        .sort_values("Jobs", ascending=False)
    )

    if len(chart_df) <= top_n:
        return chart_df

    top = chart_df.head(top_n).copy()
    other_sum = chart_df.iloc[top_n:]["Jobs"].sum()
    other_row = pd.DataFrame({column: ["Other"], "Jobs": [other_sum]})
    return pd.concat([top, other_row], ignore_index=True)


def jobs_by_group_chart(df: pd.DataFrame):
    chart_df = top_n_with_other(df, "Job Group", top_n=12)
    if chart_df.empty:
        st.markdown('<div class="chart-empty">No Job Group values available.</div>')
        return
    st.bar_chart(chart_df, x="Job Group", y="Jobs", color="#2dd4bf", horizontal=True, width="stretch")


def work_setup_chart(df: pd.DataFrame):
    chart_df = top_n_with_other(df, "Work Setup", top_n=10)
    if chart_df.empty:
        st.markdown('<div class="chart-empty">No Work Setup values available.</div>')
        return
    st.bar_chart(chart_df, x="Work Setup", y="Jobs", color="#60a5fa", horizontal=True, width="stretch")


def jobs_by_source_chart(df: pd.DataFrame):
    if "Source" not in df.columns:
        st.markdown('<div class="chart-empty">No source data available.</div>')
        return
    chart_df = top_n_with_other(df, "Source", top_n=8)
    if chart_df.empty:
        st.markdown('<div class="chart-empty">No source data available.</div>')
        return
    chart_df["Board"] = chart_df["Source"].map(lambda value: SOURCE_LABELS.get(value, value))
    st.bar_chart(chart_df, x="Board", y="Jobs", color="#2dd4bf", horizontal=True, width="stretch")


def status_chart(df: pd.DataFrame):
    chart_df = top_n_with_other(df, "Job Status", top_n=10)
    if chart_df.empty:
        st.markdown('<div class="chart-empty">No Job Status values available.</div>')
        return
    st.bar_chart(chart_df, x="Job Status", y="Jobs", color="#94a3b8", horizontal=True, width="stretch")


def postings_over_time_chart(df: pd.DataFrame):
    if df.empty or "Date Posted" not in df.columns:
        st.markdown('<div class="chart-empty">No posting date data available.</div>')
        return

    temp = df.dropna(subset=["Date Posted"]).copy()
    if temp.empty:
        st.markdown('<div class="chart-empty">No posting date data available.</div>')
        return

    temp["Posted Day"] = temp["Date Posted"].dt.date
    chart_df = (
        temp.groupby("Posted Day")
        .size()
        .reset_index(name="Jobs")
        .sort_values("Posted Day")
    )

    st.line_chart(chart_df, x="Posted Day", y="Jobs", width="stretch")


def render_overview(df: pd.DataFrame, file_updated_text: str):
    render_kpi_cards(df)
    freshness_strip(df, file_updated_text)

    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.markdown('<div class="card-title">Jobs by group</div>', unsafe_allow_html=True)
            jobs_by_group_chart(df)

    with right:
        with st.container(border=True):
            st.markdown('<div class="card-title">Work setup</div>', unsafe_allow_html=True)
            work_setup_chart(df)

    left2, right2 = st.columns(2)
    with left2:
        with st.container(border=True):
            st.markdown('<div class="card-title">Status mix</div>', unsafe_allow_html=True)
            status_chart(df)

    with right2:
        with st.container(border=True):
            st.markdown('<div class="card-title">Postings over time</div>', unsafe_allow_html=True)
            postings_over_time_chart(df)

    with st.container(border=True):
        st.markdown('<div class="card-title">Jobs by board</div>', unsafe_allow_html=True)
        jobs_by_source_chart(df)

    with st.expander("About this dataset"):
        st.markdown(
            """
            - This app focuses on analyst, analytics, BI, reporting, and related data roles in New Zealand.
            - Covered boards include SEEK NZ, Trade Me Jobs, LinkedIn NZ, and NZ Government jobs, which are synced daily by the GitHub Action. Indeed (Cloudflare-protected) and ZEIL (domain unreachable) are not automated; roles found there work through the apply-link workflow.
            - Job Group is inferred from role titles and should be treated as a browsing aid rather than a perfect classification.
            - The app includes both a file update time and a workflow sync marker to make freshness easier to verify.
            """
        )


def render_explorer(df: pd.DataFrame):
    st.markdown(
        '<div class="section-note">Use the sidebar filters to refine roles, then browse the full job table below.</div>',
        unsafe_allow_html=True,
    )

    if df.empty:
        st.markdown('<div class="chart-empty">No jobs match the selected filters.</div>')
        return

    display_cols = [
        "Company",
        "Job Title",
        "Work Setup",
        "Remote",
        "Date Posted",
        "Job Status",
        "ATS Score",
        "Recommended Fit",
        "Application Link",
    ]
    available_cols = [c for c in display_cols if c in df.columns]

    st.dataframe(
        df[available_cols],
        width="stretch",
        hide_index=True,
        height=620,
        column_config={
            "Application Link": st.column_config.LinkColumn(
                "Open role",
                display_text="Apply",
            ),
            "Date Posted": st.column_config.DatetimeColumn(
                "Date Posted",
                format="YYYY-MM-DD",
            ),
            "Date Closed": st.column_config.DatetimeColumn(
                "Date Closed",
                format="YYYY-MM-DD",
            ),
        },
    )

    csv_data = df[available_cols].to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download filtered data as CSV",
        data=csv_data,
        file_name="nz_analyst_jobs_filtered.csv",
        mime="text/csv",
    )


def render_tracker():
    st.markdown(
        '<div class="section-note">Your application tracker, read from the master <strong>Applications</strong> sheet. '
        'Use Match Score (fit) and ATS Score to decide whether a role is worth applying for.</div>',
        unsafe_allow_html=True,
    )

    tracker = None
    if JOB_HUNT_TRACKER_PATH.exists():
        tracker = load_tracker_file(str(JOB_HUNT_TRACKER_PATH), JOB_HUNT_TRACKER_PATH.stat().st_mtime)

    if tracker is None or tracker.empty:
        st.info(
            "No tracker file found at "
            f"`{JOB_HUNT_TRACKER_PATH}`. The tracker is personal data and is never committed, "
            "so upload `applications.xlsx` below to view it here."
        )
        st.caption("Tracker file not available locally. Your tracker data is stored in nz-job-hunt/applications.xlsx and is used by the daily sync workflow.")

    if tracker is None or tracker.empty:
        return

    tracker = tracker.copy()
    tracker["Recommended Fit"] = [
        tracker_recommendation(fit, ats)
        for fit, ats in zip(
            tracker.get("Match Score", pd.Series(dtype="float64")),
            tracker.get("ATS Score", pd.Series(dtype="float64")),
        )
    ]

    total = len(tracker)
    if "Status" in tracker.columns:
        status = tracker["Status"].fillna("").astype(str).str.strip()
        applied = int(status.isin(["Submitted", "Applied"]).sum())
        interviewing = int(status.isin(["Interview", "Offer"]).sum())
        skipped = int((status == "Skipped").sum())
    else:
        applied = interviewing = skipped = 0

    cards = [
        ("Tracked roles", f"{total:,}", "in the master Applications sheet"),
        ("Applied", f"{applied:,}", "submitted applications"),
        ("Interviews & offers", f"{interviewing:,}", "in progress"),
        ("Skipped", f"{skipped:,}", "not pursued"),
    ]
    cols = st.columns(4)
    for col, (label, value, sub) in zip(cols, cards):
        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{label}</div>
                    <div class="kpi-value">{value}</div>
                    <div class="kpi-sub">{sub}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    display_cols = [
        "Company",
        "Job Title",
        "Status",
        "Match Score",
        "ATS Score",
        "Recommended Fit",
        "Date",
        "Job URL",
    ]
    available = [c for c in display_cols if c in tracker.columns]
    if not available:
        st.warning("The workbook has no recognised columns on the Applications sheet.")
        return

    st.dataframe(
        tracker[available],
        hide_index=True,
        height=560,
        column_config={
            "Job URL": st.column_config.LinkColumn("Open role", display_text="Apply"),
            "Match Score": st.column_config.NumberColumn("Match Score", format="%.0f"),
            "ATS Score": st.column_config.NumberColumn("ATS Score", format="%.0f"),
        },
    )
    st.caption("Tracker data is personal and stays local (git-ignored). Uploads are used for this session only.")


def render_footer():
    st.markdown("---")
    st.markdown(
        f'<div class="footer-note">Source: OpenJobData · <a href="{DATASET_URL}" target="_blank">openjobdata.com</a> · <a href="{DOCS_URL}" target="_blank">documentation</a></div>',
        unsafe_allow_html=True,
    )


def main():
    inject_custom_css()

    if not DATA_PATH.exists():
        st.error(f"Data file not found: {DATA_PATH}")
        st.stop()

    data_mtime = DATA_PATH.stat().st_mtime
    file_updated_text = format_file_timestamp(data_mtime)

    df = load_data(str(DATA_PATH), data_mtime)
    if df.empty:
        st.warning("No data available.")
        st.stop()

    filters = render_sidebar_filters(df)
    filtered_df = apply_filters(df, filters)
    filtered_df = apply_scores(filtered_df, load_job_hunt_scores())

    render_header()


    st.header("Job Market + Applications")
    st.markdown("""
    *Combined view of your tracked roles and the full job market.*
    *Filters above apply to both sections.*
    """)
    
    ## Your Tracked Roles
    st.markdown(f"*{len(df_tracker)} tracked roles*")
    if not df_tracker.empty:
        for _, row in df_tracker.iterrows():
            job_url = row["Job URL"]
            score_entry = None
            for k, v in scores.items():
                if v.get("jd", "").endswith(job_url.split("/")[-1]) or v.get("jd") == job_url:
                    score_entry = v
                    break
            if score_entry:
                fit = score_entry.get("fit_score", row["Match Score"])
                ats = score_entry.get("ats_score", row["ATS Score"])
                band = score_entry.get("band", "possible")
            else:
                fit = row["Match Score"]
                ats = row["ATS Score"]
                band = "possible" if fit >= 60 else "skip"
            st.markdown(f"**{row["Company"]}** — {row["Job Title"]}")
            st.caption(f"Match: {row["Match Score"]} | ATS: {row["ATS Score"]} | **{("Apply" if fit >= 75 else ("Consider" if fit >= 60 else "Skip"))}**")
            st.markdown(f"[Open role]({job_url})")
    
    st.divider()
    
    ## Available Jobs from All Boards
    st.markdown(f"*{len(df_gold)} jobs from all boards*")
    display_rows = []
    for _, row in df_gold.iterrows():
        job_key = row["Application Link"].split("/")[-1]
        score_entry = scores.get(job_key)
        r = row.copy()
        if score_entry:
            r["Match Score"] = score_entry.get("fit_score", row.get("Match Score", 0))
            r["ATS Score"] = score_entry.get("ats_score", row.get("ATS Score", 0))
            fit = score_entry.get("fit_score", row.get("Match Score", 0))
            if fit >= 75: r["Recommended Fit"] = "Apply"
            elif fit >= 60: r["Recommended Fit"] = "Consider"
            else: r["Recommended Fit"] = "Skip"
        else:
            r["Match Score"] = 0
            r["ATS Score"] = 0
            r["Recommended Fit"] = "Skip"
        display_rows.append(r)
    df_market = pd.DataFrame(display_rows)
    st.dataframe(
        df_market[["Company", "Job Title", "Match Score", "ATS Score", "Recommended Fit", "Application Link"]],
        hide_index=True,
        height=400,
        column_config={
            "Application Link": st.column_config.LinkColumn("Open role", display_text="Apply"),
            "Match Score": st.column_config.NumberColumn("Match Score", format="%.0f"),
            "ATS Score": st.column_config.NumberColumn("ATS Score", format="%.0f"),
        }
    )
    st.caption("Filter above to refine the market view. Tracked roles appear with personal scores.")
    st.divider()




if __name__ == "__main__":
    main()
