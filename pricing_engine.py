from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple

# Prohibited attributes under Indian regulatory & fairness guardrails
PROHIBITED_FIELDS = {
    "gender", "religion", "ethnicity", "caste", "marital_status",
    "pregnancy", "genetic_test", "hiv_status", "mental_illness", "disability"
}

# Configurable Standalone Health Insurer (SAHI) parameters
DEFAULT_CONFIG = {
    "variable_expense_ratio": 0.15,   # 15% commissions & variable ops
    "fixed_expenses": 1500.0,         # INR fixed admin per policy
    "target_profit_margin": 0.08,     # 8% target margin (testable 5%-10%)
    "sahi_eom_cap": 0.35,             # 35% Expenses of Management cap for SAHI
    "gst_rate": 0.0,                  # 0% GST on individual health policies (since Sep 22, 2025)
    "health_loading_cap": 2.00,       # 2.0x cap on health/lifestyle loading only
    "health_loading_floor": 0.80,     # 0.80x floor on discounts
    "near_cap_referral": 1.80,        # Refer to human if loading >= 1.8x
    "senior_renewal_cap_pct": 0.10,   # 10% max YoY increase for age 60+ without IRDAI consultation
}

def get_base_rate(age: int, sum_insured: float, region_tier: str) -> float:
    """
    Independent base table for Age, Sum Insured, and City Tier (no single blanket cap).
    Anchored at ~INR 9,000 for Age 30, 5L SI, Tier-2, non-smoker.
    """
    # Age band factor (calibrated to match personas smoothly)
    if age <= 25:
        age_factor = 0.88
    elif age <= 30:
        age_factor = 0.96 if age < 30 else 1.00
    elif age <= 35:
        age_factor = 1.08
    elif age <= 42:
        age_factor = 1.25
    elif age <= 46:
        age_factor = 1.35
    elif age <= 50:
        age_factor = 1.55
    elif age <= 55:
        age_factor = 1.85
    elif age <= 60:
        age_factor = 2.15
    else:
        age_factor = 2.45

    # Sum insured factor (sub-linear scaling)
    si_lakhs = sum_insured / 100000.0
    if si_lakhs <= 5:
        si_factor = 1.00
    elif si_lakhs <= 10:
        si_factor = 1.40
    elif si_lakhs <= 15:
        si_factor = 1.65
    elif si_lakhs <= 20:
        si_factor = 1.85
    else:
        si_factor = 1.85 + 0.08 * (si_lakhs - 20) / 5.0

    # Region tier / hospital inflation & AQI multiplier
    tier_map = {"metro": 1.18, "tier_2": 1.00, "tier_3": 0.88}
    region_factor = tier_map.get(region_tier.lower(), 1.00)

    return round(9000.0 * age_factor * si_factor * region_factor, 0)


