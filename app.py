import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from pricing_engine import calculate_quote, PERSONAS, DEFAULT_CONFIG
from agent import explain_quote_with_gemini

st.set_page_config(
    page_title="MediSure AI | Health Pricing Engine",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- HELPERS FOR READABLE INDIAN FORMATTING ---
def format_inr(val: float, signed: bool = False) -> str:
    """Format INR with proper minus sign (−₹720, not ₹-720)."""
    abs_val = abs(val)
    if signed:
        if val < 0:
            return f"−₹{abs_val:,.0f}"
        elif val > 0:
            return f"+₹{abs_val:,.0f}"
        return "₹0"
    if val < 0:
        return f"−₹{abs_val:,.0f}"
    return f"₹{abs_val:,.0f}"

def format_si_label(val: int) -> str:
    lakhs = val / 100000
    if lakhs == int(lakhs):
        return f"₹{int(lakhs)} lakh"
    return f"₹{lakhs:.1f} lakh"

def format_indian_rupee_plain(val: int) -> str:
    s = str(int(val))
    if len(s) <= 3:
        return f"₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    parts = []
    while len(rest) > 2:
        parts.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.insert(0, rest)
    return f"₹{','.join(parts)},{last3}"

def clean_wording(text: str) -> str:
    """Apply requested display wording updates without touching pricing logic."""
    return (
        text
        .replace("filed product", "illustrative discount")
        .replace(
            "Excluded prohibited attributes (IRDAI/Fairness): gender",
            "Not used in pricing (fairness choice): gender",
        )
    )

# --- BLACK & GOLD THEME CSS + SUBTLE ANIMATIONS ---
st.markdown("""
<style>
    /* Global Page & Top Bar Clearance */
    .stApp, [data-testid="stAppViewContainer"] {
        background-color: #0B0B0D !important;
        color: #F5F1E6 !important;
    }
    [data-testid="stHeader"] {
        background-color: #0B0B0D !important;
        border-bottom: 1px solid #262219 !important;
    }
    .block-container {
        padding-top: 4rem !important;
        padding-bottom: 1.5rem !important;
        padding-left: 1.5rem !important;
        padding-right: 1.5rem !important;
        max-width: 100% !important;
    }

    /* Compact Section Gaps */
    [data-testid="stVerticalBlock"] {
        gap: 0.75rem !important;
    }

    /* Sidebar (#111114) */
    [data-testid="stSidebar"] {
        background-color: #111114 !important;
        border-right: 1px solid #3A3222 !important;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] {
        background-color: #17171B !important;
        border: 1px solid #3A3222 !important;
        border-radius: 10px !important;
        margin-bottom: 0.5rem !important;
    }
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] span {
        color: #F5F1E6 !important;
        font-size: 0.85rem !important;
    }
    [data-testid="stSidebar"] .stCaption,
    [data-testid="stSidebar"] small {
        color: #B8B2A3 !important;
    }

    /* Inputs, Dropdowns, Menus & +/- Buttons (No White Anywhere) */
    .stSelectbox div[data-baseweb="select"] > div,
    .stNumberInput input,
    .stTextInput input,
    [data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div,
    [data-testid="stSidebar"] .stNumberInput input,
    [data-testid="stSidebar"] .stTextInput input {
        background-color: #1D1D22 !important;
        color: #F5F1E6 !important;
        border: 1px solid #3A3222 !important;
        border-radius: 8px !important;
    }
    .stNumberInput button,
    [data-testid="stSidebar"] .stNumberInput button {
        background-color: #24211A !important;
        color: #D4AF37 !important;
        border: 1px solid #3A3222 !important;
        border-radius: 6px !important;
    }
    div[data-baseweb="popover"] > div,
    ul[role="listbox"] {
        background-color: #17171B !important;
        border: 1px solid #3A3222 !important;
    }
    li[role="option"] {
        background-color: #17171B !important;
        color: #F5F1E6 !important;
    }
    li[role="option"]:hover,
    li[role="option"][aria-selected="true"] {
        background-color: #2A2417 !important;
        color: #D4AF37 !important;
    }

    /* Expanders */
    [data-testid="stExpander"] summary {
        color: #D4AF37 !important;
        font-weight: 600 !important;
    }

    /* Gold Buttons with Black Text */
    button[kind="primary"],
    .stDownloadButton > button {
        background: linear-gradient(135deg, #D4AF37 0%, #B89026 100%) !important;
        color: #0B0B0D !important;
        border: none !important;
        border-radius: 8px !important;
        font-weight: 700 !important;
        letter-spacing: 0.02em !important;
        transition: transform 0.2s ease, box-shadow 0.2s ease !important;
    }
    button[kind="primary"]:hover,
    .stDownloadButton > button:hover {
        transform: translateY(-1px) !important;
        box-shadow: 0 4px 16px rgba(212, 175, 55, 0.35) !important;
        color: #0B0B0D !important;
    }

    /* Header Banner & Shimmering Gold Brand Name */
    .slim-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.5rem;
        background-color: #17171B;
        border: 1px solid #3A3222;
        border-left: 4px solid #D4AF37;
        border-radius: 10px;
        padding: 0.75rem 1.2rem;
        margin-bottom: 0.15rem;
    }
    .slim-header-title {
        font-size: 1.35rem;
        font-weight: 800;
        margin: 0;
        background: linear-gradient(90deg, #D4AF37 0%, #FFF2B2 45%, #D4AF37 80%, #AA8422 100%);
        background-size: 220% auto;
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        animation: goldShimmer 5s linear infinite;
    }
    .slim-header-meta {
        font-size: 0.82rem;
        color: #B8B2A3;
        font-weight: 500;
    }

    /* Equal-Height KPI Cards */
    .kpi-row {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 0.75rem;
    }
    .kpi-card {
        background: #17171B;
        border: 1px solid #3A3222;
        border-radius: 10px;
        padding: 0.8rem 1rem;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 78px;
        transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
        animation: fadeSlideUp 0.45s ease both;
    }
    .kpi-card:nth-child(1) { animation-delay: 0.04s; }
    .kpi-card:nth-child(2) { animation-delay: 0.10s; }
    .kpi-card:nth-child(3) { animation-delay: 0.16s; }
    .kpi-card:nth-child(4) { animation-delay: 0.22s; }
    .kpi-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 20px rgba(212, 175, 55, 0.14);
        border-color: #D4AF37;
    }
    .kpi-label {
        font-size: 0.7rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #B8B2A3;
        font-weight: 700;
        margin-bottom: 0.25rem;
    }
    .kpi-value {
        font-size: 1.32rem;
        font-weight: 700;
        color: #F5F1E6;
        line-height: 1.2;
    }
    .kpi-approve {
        border-left: 4px solid #4ADE80;
        animation: fadeSlideUp 0.45s ease 0.10s both, gentlePulseGreen 3.2s ease-in-out infinite;
    }
    .kpi-approve .kpi-value { color: #4ADE80; }
    .kpi-referral {
        border-left: 4px solid #FB923C;
        animation: fadeSlideUp 0.45s ease 0.10s both, gentlePulseAmber 3.2s ease-in-out infinite;
    }
    .kpi-referral .kpi-value { color: #FB923C; }
    .kpi-error {
        border-left: 4px solid #F87171;
    }
    .kpi-error .kpi-value { color: #F87171; }
    .kpi-gold {
        border-left: 4px solid #D4AF37;
    }
    .kpi-gold .kpi-value { color: #D4AF37; }

    /* Native st.container(border=True) Cards */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #17171B !important;
        border: 1px solid #3A3222 !important;
        border-radius: 10px !important;
        padding: 0.85rem 1rem !important;
        transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
        animation: fadeSlideUp 0.5s ease both;
    }
    [data-testid="stVerticalBlockBorderWrapper"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 20px rgba(212, 175, 55, 0.12);
        border-color: #6B5A32 !important;
    }

    .card-heading {
        font-size: 0.88rem;
        font-weight: 700;
        color: #D4AF37;
        letter-spacing: 0.03em;
        margin: 0 0 0.45rem 0;
        padding-bottom: 0.35rem;
        border-bottom: 1px solid #2C261B;
    }

    /* Tabs */
    [data-testid="stTabs"] button[role="tab"] {
        color: #B8B2A3 !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        padding: 0.45rem 0.9rem !important;
        background: transparent !important;
        border-bottom: 2px solid transparent !important;
    }
    [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
        color: #D4AF37 !important;
        border-bottom: 2px solid #D4AF37 !important;
    }

    /* AI Explanation Box */
    .ai-box {
        background: #111114;
        border: 1px solid #3A3222;
        border-left: 3px solid #D4AF37;
        border-radius: 8px;
        padding: 0.85rem 1rem;
        font-size: 0.86rem;
        color: #F5F1E6;
        line-height: 1.55;
        margin-top: 0.35rem;
    }

    /* Status Badges */
    .pill {
        display: inline-block;
        padding: 0.22rem 0.6rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        margin-right: 0.35rem;
        margin-bottom: 0.25rem;
    }
    .pill-green { background: rgba(74, 222, 128, 0.14); color: #4ADE80; border: 1px solid rgba(74, 222, 128, 0.35); }
    .pill-amber { background: rgba(251, 146, 60, 0.14); color: #FB923C; border: 1px solid rgba(251, 146, 60, 0.35); }
    .pill-red   { background: rgba(248, 113, 113, 0.14); color: #F87171; border: 1px solid rgba(248, 113, 113, 0.35); }

    /* Tables */
    [data-testid="stTable"] table {
        width: 100% !important;
        font-size: 0.85rem !important;
        border-collapse: collapse !important;
        background-color: #17171B !important;
    }
    [data-testid="stTable"] th {
        background-color: #111114 !important;
        color: #D4AF37 !important;
        font-weight: 700 !important;
        border-bottom: 1px solid #3A3222 !important;
    }
    [data-testid="stTable"] td {
        color: #F5F1E6 !important;
        background-color: #17171B !important;
        border-bottom: 1px solid #262219 !important;
    }

    /* Code Block in Export Tab */
    pre, code {
        background-color: #111114 !important;
        color: #F5F1E6 !important;
        border: 1px solid #3A3222 !important;
    }

    /* Keyframes */
    @keyframes fadeSlideUp {
        from { opacity: 0; transform: translateY(10px); }
        to   { opacity: 1; transform: translateY(0); }
    }
    @keyframes goldShimmer {
        0%   { background-position: 0% center; }
        100% { background-position: 220% center; }
    }
    @keyframes gentlePulseGreen {
        0%, 100% { box-shadow: 0 0 0 0 rgba(74, 222, 128, 0.0); }
        50%      { box-shadow: 0 0 14px 0 rgba(74, 222, 128, 0.22); }
    }
    @keyframes gentlePulseAmber {
        0%, 100% { box-shadow: 0 0 0 0 rgba(251, 146, 60, 0.0); }
        50%      { box-shadow: 0 0 14px 0 rgba(251, 146, 60, 0.25); }
    }

    /* Accessibility: Disable Animations */
    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            animation: none !important;
            transition: none !important;
        }
    }
</style>
""", unsafe_allow_html=True)

# --- SLIM SINGLE-ROW HEADER ---
st.markdown("""
<div class="slim-header">
    <div class="slim-header-title">🛡️ MediSure AI</div>
    <div class="slim-header-meta">Standalone Health Insurer (India) &nbsp;•&nbsp; IRDAI 2024–26 Guardrails &nbsp;•&nbsp; 0% GST (Individual)</div>
</div>
""", unsafe_allow_html=True)

# --- SIDEBAR (Grouped Expanders + Paired Inputs + Readable Labels) ---
selected_persona = st.sidebar.selectbox("Preset Persona", ["Custom"] + list(PERSONAS.keys()))
preset = PERSONAS.get(selected_persona, {})

TIER_LABELS = {"metro": "Metro", "tier_2": "Tier 2", "tier_3": "Tier 3"}
TIER_KEYS = ["metro", "tier_2", "tier_3"]
SI_OPTIONS = [300000, 500000, 1000000, 1500000, 2000000, 5000000]
EXISTING_SI_OPTIONS = [300000, 500000, 1000000]
TX_OPTIONS = ["New Application", "Renewal (Same SI)", "Sum Insured Increase", "Port"]

with st.sidebar.expander("Applicant", expanded=True):
    default_tx = preset.get("transaction_type", "New Application")
    tx_type = st.selectbox("Transaction Type", TX_OPTIONS, index=TX_OPTIONS.index(default_tx))

    c_a1, c_a2 = st.columns(2)
    with c_a1:
        age = st.number_input("Age", min_value=18, max_value=75, value=int(preset.get("age", 30)), step=1)
    with c_a2:
        bmi = st.number_input("BMI", min_value=12.0, max_value=50.0, value=float(preset.get("bmi", 23.0)), step=0.5)

    region_tier = st.selectbox(
        "City Tier",
        TIER_KEYS,
        index=TIER_KEYS.index(preset.get("region_tier", "tier_2")),
        format_func=lambda k: TIER_LABELS[k],
    )
    annual_income = st.number_input(
        "Annual Income",
        min_value=100000,
        max_value=50000000,
        value=int(preset.get("annual_income", 1200000)),
        step=100000,
    )
    st.caption(f"Formatted: {format_indian_rupee_plain(annual_income)}")

with st.sidebar.expander("Coverage", expanded=True):
    sum_insured = st.selectbox(
        "Requested Sum Insured",
        SI_OPTIONS,
        index=SI_OPTIONS.index(int(preset.get("sum_insured", 500000))),
        format_func=format_si_label,
    )
    existing_si = int(preset.get("existing_si", 500000))
    prior_premium = int(preset.get("prior_premium", 11500))
    if tx_type in ("Renewal (Same SI)", "Sum Insured Increase"):
        prior_premium = st.number_input("Prior Year Premium", value=prior_premium, step=500)
        st.caption(f"Formatted: {format_indian_rupee_plain(prior_premium)}")
    if tx_type == "Sum Insured Increase":
        existing_si = st.selectbox(
            "Existing Sum Insured",
            EXISTING_SI_OPTIONS,
            index=1,
            format_func=format_si_label,
        )

with st.sidebar.expander("Health & lifestyle", expanded=False):
    tob_opts = ["None", "Cigarette", "Chewing Tobacco / Gutkha"]
    alc_opts = ["None", "Occasional", "Regular"]
    c_h1, c_h2 = st.columns(2)
    with c_h1:
        tobacco_type = st.selectbox(
            "Tobacco",
            tob_opts,
            index=tob_opts.index(preset.get("tobacco_type", "None")),
        )
    with c_h2:
        alcohol_freq = st.selectbox(
            "Alcohol",
            alc_opts,
            index=alc_opts.index(preset.get("alcohol_freq", "None")),
        )

    pack_years = st.slider("Pack-Years / Duration", 0, 30, int(preset.get("tobacco_pack_years", 0))) if tobacco_type != "None" else 0

    sev_opts = ["None", "Mild / Controlled", "Moderate", "Severe"]
    condition_severity = st.selectbox(
        "Condition Severity",
        sev_opts,
        index=sev_opts.index(preset.get("condition_severity", "None")),
    )
    condition_label = st.text_input("Condition Name", value=preset.get("condition_label", "None")) if condition_severity != "None" else "None"
    family_history_major = st.checkbox("Major Family History", value=bool(preset.get("family_history_major", False)))
    prior_claims_2yr = st.number_input("Claims (Past 2 Yrs)", 0, 10, int(preset.get("prior_claims_2yr", 0)))
    wearable_opt_in = st.checkbox("Wearable Wellness (8k+ steps)", value=bool(preset.get("wearable_opt_in", False)))

    st.divider()
    has_contradictory = st.checkbox("Contradictory / Missing Disclosure", value=False)
    fraud_flag = st.checkbox("Fraud / Non-Disclosure Flag", value=False)

# --- BUILD APPLICANT & RUN DETERMINISTIC ENGINE ---
applicant = {
    "transaction_type": tx_type,
    "age": age,
    "region_tier": region_tier,
    "sum_insured": sum_insured,
    "existing_si": existing_si,
    "prior_premium": prior_premium,
    "annual_income": annual_income,
    "bmi": bmi,
    "tobacco_type": tobacco_type,
    "tobacco_pack_years": pack_years,
    "alcohol_freq": alcohol_freq,
    "condition_severity": condition_severity,
    "condition_label": condition_label,
    "family_history_major": family_history_major,
    "prior_claims_2yr": prior_claims_2yr,
    "wearable_opt_in": wearable_opt_in,
    "wearable_steps": 9500 if wearable_opt_in else 4000,
    "has_contradictory_disclosure": has_contradictory,
    "fraud_flag": fraud_flag,
    "gender": "excluded_by_guardrail",
}

quote = calculate_quote(applicant, DEFAULT_CONFIG)

def build_offline_explanation(q):
    decision_clean = q["decision"].replace("_", " ").title()
    drivers_html = "".join([f"<li>{clean_wording(d)}</li>" for d in q["risk_drivers"]])
    consent_note = (
        "Written disclosure and specific policyholder consent are <b>mandatory</b> before issuance."
        if q["consent_required"]
        else "No additional written consent beyond standard proposal declaration is required."
    )
    return (
        f"<b>Decision & Quote:</b> Under the <b>{q['transaction_type']}</b> lane, this profile receives "
        f"<b>{decision_clean}</b> at <b>{format_inr(q['final_annual_premium_inr'])} (0% GST)</b>."
        f"<br><br><b>Key Drivers & Guardrails:</b><ul>{drivers_html}</ul>"
        f"<b>Next Steps:</b> {consent_note}"
        f"<br>Lifestyle improvements may reduce future renewal loading — only if the illustrative discount provides for removal of loadings when risk improves."
        f"<br><span style='font-size:0.76rem; color:#B8B2A3;'><i>Built-in fallback active (Gemini API busy).</i></span>"
    )

# --- 4 EQUAL-HEIGHT KPI CARDS ---
decision_text = quote["decision"].replace("_", " ")
if "APPROVE" in decision_text:
    dec_class = "kpi-approve"
elif "DECLINE" in decision_text:
    dec_class = "kpi-error"
else:
    dec_class = "kpi-referral"

consent_class = "kpi-referral" if quote["consent_required"] else "kpi-gold"
consent_text = "Required" if quote["consent_required"] else "Not Required"

st.markdown(f"""
<div class="kpi-row">
    <div class="kpi-card kpi-gold">
        <div class="kpi-label">Final Annual Quote (0% GST)</div>
        <div class="kpi-value">{format_inr(quote["final_annual_premium_inr"])}</div>
    </div>
    <div class="kpi-card {dec_class}">
        <div class="kpi-label">Underwriting Decision</div>
        <div class="kpi-value">{decision_text}</div>
    </div>
    <div class="kpi-card">
        <div class="kpi-label">Transaction Lane</div>
        <div class="kpi-value" style="font-size:1.12rem;">{quote["transaction_type"]}</div>
    </div>
    <div class="kpi-card {consent_class}">
        <div class="kpi-label">Written Consent</div>
        <div class="kpi-value" style="font-size:1.12rem;">{consent_text}</div>
    </div>
</div>
""", unsafe_allow_html=True)

# --- TABLE ROWS ---
label_map = {
    "bucket_a_base": "Base / Portfolio Rate",
    "bucket_a_existing_si": "Existing SI Base (Auto-Renew)",
    "bucket_b_incremental_base": "Incremental SI Base",
    "bucket_b_loading_amount": "Incremental SI Adjustment",
    "bucket_b_total": "Incremental SI Total",
    "prior_premium": "Prior Year Premium",
    "yoy_change_pct": "YoY Renewal Change",
    "loading_multiplier": "Health Loading Multiplier",
    "loading_amount": "Health Loading / Discount",
}
rows = []
for key, val in quote["breakdown"].items():
    label = label_map.get(key, key.replace("_", " ").title())
    if "pct" in key:
        formatted = f"{val:+.1f}%"
    elif "multiplier" in key:
        formatted = f"{val:.2f}×"
    elif "amount" in key:
        formatted = format_inr(val, signed=True)
    else:
        formatted = format_inr(val)
    rows.append({"Component": label, "Value": formatted})
rows.append({"Component": "Final Annual Premium (0% GST)", "Value": format_inr(quote["final_annual_premium_inr"])})

# --- TABS ---
tab1, tab2, tab3 = st.tabs(["Underwriter Workbench", "IRDAI Rules Matrix", "Quote Brief & Export"])

with tab1:
    left, right = st.columns([3, 2], gap="small")

    with left:
        with st.container(border=True):
            st.markdown('<div class="card-heading">Price Waterfall (Base → Adjustments → Final)</div>', unsafe_allow_html=True)

            bd = quote["breakdown"]
            wf_x, wf_y, wf_measure, wf_text = [], [], [], []

            if "bucket_a_base" in bd:
                wf_x.append("Base Rate")
                wf_y.append(bd["bucket_a_base"])
                wf_measure.append("absolute")
                wf_text.append(format_inr(bd["bucket_a_base"]))
            elif "bucket_a_existing_si" in bd:
                wf_x.append("Existing SI Base")
                wf_y.append(bd["bucket_a_existing_si"])
                wf_measure.append("absolute")
                wf_text.append(format_inr(bd["bucket_a_existing_si"]))

            if "bucket_b_incremental_base" in bd and bd["bucket_b_incremental_base"] != 0:
                wf_x.append("Incremental SI")
                wf_y.append(bd["bucket_b_incremental_base"])
                wf_measure.append("relative")
                wf_text.append(format_inr(bd["bucket_b_incremental_base"], signed=True))

            if "loading_amount" in bd and bd["loading_amount"] != 0:
                wf_x.append("Risk / Wellness Adj.")
                wf_y.append(bd["loading_amount"])
                wf_measure.append("relative")
                wf_text.append(format_inr(bd["loading_amount"], signed=True))

            if "bucket_b_loading_amount" in bd and bd["bucket_b_loading_amount"] != 0:
                wf_x.append("Incr. SI Adj.")
                wf_y.append(bd["bucket_b_loading_amount"])
                wf_measure.append("relative")
                wf_text.append(format_inr(bd["bucket_b_loading_amount"], signed=True))

            wf_x.append("Final Quote")
            wf_y.append(quote["final_annual_premium_inr"])
            wf_measure.append("total")
            wf_text.append(format_inr(quote["final_annual_premium_inr"]))

            peak = max(
                [abs(v) for v in wf_y] + [quote["final_annual_premium_inr"], bd.get("bucket_a_base", 0)]
            )
            y_max = peak * 1.28 if peak > 0 else 10000

            fig = go.Figure(go.Waterfall(
                orientation="v",
                measure=wf_measure,
                x=wf_x,
                y=wf_y,
                text=wf_text,
                textposition="outside",
                textfont=dict(color="#F5F1E6", size=12),
                connector={"line": {"color": "#6B5A32", "width": 1, "dash": "dot"}},
                increasing={"marker": {"color": "#FB923C"}},
                decreasing={"marker": {"color": "#4ADE80"}},
                totals={"marker": {"color": "#D4AF37"}},
            ))
            fig.update_layout(
                margin=dict(l=8, r=8, t=20, b=8),
                height=280,
                paper_bgcolor="#17171B",
                plot_bgcolor="#17171B",
                font=dict(color="#F5F1E6", size=12),
                yaxis=dict(
                    range=[0, y_max],
                    gridcolor="#262219",
                    zerolinecolor="#3A3222",
                    tickprefix="₹",
                    tickfont=dict(color="#B8B2A3"),
                ),
                xaxis=dict(showgrid=False, tickfont=dict(color="#F5F1E6")),
                showlegend=False,
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        with st.container(border=True):
            st.markdown('<div class="card-heading">Pricing Breakdown</div>', unsafe_allow_html=True)
            st.table(pd.DataFrame(rows))

    with right:
        with st.container(border=True):
            st.markdown('<div class="card-heading">Decision, Risk Drivers & Compliance Status</div>', unsafe_allow_html=True)

            consent_pill = (
                '<span class="pill pill-amber">Consent: Required</span>'
                if quote["consent_required"]
                else '<span class="pill pill-green">Consent: Not Required</span>'
            )
            afford_pill = (
                f'<span class="pill pill-amber">{clean_wording(quote["affordability_flag"])}</span>'
                if quote["affordability_flag"]
                else '<span class="pill pill-green">Affordability: Within Guideline</span>'
            )
            st.markdown(f"{consent_pill} {afford_pill}", unsafe_allow_html=True)

            if quote["escalations"]:
                for e in quote["escalations"]:
                    st.markdown(f'<span class="pill pill-red">Escalation: {clean_wording(e)}</span>', unsafe_allow_html=True)

            st.markdown("<div style='margin-top:0.5rem; font-size:0.85rem; color:#F5F1E6;'><b>Risk Drivers</b></div>", unsafe_allow_html=True)
            for d in quote["risk_drivers"]:
                st.markdown(f"<div style='font-size:0.83rem; color:#B8B2A3;'>• {clean_wording(d)}</div>", unsafe_allow_html=True)

            if quote["compliance_notes"]:
                cleaned_notes = [clean_wording(n) for n in quote["compliance_notes"]]
                st.markdown(f"<div style='margin-top:0.55rem; font-size:0.78rem; color:#B8B2A3;'>{' | '.join(cleaned_notes)}</div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown('<div class="card-heading">AI Underwriting Explanation</div>', unsafe_allow_html=True)
            if st.button("Generate Explanation", type="primary", use_container_width=True):
                with st.spinner("Generating rationale..."):
                    result = explain_quote_with_gemini(applicant, quote)
                    if "⚠️" in result or "503" in result or "404" in result or "400" in result:
                        st.markdown(f'<div class="ai-box">{build_offline_explanation(quote)}</div>', unsafe_allow_html=True)
                    else:
                        st.markdown(f'<div class="ai-box">{clean_wording(result)}</div>', unsafe_allow_html=True)
            else:
                st.markdown(
                    '<div class="ai-box">Click <b>Generate Explanation</b> for a plain-English customer and underwriter rationale.</div>',
                    unsafe_allow_html=True,
                )

with tab2:
    with st.container(border=True):
        st.markdown('<div class="card-heading">IRDAI 2024–2026 Compliance & 4-Lane Matrix</div>', unsafe_allow_html=True)
        matrix_df = pd.DataFrame([
            {
                "Transaction Lane": "New Application",
                "Fresh Underwriting": "Allowed",
                "Claim-Based Loading": "N/A (No History)",
                "Senior Renewal Cap": "N/A",
                "Written Consent": "Required if loaded",
            },
            {
                "Transaction Lane": "Renewal (Same SI)",
                "Fresh Underwriting": "PROHIBITED",
                "Claim-Based Loading": "PROHIBITED",
                "Senior Renewal Cap": "Max 10% YoY",
                "Written Consent": "Not required (auto-renew)",
            },
            {
                "Transaction Lane": "Sum Insured Increase",
                "Fresh Underwriting": "Incremental SI Only",
                "Claim-Based Loading": "PROHIBITED on base",
                "Senior Renewal Cap": "Max 10% on base",
                "Written Consent": "Required on increment",
            },
            {
                "Transaction Lane": "Port",
                "Fresh Underwriting": "Allowed (Credits Carried)",
                "Claim-Based Loading": "Subject to underwriting",
                "Senior Renewal Cap": "Applied post-port",
                "Written Consent": "Required if loaded",
            },
        ])
        st.table(matrix_df)
        st.caption("0% GST on individual health policies • Expense of Management (EoM) <35% • Not used in pricing (fairness choice): gender • Loading capped at 2.0× (floor 0.80×).")

with tab3:
    with st.container(border=True):
        st.markdown('<div class="card-heading">Downloadable Quote Brief</div>', unsafe_allow_html=True)
        summary_lines = [
            "MEDISURE AI — HEALTH INSURANCE QUOTE BRIEF",
            "=" * 46,
            f"Transaction Type : {quote['transaction_type']}",
            f"Decision         : {decision_text}",
            f"Final Quote      : {format_inr(quote['final_annual_premium_inr'])} (0% GST)",
            f"Consent Required : {consent_text}",
            f"Profile          : Age {age} | {TIER_LABELS[region_tier]} | SI {format_si_label(sum_insured)}",
            "",
            "PRICING COMPONENTS:",
        ]
        for r in rows:
            summary_lines.append(f"  - {r['Component']}: {r['Value']}")
        summary_lines.append("")
        summary_lines.append("KEY DRIVERS:")
        for d in quote["risk_drivers"]:
            summary_lines.append(f"  * {clean_wording(d)}")
        if quote["escalations"]:
            summary_lines.append("")
            summary_lines.append("ESCALATION TRIGGERS:")
            for e in quote["escalations"]:
                summary_lines.append(f"  ! {clean_wording(e)}")
        summary_text = "\n".join(summary_lines)

        st.code(summary_text, language="text")
        st.download_button(
            label="Download Quote Brief (.txt)",
            data=summary_text,
            file_name=f"medisure_quote_{tx_type.lower().replace(' ', '_')}.txt",
            mime="text/plain",
            type="primary",
        )