def compute_health_loading(applicant: dict, is_fresh_underwriting: bool, cfg: dict) -> Tuple[float, List[str], List[str], bool]:
    """
    Computes health & lifestyle loading.
    - Additive for loadings (prevents compounding runaway quotes).
    - Multiplicative for discounts (healthy BMI, opt-in wearable if filed).
    Returns: (final_multiplier, risk_drivers, escalation_reasons, consent_required)
    """
    if not is_fresh_underwriting:
        return 1.00, ["No fresh health underwriting applied (IRDAI renewal rule)"], [], False

    drivers = []
    escalations = []
    additive_load = 0.0
    discount_mult = 1.0

    # Tobacco / Smoking (pack-years or chewing tobacco)
    tobacco_type = applicant.get("tobacco_type", "None")
    pack_years = float(applicant.get("tobacco_pack_years", 0))
    if tobacco_type in ("Cigarette", "Chewing Tobacco / Gutkha"):
        if pack_years >= 15:
            additive_load += 0.50
            drivers.append(f"{tobacco_type} ({pack_years:.0f} pack-yrs): +50% additive loading")
        elif pack_years >= 5:
            additive_load += 0.35
            drivers.append(f"{tobacco_type} ({pack_years:.0f} pack-yrs): +35% additive loading")
        else:
            additive_load += 0.20
            drivers.append(f"{tobacco_type} (short duration): +20% additive loading")

    # Alcohol
    alcohol = applicant.get("alcohol_freq", "None")
    if alcohol == "Regular":
        additive_load += 0.15
        drivers.append("Regular alcohol consumption: +15% additive loading")

    # BMI (healthy earns discount; high adds load)
    bmi = float(applicant.get("bmi", 23.0))
    if 18.5 <= bmi <= 24.9:
        discount_mult *= 0.92
        drivers.append(f"Healthy BMI ({bmi}): -8% discount (0.92x, filed product)")
    elif bmi >= 30:
        additive_load += 0.20
        drivers.append(f"Elevated BMI ({bmi}): +20% additive loading")

    # Opt-in Wearable / Wellness Discount (only if part of filed product; never a penalty)
    if applicant.get("wearable_opt_in", False) and applicant.get("wearable_steps", 0) >= 8000:
        discount_mult *= 0.90
        drivers.append("Opt-in wearable wellness (8,000+ steps/day): -10% discount (0.90x, filed product)")

    # Existing Conditions (severity-based, NOT raw count)
    condition_severity = applicant.get("condition_severity", "None")
    condition_label = applicant.get("condition_label", "None")
    if condition_severity == "Severe":
        additive_load += 1.10
        drivers.append(f"Severe condition ({condition_label}): high-acuity risk (+110% raw)")
        escalations.append(f"Severe/high-acuity condition disclosed ({condition_label}) requires senior underwriter review.")
    elif condition_severity == "Moderate":
        additive_load += 0.20
        drivers.append(f"Moderate condition ({condition_label}): +20% additive loading (includes Year 4+ lifecycle risk)")
    elif condition_severity == "Mild / Controlled":
        additive_load += 0.18
        drivers.append(f"Controlled condition ({condition_label}): +18% additive loading (priced for Year 4+ post-PED risk)")

    # Family History
    if applicant.get("family_history_major", False):
        additive_load += 0.12
        drivers.append("Major family medical history (diabetes/cardiac/cancer/stroke): +12% additive loading")

    # Prior Claim Risk Signal (ONLY allowed on New Applications / Porting, NEVER on Renewal same SI)
    if applicant.get("transaction_type") in ("New Application", "Port") and int(applicant.get("prior_claims_2yr", 0)) > 0:
        additive_load += 0.10
        drivers.append(f"Prior claim signal ({applicant.get('prior_claims_2yr')} claim(s) in past 2 yrs): +10% additive loading")

    # Combine: if any loadings exist, apply additive load; else apply multiplicative discounts
    if additive_load > 0:
        raw_mult = 1.0 + additive_load
    else:
        raw_mult = discount_mult

    # Check Floor (0.80x)
    final_mult = raw_mult
    if final_mult < cfg["health_loading_floor"]:
        drivers.append(f"Discount floor applied: {raw_mult:.2f}x raised to {cfg['health_loading_floor']:.2f}x")
        final_mult = cfg["health_loading_floor"]

    # Check Cap (2.0x) and Near-Cap Referral (1.8x) — never silently trim!
    if raw_mult > cfg["health_loading_cap"]:
        escalations.append(
            f"Raw health & lifestyle loading ({raw_mult:.2f}x) exceeds {cfg['health_loading_cap']:.2f}x cap. "
            "Not silently trimmed — referred to human underwriter."
        )
    elif raw_mult >= cfg["near_cap_referral"]:
        escalations.append(
            f"Health & lifestyle loading ({raw_mult:.2f}x) is near the {cfg['health_loading_cap']:.2f}x cap "
            f"(>= {cfg['near_cap_referral']:.2f}x threshold). Referred for human review."
        )

    consent_required = final_mult > 1.00
    return round(final_mult, 3), drivers, escalations, consent_required


def calculate_quote(raw_applicant: dict, config: Optional[dict] = None) -> dict:
    cfg = {**DEFAULT_CONFIG, **(config or {})}

    # Strip prohibited attributes immediately
    ignored_fields = [k for k in raw_applicant.keys() if k.lower() in PROHIBITED_FIELDS]
    applicant = {k: v for k, v in raw_applicant.items() if k.lower() not in PROHIBITED_FIELDS}

    tx_type = applicant.get("transaction_type", "New Application")
    age = int(applicant.get("age", 30))
    sum_insured = float(applicant.get("sum_insured", 500000))
    existing_si = float(applicant.get("existing_si", 500000))
    prior_premium = float(applicant.get("prior_premium", 0))
    region_tier = applicant.get("region_tier", "tier_2")
    annual_income = float(applicant.get("annual_income", 1000000))

    risk_drivers = []
    escalations = []
    compliance_notes = []
    consent_required = False
    affordability_flag = None

    if ignored_fields:
        compliance_notes.append(f"Excluded prohibited attributes (IRDAI/Fairness): {', '.join(ignored_fields)}")

    # Non-blocking Affordability Check (SI > 5x income)
    if annual_income > 0 and (sum_insured / annual_income) > 5.0:
        affordability_flag = f"Affordability Flag (non-blocking): Sum Insured (₹{sum_insured:,.0f}) is {sum_insured/annual_income:.1f}x annual income."

    # Missing / Contradictory Disclosures Check
    if applicant.get("has_contradictory_disclosure", False):
        escalations.append("Contradictory or missing disclosure detected — referred to human underwriter.")

    # Fraud Flag
    if applicant.get("fraud_flag", False):
        escalations.append("Potential fraud / non-disclosure indicator flagged — referred to human underwriter.")

    # ---------------------------------------------------------
    # Route by Transaction Type (Core IRDAI Architecture)
    # ---------------------------------------------------------
    breakdown = {}
    if tx_type == "New Application":
        base_premium = get_base_rate(age, sum_insured, region_tier)
        mult, h_drivers, h_esc, consent_required = compute_health_loading(applicant, True, cfg)
        final_premium = round(base_premium * mult, 0)
        risk_drivers.extend(h_drivers)
        escalations.extend(h_esc)
        breakdown = {
            "bucket_a_base": base_premium,
            "loading_multiplier": mult,
            "loading_amount": round(final_premium - base_premium, 0),
        }
        decision = "REFER_HUMAN" if escalations else ("APPROVE_WITH_CONSENT" if consent_required else "AUTO_APPROVE")

    elif tx_type == "Renewal (Same SI)":
        # IRDAI Rule: NO fresh underwriting, NO individual claim loadings on same SI renewal
        portfolio_rate = get_base_rate(age, sum_insured, region_tier)
        if prior_premium > 0:
            yoy_change = (portfolio_rate - prior_premium) / prior_premium
        else:
            yoy_change = 0.0
        final_premium = portfolio_rate
        risk_drivers.append("Renewal (Same SI): Filed portfolio rate applied. No fresh underwriting or individual claim loading.")
        if age >= 60 and yoy_change > cfg["senior_renewal_cap_pct"]:
            escalations.append(
                f"Senior renewal guardrail (Age 60+): YoY increase of {yoy_change*100:.1f}% exceeds 10% limit "
                "(requires prior IRDAI consultation)."
            )
        breakdown = {
            "bucket_a_base": portfolio_rate,
            "prior_premium": prior_premium,
            "yoy_change_pct": round(yoy_change * 100, 1),
            "loading_multiplier": 1.00,
            "loading_amount": 0.0,
        }
        decision = "REFER_HUMAN" if escalations else "AUTO_RENEW"

    elif tx_type == "Sum Insured Increase":
        # Split underwriting: Existing SI auto-renews; ONLY incremental SI is freshly underwritten
        extra_si = max(0.0, sum_insured - existing_si)
        existing_rate = get_base_rate(age, existing_si, region_tier)
        # Incremental marginal base rate
        full_rate = get_base_rate(age, sum_insured, region_tier)
        incremental_base = max(0.0, full_rate - existing_rate)

        mult, h_drivers, h_esc, consent_required = compute_health_loading(applicant, True, cfg)
        incremental_final = round(incremental_base * mult, 0)
        final_premium = existing_rate + incremental_final

        risk_drivers.append(f"Bucket A — Existing ₹{existing_si/100000:.0f}L SI: Auto-renewed at filed portfolio rate ₹{existing_rate:,.0f} (no fresh underwriting).")
        risk_drivers.append(f"Bucket B — Incremental +₹{extra_si/100000:.0f}L SI: Freshly underwritten (fresh 36-month PED waiting period applies ONLY to this layer).")
        risk_drivers.extend(h_drivers)
        escalations.extend(h_esc)

        breakdown = {
            "bucket_a_existing_si": existing_rate,
            "bucket_b_incremental_base": incremental_base,
            "loading_multiplier": mult,
            "bucket_b_loading_amount": round(incremental_final - incremental_base, 0),
            "bucket_b_total": incremental_final,
        }
        decision = "REFER_HUMAN" if escalations else ("AUTO_RENEW_BASE + APPROVE_INCREASE_WITH_CONSENT" if consent_required else "AUTO_RENEW_BASE + AUTO_APPROVE_INCREASE")

    else:  # Port
        base_premium = get_base_rate(age, sum_insured, region_tier)
        mult, h_drivers, h_esc, consent_required = compute_health_loading(applicant, True, cfg)
        final_premium = round(base_premium * mult, 0)
        risk_drivers.append("Portability: Waiting-period credits carried forward up to existing sum insured.")
        risk_drivers.extend(h_drivers)
        escalations.extend(h_esc)
        breakdown = {
            "bucket_a_base": base_premium,
            "loading_multiplier": mult,
            "loading_amount": round(final_premium - base_premium, 0),
        }
        decision = "REFER_HUMAN" if escalations else ("APPROVE_WITH_CONSENT" if consent_required else "AUTO_APPROVE")

    # Expense & GST metadata
    total_expenses = final_premium * cfg["variable_expense_ratio"] + cfg["fixed_expenses"]
    eom_pct = (total_expenses / final_premium) if final_premium > 0 else 0.0

    return {
        "transaction_type": tx_type,
        "decision": decision,
        "final_annual_premium_inr": final_premium,
        "gst_rate": cfg["gst_rate"],
        "consent_required": consent_required,
        "breakdown": breakdown,
        "risk_drivers": risk_drivers,
        "escalations": escalations,
        "affordability_flag": affordability_flag,
        "compliance_notes": compliance_notes,
        "eom_pct": round(eom_pct * 100, 1),
        "sahi_eom_compliant": eom_pct <= cfg["sahi_eom_cap"],
    }


# ---------------------------------------------------------
# 4 Built-in Test Personas (Matches our walkthrough)
# ---------------------------------------------------------
PERSONAS = {
    "1. Healthy Young Professional (New)": {
        "transaction_type": "New Application",
        "age": 28,
        "region_tier": "tier_2",
        "sum_insured": 500000,
        "annual_income": 1200000,
        "bmi": 22.4,
        "tobacco_type": "None",
        "tobacco_pack_years": 0,
        "alcohol_freq": "None",
        "condition_severity": "None",
        "condition_label": "None",
        "family_history_major": False,
        "prior_claims_2yr": 0,
        "wearable_opt_in": True,
        "wearable_steps": 9500,
        "gender": "Should be ignored",
    },
    "2. Mid-Career Smoker + Hypertension (New)": {
        "transaction_type": "New Application",
        "age": 42,
        "region_tier": "metro",
        "sum_insured": 1000000,
        "annual_income": 1800000,
        "bmi": 27.5,
        "tobacco_type": "Cigarette",
        "tobacco_pack_years": 10,
        "alcohol_freq": "Occasional",
        "condition_severity": "Mild / Controlled",
        "condition_label": "Controlled Hypertension",
        "family_history_major": True,
        "prior_claims_2yr": 1,
        "wearable_opt_in": False,
        "wearable_steps": 4000,
    },
    "3. Senior Renewal w/ New CKD (Same SI)": {
        "transaction_type": "Renewal (Same SI)",
        "age": 62,
        "region_tier": "tier_2",
        "sum_insured": 2000000,
        "prior_premium": 34000,
        "annual_income": 800000,
        "bmi": 26.0,
        "tobacco_type": "None",
        "tobacco_pack_years": 0,
        "alcohol_freq": "None",
        "condition_severity": "Severe",
        "condition_label": "Chronic Kidney Disease (Stage 3)",
        "family_history_major": False,
        "prior_claims_2yr": 2,
        "wearable_opt_in": False,
        "wearable_steps": 3000,
    },
    "4. Renewal + SI Increase ₹5L → ₹15L": {
        "transaction_type": "Sum Insured Increase",
        "age": 46,
        "region_tier": "tier_2",
        "existing_si": 500000,
        "sum_insured": 1500000,
        "prior_premium": 11500,
        "annual_income": 1500000,
        "bmi": 27.0,
        "tobacco_type": "None",
        "tobacco_pack_years": 0,
        "alcohol_freq": "None",
        "condition_severity": "Moderate",
        "condition_label": "Mild Pre-Diabetes",
        "family_history_major": False,
        "prior_claims_2yr": 0,
        "wearable_opt_in": False,
        "wearable_steps": 5500,
    },
}
