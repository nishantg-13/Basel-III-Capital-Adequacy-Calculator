#!/usr/bin/env python3
# ==============================================================================
# INDIAN BANK BASEL III CAPITAL ADEQUACY ANALYZER — VERSION 3.0
# CSV-Driven Risk Weights & CCF | Full RBI Compliance Checker
# ==============================================================================
#
# WHAT THIS SCRIPT DOES:
#   1. Reads a bank's balance sheet from a CSV file (you provide this)
#   2. Loads risk weights (RW) from a CSV table — easy to update as RBI revises
#   3. Loads Credit Conversion Factors (CCF) from a CSV table — same benefit
#   4. Computes Credit Risk RWA (on + off balance sheet)
#   5. Estimates Market Risk RWA and Operational Risk RWA
#   6. Assembles CET1, AT1, Tier 2, and Total Capital
#   7. Calculates CRAR, CET1 ratio, Tier 1 ratio, Leverage Ratio
#   8. Checks all ratios against RBI-prescribed minimums (Basel III, Indian version)
#   9. Exports every intermediate table and final result to CSV files
#
# REGULATORY FRAMEWORK:
#   - RBI Master Circular — Basel III Capital Regulations
#     (DBR.No.BP.BC.1/21.06.201/2015-16, updated periodically)
#   - RBI Circular: Revision of Risk Weights (16 Nov 2023)
#     → Raised consumer credit RW to 125%, NBFC bank credit RW to 125%
#   - BIS Basel III: A Global Regulatory Framework (June 2011, Rev Dec 2017)
#   - RBI D-SIB Framework (2014, updated 2022, 2024)
#   - RBI Master Direction on LCR (2014, updated 2023)
#
# ==============================================================================
# HOW TO RUN:
#   STEP 1:  Set GENERATE_TEMPLATES = True below; run → creates sample CSV files
#   STEP 2:  Fill in your bank's actual data in bank_balance_sheet.csv
#   STEP 3:  (Optional) Edit risk_weights.csv / ccf_table.csv if RBI updates RWs
#   STEP 4:  Set GENERATE_TEMPLATES = False; run → full analysis + CSV outputs
#
# INPUT CSV FILES:
#   bank_balance_sheet.csv  ← Your bank's data (3 columns: section, line_item, amount_cr)
#   risk_weights.csv        ← RW lookup table (auto-generated; edit anytime RBI revises)
#   ccf_table.csv           ← CCF lookup table (auto-generated; edit anytime RBI revises)
#
# OUTPUT CSV FILES (written to OUTPUT_DIR):
#   output_on_bs_rwa.csv    ← On-balance-sheet asset risk weights & RWA
#   output_off_bs_rwa.csv   ← Off-balance-sheet CCF, credit equivalents & RWA
#   output_capital.csv      ← Capital component breakdown (CET1, AT1, Tier 2)
#   output_ratios.csv       ← All capital ratios with RBI benchmarks
#   output_compliance.csv   ← Pass/Fail table for each RBI requirement
#   output_summary.csv      ← One-page executive summary of all key numbers
#
# ==============================================================================
# ASSUMPTIONS (IMPORTANT — READ BEFORE INTERPRETING RESULTS)
# ==============================================================================
# A1.  All monetary amounts are in Indian Rupees (₹) CRORES unless CSV unit
#      column specifies lakhs/millions. Conversion handled in parse_amount().
#
# A2.  CREDIT RISK: Standardized Approach (SA) is used — assigns risk weights
#      to exposures based on broad asset class (not borrower credit rating from
#      ECAI). This is how most Indian banks compute RWA under RBI's Basel III.
#      Banks using IRB (Internal Ratings Based) approach would have different RWAs.
#
# A3.  NO CREDIT RISK MITIGATION (CRM): Collateral, guarantees, and netting are
#      NOT applied. Actual RWA of a collateralized loan book will be LOWER.
#      This makes our computed CRAR slightly lower than the bank's reported CRAR.
#
# A4.  MARKET RISK: Estimated as 2% capital charge on total investment book.
#      Indian banks hold ~60-70% of investments in G-Secs (0% RW in trading book)
#      so actual market risk capital is modest. For precision, replace
#      MARKET_RISK_RWA with the bank's actual Standardized Duration Approach
#      (SDA) capital charge from its Pillar 3 disclosures.
#
# A5.  OPERATIONAL RISK: Basic Indicator Approach (BIA) with α = 15% using a
#      SINGLE year's gross income. Basel III requires 3-year average. Provide
#      3 years of gross income to avg_gross_income for full compliance.
#      Larger banks (e.g., SBI) may use Standardized Approach (TSA) instead.
#
# A6.  OBS COUNTERPARTY RW: All off-balance-sheet counterparties assumed 100% RW
#      after applying CCF. Actual RW depends on whether the counterparty is a
#      sovereign, bank, or corporate (would yield 0%, 20%, or 100% RW).
#
# A7.  REVALUATION RESERVE: Only 45% is eligible for Tier 2 (with a 55% haircut
#      applied). The remaining 55% is NOT counted in regulatory capital.
#      Source: RBI Master Circular para 4.3.2 (c).
#
# A8.  DEFERRED TAX ASSETS (DTA): DTAs exceeding 10% of CET1 (before deductions
#      for DTA and other intangibles) must be deducted from CET1.
#      DTAs below 10% threshold receive 100% risk weight.
#      Source: RBI Master Circular para 5.5 (iv).
#
# A9.  STANDARD ASSET PROVISION eligible for Tier 2 is CAPPED at 1.25% of total
#      Credit Risk-Weighted Assets. Source: RBI Master Circular para 4.4.3.
#
# A10. TIER 2 CAPITAL LIMIT: Tier 2 cannot exceed 100% of Tier 1 capital.
#      Source: RBI Master Circular para 4.1.
#
# A11. COUNTERCYCLICAL CAPITAL BUFFER (CCyB): Currently set to 0% by RBI
#      (as of April 2026). RBI has not activated CCyB yet. Update REG_MINIMUMS
#      dict if RBI activates it in future.
#
# A12. INTEREST EXPENDED ESTIMATION: If not present in the income CSV, interest
#      expended is estimated as 4.8% × deposits + 6.5% × borrowings.
#      These are FY2024-25 approximations for large PSU banks.
#      Private banks may have different deposit costs (~5-6%).
#
# A13. HOUSING LOAN RISK WEIGHTS are simplified here. Actual RBI tiered RWs
#      depend on LTV ratio and loan amount. Default used: 50% for general
#      housing loans (conservative middle estimate). Banks should apply the
#      full LTV-based tiering from RBI Master Circular para 5.3.
#      LTV ≤ 80%, loan ≤ ₹30L: 35% | LTV ≤ 80%, loan > ₹30L: 50%
#      LTV > 80%: 75-100% depending on LTV band.
# ==============================================================================


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 0 : IMPORTS
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

import pandas as pd           # Core library for data tables (DataFrames) and CSV I/O
import numpy as np            # Numerical operations (min, max, etc.)
import re                     # Regular expressions — used to clean text strings
import os                     # File/directory operations (path, makedirs)
import sys                    # System operations (exit, stderr)
import warnings               # Suppress non-critical pandas warnings
from difflib import SequenceMatcher  # Fuzzy text similarity scoring for fallback matching
from typing import Dict, List, Optional, Tuple, Any   # Python type hints (readability)
from datetime import datetime  # Timestamps for output file naming

# Suppress pandas SettingWithCopyWarning — common in chained assignments
warnings.filterwarnings('ignore')

# Improve display formatting in Jupyter / IPython environments
pd.set_option('display.max_rows', 300)
pd.set_option('display.max_colwidth', 80)
pd.set_option('display.float_format', '{:,.2f}'.format)

# Safe display function: uses IPython rich display if available, else print()
try:
    from IPython.display import display
except ImportError:
    display = print   # Fallback for plain Python (not Jupyter)

print("=" * 70)
print("  INDIAN BANK BASEL III CAPITAL ADEQUACY ANALYZER — v3.0")
print("=" * 70)
print("✅ [SECTION 0] Imports loaded successfully.")


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1 : USER CONFIGURATION
# Edit this section before running the script.
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

# ── File Paths ──────────────────────────────────────────────────────────────
# IMPORTANT: Change these paths to match where your files are stored.
# If you are running in Google Colab, use /content/your_file.csv
BALANCE_SHEET_CSV = "bank_balance_sheet.csv"    # Your bank's balance sheet data
RISK_WEIGHTS_CSV  = "risk_weights.csv"           # RW table (generated or custom)
CCF_TABLE_CSV     = "ccf_table.csv"              # CCF table (generated or custom)
OUTPUT_DIR        = "output"                     # All output CSVs go here

# ── Bank Identification ──────────────────────────────────────────────────────
BANK_NAME      = "State Bank of India"   # Must match key in REPORTED_RATIOS_FY25 for comparison
REPORTING_DATE = "2025-03-31"            # Balance sheet date (YYYY-MM-DD)

# ── Run Mode ─────────────────────────────────────────────────────────────────
# Set GENERATE_TEMPLATES = True ONCE to create sample CSV files.
# Then set it back to False for the actual analysis.
GENERATE_TEMPLATES = True    # True → create CSV templates & exit | False → run analysis

VERBOSE = True   # True → print detailed intermediate tables; False → quiet mode

# ── Gross Income for Operational Risk (for 3-year BIA) ──────────────────────
# If you have 3 years of gross income, fill them here (₹ Crores).
# Gross Income = Net Interest Income + Net Non-Interest Income
# Leave as 0.0 to let the script compute from the income statement CSV.
# NOTE: Basel III requires 3-year average; years with negative GI are excluded.
GROSS_INCOME_YR_MINUS1 = 0.0    # Previous year (T-1) Gross Income in ₹ Cr
GROSS_INCOME_YR_MINUS2 = 0.0    # Two years ago (T-2) Gross Income in ₹ Cr


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 2 : REGULATORY CONSTANTS
# Source: RBI Master Circular Basel III Capital Regulations (latest as of 2026)
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

# ── Minimum Capital Ratios ───────────────────────────────────────────────────
# India requires HIGHER capital than global Basel III minimums.
# Global: CET1=4.5%, Tier1=6%, CRAR=8% | India: CET1=5.5%, Tier1=7%, CRAR=9%
RBI_MINIMUMS: Dict[str, float] = {
    # Phase 1: Standalone minimums (no buffers added)
    "min_cet1_pct"       : 5.50,    # CET1 / RWA >= 5.5% (RBI; global Basel III: 4.5%)
    "min_tier1_pct"      : 7.00,    # Tier1 / RWA >= 7.0% (RBI; global: 6.0%)
    "min_crar_pct"       : 9.00,    # Total Capital / RWA >= 9.0% (RBI; global: 8.0%)

    # Phase 2: Capital Conservation Buffer (CCB)
    # Banks holding < CCB face restrictions on dividends and discretionary bonuses
    "ccb_pct"            : 2.50,    # CCB = 2.5% (same as Basel III global)

    # Phase 3: Combined minimum (including CCB) — practical working minimum
    "cet1_with_ccb_pct"  : 8.00,    # 5.5% + 2.5% = 8.0%
    "tier1_with_ccb_pct" : 9.50,    # 7.0% + 2.5% = 9.5%
    "crar_with_ccb_pct"  : 11.50,   # 9.0% + 2.5% = 11.5%

    # Countercyclical Capital Buffer (CCyB)
    # RBI can activate between 0% and 2.5% during credit booms.
    # As of April 2026: CCyB = 0% (not activated by RBI)
    "cccb_pct"           : 0.00,    # Update if RBI activates CCyB in future

    # Leverage Ratio (LR): Tier 1 Capital / Total Exposure >= threshold
    # D-SIBs (Systemically Important Banks): 4% | Others: 3.5%
    "leverage_dsib_pct"  : 4.00,
    "leverage_other_pct" : 3.50,

    # BIA alpha: Fixed by Basel III; 15% of average annual gross income
    "bia_alpha"          : 0.15,
}

# ── D-SIB (Domestic Systemically Important Bank) Surcharges ──────────────────
# Banks designated as D-SIBs must hold extra capital ("additional loss absorbency")
# IN ADDITION to the CET1 with CCB requirement.
# RBI designates D-SIBs annually (latest: SBI, HDFC Bank, ICICI Bank).
# Source: RBI Press Release on D-SIBs (annual update)
DSIB_SURCHARGES: Dict[str, float] = {
    "State Bank of India" : 0.80,   # Bucket 3 — highest systemic importance
    "SBI"                 : 0.80,
    "HDFC Bank"           : 0.40,   # Bucket 2
    "HDFC"                : 0.40,
    "ICICI Bank"          : 0.20,   # Bucket 1
    "ICICI"               : 0.20,
    # Add other D-SIBs here if designated. Non-listed banks have surcharge = 0.
}

# ── Reported Ratios from Bank Annual Reports (FY2024-25) ─────────────────────
# Used to benchmark our computed ratios against what banks themselves disclosed.
# Source: Pillar 3 Market Discipline Disclosures, Annual Reports FY24-25.
# Gap between computed vs reported is expected (see A2-A5 assumptions above).
REPORTED_RATIOS_FY25: Dict[str, Dict[str, float]] = {
    "State Bank of India"    : {"cet1": 11.30, "tier1": 12.40, "crar": 14.30},
    "SBI"                    : {"cet1": 11.30, "tier1": 12.40, "crar": 14.30},
    "Punjab National Bank"   : {"cet1": 12.17, "tier1": 14.13, "crar": 17.01},
    "PNB"                    : {"cet1": 12.17, "tier1": 14.13, "crar": 17.01},
    "Bank of Baroda"         : {"cet1": 13.00, "tier1": 14.82, "crar": 17.19},
    "BOB"                    : {"cet1": 13.00, "tier1": 14.82, "crar": 17.19},
    "Canara Bank"            : {"cet1": 11.57, "tier1": 13.60, "crar": 16.52},
    "Union Bank of India"    : {"cet1": 11.80, "tier1": 13.30, "crar": 16.60},
    "Bank of India"          : {"cet1": 11.40, "tier1": 12.80, "crar": 16.10},
    "Indian Bank"            : {"cet1": 13.50, "tier1": 15.00, "crar": 17.40},
    "Central Bank of India"  : {"cet1": 11.20, "tier1": 12.60, "crar": 15.80},
    "HDFC Bank"              : {"cet1": 17.00, "tier1": 17.50, "crar": 19.80},
    "ICICI Bank"             : {"cet1": 15.90, "tier1": 16.20, "crar": 17.20},
    "Kotak Mahindra Bank"    : {"cet1": 21.00, "tier1": 21.40, "crar": 22.30},
    "Axis Bank"              : {"cet1": 14.00, "tier1": 14.50, "crar": 17.00},
    "IndusInd Bank"          : {"cet1": 14.50, "tier1": 15.00, "crar": 17.50},
    "Yes Bank"               : {"cet1": 13.20, "tier1": 14.30, "crar": 18.30},
}

# ── Capital Component Keywords ────────────────────────────────────────────────
# These keyword lists are used to identify capital components from the
# balance sheet's equity section, guiding amounts to the correct capital tier.
# Source: RBI Master Circular Basel III — para 4.2 (CET1), 4.3 (AT1), 4.4 (T2)
CAPITAL_KEYWORDS: Dict[str, Dict[str, List[str]]] = {
    # CET1 — Common Equity Tier 1: highest quality, fully loss-absorbing capital
    # Includes: ordinary shares, retained earnings, disclosed reserves
    "cet1_add": {
        "paid_up_capital"    : ["paid up capital", "paid-up capital", "paid up equity",
                                 "share capital", "equity share capital", "equity capital"],
        "share_premium"      : ["share premium", "securities premium", "share premium account"],
        "statutory_reserves" : ["statutory reserve", "statutory reserves",
                                 "statutory and other reserves"],
        "capital_reserves"   : ["capital reserve", "capital reserves"],
        "ifr"                : ["investment fluctuation reserve", "investment fluctuation"],
        "fctr"               : ["foreign currency translation reserve",
                                 "foreign currency translation"],
        "revenue_reserves"   : ["revenue and other reserves", "revenue reserve",
                                 "general reserve", "other reserves", "special reserve",
                                 "general and other reserves", "general and revenue reserves"],
        "afs_reserve"        : ["afs reserve", "available for sale reserve"],
        "pl_balance"         : ["balance in profit and loss", "balance in p&l",
                                 "profit and loss account", "retained earnings",
                                 "profit carried forward", "surplus", "net profit carried",
                                 "credit balance in profit"],
        # EXCLUDED from CET1 (handled in code, not here): revaluation reserve
        # EXCLUDED from CET1 (DTA handled separately via threshold deduction logic)
    },
    # Deductions from CET1 (para 5 of RBI Master Circular)
    "cet1_deduct": {
        "intangible_assets"  : ["intangible", "intangible assets", "goodwill",
                                 "computer software", "core banking"],
        "accumulated_losses" : ["accumulated loss", "accumulated losses",
                                 "loss balance", "debit balance in p&l",
                                 "debit balance in profit", "net loss"],
        # DTA excess deduction handled in code (threshold = 10% of gross CET1)
    },
    # AT1 — Additional Tier 1: hybrid instruments with no maturity, loss absorbency
    # Examples: Perpetual Debt Instruments (PDIs), Perpetual NCPs
    "at1_add": {
        "pdi"                : ["perpetual debt instrument", "pdi", "ipdi",
                                 "perpetual bond", "at1 bond",
                                 "innovative perpetual debt", "additional tier 1",
                                 "perpetual non-convertible debenture", "perpetual debenture"],
        "pncps"              : ["perpetual non-cumulative preference", "pncps",
                                 "perpetual non cumulative preference shares"],
    },
    # Tier 2 — Supplementary capital; less loss-absorbing than Tier 1
    # Examples: Subordinated debt, general provisions, revaluation reserves (45%)
    "tier2_add": {
        "subordinated_debt"  : ["subordinated debt", "tier 2 bond", "tier ii bond",
                                 "subordinated bond", "sub debt",
                                 "subordinated debenture", "long term subordinated",
                                 "subordinated term loan"],
        "general_provisions" : ["provision for standard assets", "standard asset provision",
                                 "general provision", "floating provision",
                                 "countercyclical provision", "general provisions"],
        # NOTE: Revaluation Reserve (45% eligible) is identified in code below
        # because it requires splitting the total into 55% (excluded) / 45% (T2)
    },
}

print("✅ [SECTION 2] Regulatory constants loaded.")
print(f"   RBI Min CET1 = {RBI_MINIMUMS['min_cet1_pct']}%  |  "
      f"CET1+CCB = {RBI_MINIMUMS['cet1_with_ccb_pct']}%")
print(f"   RBI Min CRAR = {RBI_MINIMUMS['min_crar_pct']}%  |  "
      f"CRAR+CCB = {RBI_MINIMUMS['crar_with_ccb_pct']}%")
print(f"   CCyB currently: {RBI_MINIMUMS['cccb_pct']}% (not activated by RBI)")


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 3 : CSV TEMPLATE GENERATOR
# Generates the three starter CSV files. Run once (GENERATE_TEMPLATES = True).
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

def generate_risk_weight_template(output_path: str) -> None:
    """
    Generate the risk_weights.csv template with ALL RBI-prescribed risk weights.

    COLUMNS:
      asset_id       — Unique machine-readable identifier (no spaces)
      description    — Human-readable label
      keywords       — Pipe-separated (|) list of strings to match balance sheet items
      risk_weight_pct— Risk weight as a percentage (e.g., 0, 20, 35, 50, 75, 100, 125, 150)
      category       — Broad class: sovereign | interbank | retail | corporate |
                       investments | other
      rbi_reference  — Paragraph or circular reference
      notes          — Assumptions/caveats for this category

    RISK WEIGHT SOURCES:
      - RBI Master Circular Basel III Capital Regulations (para 5)
      - RBI Circular: Revision of Risk Weights, 16 Nov 2023 (FIDD.CO.Plan.BC.No.09)
      - BIS Basel III Standardized Approach for Credit Risk (Dec 2017)

    HOW TO UPDATE (when RBI changes risk weights):
      1. Open risk_weights.csv in Excel or any text editor
      2. Find the relevant asset_id row
      3. Update the risk_weight_pct value
      4. Save the file — the Python script reads it fresh each run
      5. No code changes needed!
    """
    # Each row: [asset_id, description, keywords(pipe-sep), rw_pct, category, reference, notes]
    rows = [
        # ── 0% RISK WEIGHT — No capital required ────────────────────────────
        # Rationale: Government/RBI obligations carry zero default risk for Indian banks
        ["cash_and_equivalents",
         "Cash and Cash Equivalents (vault cash, RBI currency chest)",
         "cash in hand|cash and balances|cash & balances|cash at bank|"
         "notes and coins|cash on hand|cash in vault",
         0, "sovereign",
         "RBI MC Basel III Para 5.1(i)",
         "Physical cash has zero credit risk; RBI Master Circular assigns 0% RW"],

        ["balance_with_rbi",
         "Balances with Reserve Bank of India (CRR, SLR, current account)",
         "balance with reserve bank|balances with rbi|balance with rbi|"
         "deposits with rbi|rbi current account|rbi - current account|"
         "balance with reserve bank of india",
         0, "sovereign",
         "RBI MC Basel III Para 5.1(ii)",
         "RBI is sovereign; 0% RW. CRR and excess SLR maintained here"],

        ["govt_securities",
         "Central/State Government Securities (G-Secs, T-Bills, SDLs)",
         "government securities|govt securities|g-sec|treasury bills|t-bills|"
         "dated government|state development loans|sdl|investment in government|"
         "investments in government|central government|state government securities|"
         "treasury bill|364 day|91 day|182 day|government of india|goi",
         0, "sovereign",
         "RBI MC Basel III Para 5.1(iii)",
         "GoI/State Govt backed; 0% RW. Largest asset class for Indian banks (SLR ~18.5%)"],

        ["ecgc_cgtmse_guarantee",
         "Loans Guaranteed by ECGC/CGTMSE/NCGTC (credit guarantee schemes)",
         "ecgc|cgtmse|ncgtc|credit guarantee fund|cgfmu|guaranteed by government",
         0, "sovereign",
         "RBI MC Basel III Para 5.1(iv)",
         "Government-backed credit guarantees → 0% RW on guaranteed portion only"],

        ["loans_against_own_fd",
         "Loans Against Own Fixed Deposits / Bank's Own Deposit",
         "loan against fixed deposit|loans against fd|loans against fixed deposit|"
         "advance against deposit|loans against own deposit|loans against fixed deposits and lic|"
         "loan against own fd",
         0, "secured",
         "RBI MC Basel III Para 5.3(i)",
         "Collateral is bank's own FD → zero net exposure → 0% RW (ASSUMPTION: FD fully covers loan)"],

        ["nabard_sidbi_deposits",
         "Deposits/Investments with NABARD, SIDBI, NHB (special-purpose entities)",
         "deposits placed with nabard|nabard sidbi nhb|deposits with nabard|"
         "nabard/sidbi/nhb|deposits placed with nabard sidbi nhb|"
         "ridf|rural infrastructure development fund",
         0, "sovereign",
         "RBI MC Basel III Para 5.1(v)",
         "Govt-owned entities with implicit sovereign support → 0% RW per RBI norms"],

        # ── 20% RISK WEIGHT ─────────────────────────────────────────────────
        # Interbank / high-grade instruments

        ["balance_with_banks",
         "Balances with Scheduled Commercial Banks (incl. call money)",
         "balances with banks|balance with banks|balance with other banks|"
         "money at call|money at call and short notice|balances with banks in india|"
         "balances with banks outside india|balances with banks and money|"
         "inter-bank deposits",
         20, "interbank",
         "RBI MC Basel III Para 5.2(i)",
         "Claims on Indian SCBs / foreign banks in OECD countries → 20% RW"],

        ["advances_to_banks",
         "Inter-bank Lending / Advances to Banks",
         "advances to banks|due from banks|inter-bank lending|interbank lending|"
         "lending to banks",
         20, "interbank",
         "RBI MC Basel III Para 5.2(i)",
         "Same as balance with banks → 20% RW"],

        ["other_approved_securities",
         "Other Approved Securities (PSU Bonds, NHB Bonds, Government Guaranteed)",
         "other approved securities|psu bonds|public sector bonds|nhb bonds|"
         "psu bond|government guaranteed bond|pfc bonds|recl bonds|irfc bonds",
         20, "investments",
         "RBI MC Basel III Para 5.2(ii)",
         "GoI/State Govt guaranteed PSU bonds → 20% RW (explicit guarantee required)"],

        ["loans_to_staff",
         "Loans and Advances to Bank's Own Staff/Employees",
         "staff loan|staff loans|loans to staff|employee loans|staff housing loan|"
         "staff vehicle loan",
         20, "retail",
         "RBI MC Basel III Para 5.3(ii)",
         "Internal staff loans → 20% RW (well-secured, low default history)"],

        ["corporate_rated_aaa",
         "Loans/Bonds to AAA-Rated Corporates (CARE AAA, CRISIL AAA, ICRA AAA)",
         "rated aaa|corporate aaa|corporate loans (rated aaa)|aaa rated|aaa+ rated",
         20, "corporate",
         "RBI MC Basel III Para 5.5(i)(a) | ECAI Rating: AAA",
         "Highest investment grade; 20% RW per RBI ECAI-based SA approach"],

        # ── 30% RISK WEIGHT ─────────────────────────────────────────────────

        ["corporate_rated_aa",
         "Loans/Bonds to AA-Rated Corporates (AA+, AA, AA-)",
         "rated aa|corporate aa|corporate loans (rated aa)|aa rated|aa+ rated|"
         "aa- rated|double a rated",
         30, "corporate",
         "RBI MC Basel III Para 5.5(i)(b) | ECAI Rating: AA",
         "Strong investment grade; 30% RW per RBI ECAI-based SA approach"],

        # ── 35% RISK WEIGHT ─────────────────────────────────────────────────

        ["housing_loan_below_30l",
         "Housing Loans up to ₹30 Lakh (LTV ≤ 80%) — Affordable segment",
         "housing loan upto 30|housing loans up to 30 lakh|home loan below 30|"
         "housing loan below 30 lakh|affordable housing loan",
         35, "retail",
         "RBI MC Basel III Para 5.3(iii)(a)",
         "ASSUMPTION: LTV ≤ 80% and loan ≤ ₹30L. Actual RW depends on LTV verification. "
         "LTV > 80%: use 75% or 100%. Per RBI notification DBR 2017"],

        # ── 50% RISK WEIGHT ─────────────────────────────────────────────────

        ["housing_loans_general",
         "Housing / Mortgage Loans (> ₹30 Lakh, LTV ≤ 80%) — General segment",
         "housing loan|housing loans|home loan|home loans|housing finance|"
         "mortgage loan|housing advances|residential mortgage|home mortgage|"
         "housing loan - general",
         50, "retail",
         "RBI MC Basel III Para 5.3(iii)(b)",
         "ASSUMPTION: LTV ≤ 80%. Loans > ₹30L with good LTV. "
         "See A13 in assumptions. RBI allows 35-100% range based on LTV"],

        ["corporate_rated_a",
         "Loans/Bonds to A-Rated Corporates (A+, A, A-)",
         "corporate loans (rated a)|corporate rated a|single a rated|"
         "a+ rated|a- rated|a rated corporate",
         50, "corporate",
         "RBI MC Basel III Para 5.5(i)(c) | ECAI Rating: A",
         "Investment grade (medium); 50% RW per RBI ECAI-based SA approach"],

        ["gold_loans",
         "Loans Against Gold / Gold Jewellery (all tenors)",
         "loan against gold|loans against gold|gold loan|gold loans|"
         "gold jewellery|gold and gold jewellery|loan on gold",
         50, "retail",
         "RBI MC Basel III Para 5.3(iv)",
         "Gold is high-value liquid collateral → 50% RW. "
         "Includes NSEL/MCX gold ETF backed loans (ASSUMPTION: gold fully covers loan)"],

        # ── 75% RISK WEIGHT ─────────────────────────────────────────────────
        # Regulatory Retail Portfolio (RRP): individual/SME exposures < ₹7.5 Cr

        ["education_loans",
         "Education / Student Loans (all levels, all amounts)",
         "education loan|education loans|student loan|education advance|"
         "vidya lakshmi|education credit",
         75, "retail",
         "RBI MC Basel III Para 5.3(v) — Qualifying RRP",
         "Treated as regulatory retail; 75% RW. Typically small-ticket, diversified"],

        ["vehicle_loans",
         "Vehicle / Auto / Commercial Vehicle Loans",
         "vehicle loan|vehicle loans|auto loan|car loan|commercial vehicle|"
         "two wheeler loan|auto advance|vehicle advance|tractor loan",
         75, "retail",
         "RBI MC Basel III Para 5.3(v) — Qualifying RRP",
         "Standard retail product; 75% RW per RRP classification"],

        ["msme_advances",
         "MSME (Micro, Small & Medium Enterprises) Loans",
         "msme|msme advances|micro small medium|small enterprise|"
         "sme advances|msme loans|micro enterprise|small and medium|"
         "msme credit",
         75, "retail",
         "RBI MC Basel III Para 5.3(v) — Qualifying RRP",
         "ASSUMPTION: MSME exposure < ₹7.5 Cr per borrower. "
         "Higher exposures should be classified as corporate (100% or ECAI-based RW)"],

        ["agriculture_advances",
         "Agriculture / Allied Activities / Kisan Credit Card / Crop Loans",
         "agriculture|agricultural|agri loan|crop loan|kisan credit|"
         "agriculture and allied|kcc|kisan|agri credit|"
         "farm loan|agricultural credit|allied activity|"
         "agricultural term loan",
         75, "retail",
         "RBI MC Basel III Para 5.3(v) — Qualifying RRP",
         "ASSUMPTION: Per-borrower agriculture exposure < ₹7.5 Cr → 75% RW. "
         "Large agri loans to corporates/cooperatives → 100% RW"],

        ["priority_sector_other",
         "Priority Sector Advances (other than agriculture/MSME — e.g., renewable energy)",
         "priority sector|weaker section|priority sector advance|"
         "self help group|shg|joint liability group|jlg",
         75, "retail",
         "RBI MC Basel III Para 5.3(v) — Qualifying RRP",
         "Small-ticket priority sector loans qualify as RRP → 75% RW"],

        ["cre_residential_housing",
         "Commercial Real Estate — Residential Housing (CRE-RH)",
         "cre-rh|commercial real estate residential|cre rh|"
         "residential cre|commercial real estate - residential",
         75, "corporate",
         "RBI MC Basel III Para 5.5(vi)(b)",
         "CRE-RH gets concessional 75% RW (vs 100% for other CRE) "
         "per RBI's Housing Sector support policy"],

        ["microfinance_rrp",
         "Microfinance Loans to Individuals (qualifying Regulatory Retail Portfolio)",
         "microfinance rrp|microfinance qualifying|mfi qualifying|qualifying microfinance",
         75, "retail",
         "RBI MC Basel III Para 5.3(v) — Qualifying RRP",
         "Small MFI loans to individuals meeting RRP criteria → 75% RW"],

        # ── 100% RISK WEIGHT ────────────────────────────────────────────────
        # Default weight for most corporate and general exposures

        ["corporate_rated_bbb",
         "Loans to BBB-Rated Corporates (BBB+, BBB, BBB-)",
         "rated bbb|corporate bbb|corporate loans (rated bbb)|bbb rated|"
         "triple b rated|bbb+ rated|bbb- rated",
         100, "corporate",
         "RBI MC Basel III Para 5.5(i)(d) | ECAI Rating: BBB",
         "Lowest investment grade; 100% RW"],

        ["corporate_unrated",
         "Loans to Unrated Corporates (no valid ECAI rating)",
         "unrated|corporate loans (unrated)|corporate unrated|unrated corporate|"
         "unrated/others|unrated advances|without rating",
         100, "corporate",
         "RBI MC Basel III Para 5.5(ii)",
         "ASSUMPTION: All corporates not explicitly rated → 100% RW. "
         "Most Indian SMEs and mid-corporates fall here"],

        ["commercial_real_estate",
         "Commercial Real Estate Exposure (CRE — non-residential)",
         "commercial real estate|cre exposure|cre loan|real estate developer|"
         "builder loan|commercial property loan",
         100, "corporate",
         "RBI MC Basel III Para 5.5(vi)(a)",
         "CRE is cyclical and higher risk; 100% RW. "
         "RBI has kept CRE RW elevated since 2007 crisis"],

        ["nbfc_exposure",
         "Bank Credit to NBFCs (Non-Banking Financial Companies)",
         "nbfc|non banking financial|non-banking financial|nbfc advance|"
         "loan to nbfc|credit to nbfc",
         125, "corporate",
         "RBI Circular FIDD.CO.Plan.BC.No.09 (16 Nov 2023)",
         "UPDATED Nov 2023: RBI raised NBFC RW from 100% to 125% "
         "due to growing bank-NBFC interconnectedness risk. "
         "Exception: NBFC credit for priority sector / HDFC-type HFCs"],

        ["fixed_assets",
         "Bank Premises, Furniture, Office Equipment, Other Fixed Assets",
         "fixed asset|fixed assets|premises|bank premises|furniture|"
         "office equipment|property plant|other fixed assets|capital work|"
         "leasehold improvement",
         100, "other",
         "RBI MC Basel III Para 5.8",
         "Physical assets → 100% RW. Cannot be liquidated quickly in stress"],

        ["intangible_assets_rwa",
         "Intangible Assets (not deducted from CET1 — residual portion)",
         "intangible|goodwill|computer software|core banking solution|cbs",
         100, "other",
         "RBI MC Basel III Para 5.8",
         "Intangibles are deducted from CET1; residual (if any) → 100% RW. "
         "Most Indian banks deduct goodwill/software fully from CET1"],

        ["deferred_tax_assets",
         "Deferred Tax Assets (DTAs — below 10% CET1 threshold)",
         "deferred tax asset|deferred tax assets|dta",
         100, "other",
         "RBI MC Basel III Para 5.5(iv) + Para 5.8",
         "DTAs above 10% of CET1 are DEDUCTED from CET1 (handled in capital code). "
         "DTAs below threshold: 100% RW applies (this entry handles that portion)"],

        ["other_assets",
         "Other Assets (accruals, prepaid, interest receivable, misc. assets)",
         "other asset|other assets|accrued interest|interest accrued|prepaid|"
         "advance tax|tax paid in advance|receivable|inter-office|stationery|"
         "non-banking assets|derivative asset|derivative assets|"
         "other miscellaneous|assets under construction|claim receivable|sundry debtors",
         100, "other",
         "RBI MC Basel III Para 5.8",
         "Catch-all for unclassified assets; conservative 100% RW applied"],

        ["other_investments",
         "Other/Non-SLR Investments (equities, debentures, MFs not govt-backed)",
         "shares|debentures and bonds|investments in shares|investments in debentures|"
         "non-slr investments|other investments|mutual fund|units of mutual|"
         "investments in subsidiaries|subsidiaries and joint ventures|"
         "equity shares|preference shares|corporate bonds",
         100, "investments",
         "RBI MC Basel III Para 5.6",
         "Non-sovereign non-bank investments → 100% RW as default. "
         "Equity in subsidiaries often deducted from capital instead"],

        ["advances_general",
         "General / Unclassified Advances (bills, OD, CC, WC) — catch-all",
         "advances|loans and advances|bills purchased|bills discounted|"
         "cash credit|overdraft|term loan|working capital|advances outside india|"
         "gross advances|net advances|total advances",
         100, "corporate",
         "RBI MC Basel III Para 5.5 (default)",
         "Catch-all for advances not matched to specific categories. "
         "100% RW is conservative; actual RW may be lower with granular data"],

        # ── 125% RISK WEIGHT ────────────────────────────────────────────────
        # High-risk consumer and capital-market exposures

        ["consumer_credit_unsecured",
         "Consumer Credit / Unsecured Personal Loans (excl. housing/education/vehicle/gold)",
         "consumer credit|personal loan|personal loans|unsecured consumer|"
         "unsecured personal|unsecured loan|personal advance",
         125, "retail",
         "RBI Circular FIDD.CO.Plan.BC.No.09 (16 Nov 2023)",
         "UPDATED Nov 2023: RW raised from 100% to 125% due to rapid growth "
         "in unsecured retail credit and rising delinquencies in this segment. "
         "Excludes: housing, education, vehicle, gold, MSME loans"],

        ["nbfc_credit",
         "Bank Credit to Non-Priority-Sector NBFCs (post Nov 2023 revision)",
         "nbfc credit|credit to nbfc|bank loans to nbfc|nbfc term loan",
         125, "corporate",
         "RBI Circular FIDD.CO.Plan.BC.No.09 (16 Nov 2023)",
         "UPDATED Nov 2023: RW raised from 100% to 125%. "
         "Exceptions: NBFC loans for priority sector, NHB-regulated HFCs, "
         "NBFCs with government guarantee retain lower RW"],

        ["capital_market_exposure",
         "Capital Market Exposure (equity market, IPO financing, margin funding)",
         "capital market exposure|capital market|ipo financing|margin funding|"
         "stock broker loan|equity market",
         125, "investments",
         "RBI MC Basel III Para 5.6(iii)",
         "RBI prescribes 125% RW for direct/indirect capital market exposures "
         "to prevent excessive leverage in equity markets via bank credit"],

        # ── 150% RISK WEIGHT ────────────────────────────────────────────────
        # Highest risk categories; significant capital consumption

        ["credit_card_receivables",
         "Credit Card Receivables / Outstanding (consumer + corporate cards)",
         "credit card|credit card receivable|credit card outstanding|"
         "card receivables|credit cards",
         150, "retail",
         "RBI MC Basel III Para 5.3(vi)",
         "Credit card is revolving unsecured credit; highest retail RW at 150%. "
         "Higher delinquency rates justify this elevated treatment"],

        ["corporate_below_bbb",
         "Loans to Below-BBB / Speculative Grade Corporates (BB, B, D ratings)",
         "below bbb|speculative grade|rated bb|rated b|rated d|"
         "non-investment grade|junk rated|below investment grade",
         150, "corporate",
         "RBI MC Basel III Para 5.5(i)(e) | ECAI Rating: Below BBB",
         "Sub-investment grade → high default risk → 150% RW. "
         "Banks should seek rating confirmation from CRISIL/CARE/ICRA/Brickwork"],

        ["venture_capital",
         "Venture Capital / Private Equity Investments",
         "venture capital|venture fund|private equity|pe fund|vc fund",
         150, "investments",
         "RBI MC Basel III Para 5.6(iv)",
         "Illiquid, speculative investments → 150% RW. High capital charge "
         "discourages banks from taking equity-like risk"],
    ]

    # Build DataFrame with descriptive column headers
    df = pd.DataFrame(rows, columns=[
        "asset_id",          # Unique code (no spaces, used as dictionary key)
        "description",       # Plain English label
        "keywords",          # Pipe-separated match terms (edit to add/remove terms)
        "risk_weight_pct",   # The risk weight percentage (0, 20, 35, 50, 75, 100, 125, 150)
        "category",          # Asset class grouping
        "rbi_reference",     # Regulatory source (para or circular reference)
        "notes"              # Assumptions/caveats for this row
    ])

    # Write to CSV — this file can now be edited directly without touching Python code
    df.to_csv(output_path, index=False)
    print(f"✅ Generated risk_weights.csv: {df.shape[0]} categories → {output_path}")
    return df


def generate_ccf_template(output_path: str) -> None:
    """
    Generate the ccf_table.csv template with RBI-prescribed Credit Conversion Factors.

    WHAT IS A CCF?
    Off-balance-sheet (OBS) items like guarantees and letters of credit are
    CONTINGENT exposures — they might or might not become actual credit.
    The CCF converts the notional OBS amount to a "credit equivalent" amount:
        Credit Equivalent = Notional OBS Amount × CCF
    Then: RWA_OBS = Credit Equivalent × Counterparty Risk Weight
    Source: RBI Master Circular Basel III — para 8 (Off-Balance Sheet Items)

    COLUMNS:
      obs_id          — Unique identifier
      description     — Human-readable description
      keywords        — Pipe-separated match strings
      ccf             — Credit Conversion Factor (0.00 to 1.00)
      counterparty_rw — Counterparty risk weight % (usually 100; adjust for banks=20%)
      rbi_reference   — Regulatory source
      notes           — Assumptions/caveats

    HOW TO UPDATE:
      Same as risk_weights.csv — edit the CSV file; code reads it fresh each run.
    """
    rows = [
        # CCF = 0.00 → No capital charge (commitment is unconditionally cancellable)
        ["unconditionally_cancellable",
         "Unconditionally Cancellable Commitments / Uncommitted Facilities",
         "unconditionally cancellable|uncommitted facility|uncommitted line",
         0.00, 100,
         "RBI MC Basel III Para 8.1(a)",
         "Bank can cancel at any time with no prior notice → 0% CCF → 0 RWA. "
         "Most overdraft facilities to retail customers qualify here"],

        # CCF = 0.20 → Low contingency; short-term trade finance
        ["lc_short_term_trade",
         "Short-Term Self-Liquidating Letters of Credit (import/export trade LC)",
         "letter of credit|letters of credit|trade lc|import lc|export lc|"
         "documentary lc|usance lc|trade finance lc",
         0.20, 100,
         "RBI MC Basel III Para 8.1(b)",
         "Trade LCs are self-liquidating (backed by underlying trade transaction); "
         "20% CCF. Risk materializes only if both buyer AND seller default simultaneously"],

        ["commitment_up_to_1yr",
         "Commitments with Maturity up to 1 Year (short-term credit lines)",
         "commitment upto 1 year|short term commitment|commitment less than one year|"
         "credit commitment less than 1 year",
         0.20, 100,
         "RBI MC Basel III Para 8.1(c)",
         "Short-term commitments → 20% CCF. Short tenor limits potential loss exposure"],

        # CCF = 0.50 → Medium contingency; longer maturities or partial exposure
        ["commitment_over_1yr",
         "Commitments with Original Maturity > 1 Year (credit facilities, revolving lines)",
         "commitment over 1 year|long term commitment|credit facility over|"
         "partly paid investments|liability for partly paid",
         0.50, 100,
         "RBI MC Basel III Para 8.1(d)",
         "Longer tenor → higher probability of drawdown → 50% CCF. "
         "Revolving credit facilities > 1 year typically fall here"],

        ["claims_not_acknowledged",
         "Claims Not Acknowledged as Debts / Contingent Liabilities (disputed)",
         "claims against|claims not acknowledged|not acknowledged as debts|"
         "disputed claims|claims contingent",
         0.50, 100,
         "RBI MC Basel III Para 8.2",
         "Litigation claims: possible but uncertain liability → 50% CCF. "
         "If claim is highly likely, bank should provision rather than use CCF"],

        ["forward_contracts_fx",
         "Forward Exchange Contracts / Currency Swaps (market risk counterparty)",
         "forward exchange|forward contract|currency swap|fx forward|"
         "foreign exchange forward|fx derivative",
         0.10, 100,
         "RBI MC Basel III Para 8.3(a)",
         "Short-dated FX forwards → 10% CCF (low residual maturity). "
         "Use Current Exposure Method (CEM) for derivatives if more accurate"],

        # CCF = 1.00 → Full credit equivalent; high probability of exposure
        ["bank_guarantees",
         "Bank Guarantees / Standby Letters of Credit / Financial Guarantees",
         "guarantee|guarantees given|bank guarantee|financial guarantee|"
         "standby lc|standby letter of credit|performance guarantee|"
         "bid bond|deferred payment guarantee|dpg",
         1.00, 100,
         "RBI MC Basel III Para 8.1(e)",
         "Full credit equivalent because bank MUST pay if beneficiary demands. "
         "Financial guarantees (deferred payment) have higher default probability "
         "than performance guarantees; both get 100% CCF per RBI SA approach"],

        ["acceptances_endorsements",
         "Bills of Exchange Accepted / Endorsed by the Bank (acceptances)",
         "acceptance|acceptances|endorsement|endorsements|"
         "acceptances endorsements|co-acceptance",
         1.00, 100,
         "RBI MC Basel III Para 8.1(f)",
         "Bank has accepted or endorsed the bill → unconditional payment obligation. "
         "100% CCF because bank cannot refuse payment if presentment is proper"],

        ["other_contingent_full",
         "Other Contingent Liabilities / Items Contingently Liable (catch-all OBS)",
         "other contingent|contingent liabilities|other items contingently liable|"
         "other off-balance|other obs item",
         0.50, 100,
         "RBI MC Basel III Para 8.2 (residual)",
         "ASSUMPTION: Unclassified OBS items get 50% CCF as a conservative default. "
         "Review each item individually for more accurate CCF assignment"],
    ]

    df = pd.DataFrame(rows, columns=[
        "obs_id",            # Unique code for this OBS category
        "description",       # Plain English description
        "keywords",          # Pipe-separated match terms
        "ccf",               # Credit Conversion Factor (0.00–1.00)
        "counterparty_rw",   # Counterparty risk weight % (post-CCF conversion)
        "rbi_reference",     # RBI circular / para reference
        "notes"              # Assumptions and caveats
    ])

    df.to_csv(output_path, index=False)
    print(f"✅ Generated ccf_table.csv: {df.shape[0]} OBS categories → {output_path}")
    return df


def generate_balance_sheet_template(output_path: str) -> None:
    """
    Generate a sample bank_balance_sheet.csv showing the required format.

    REQUIRED CSV FORMAT (3 columns):
      section   — One of: assets | liabilities | equity | off_balance_sheet | income_statement
      line_item — Description of the balance sheet item (must match keywords in risk_weights.csv)
      amount_cr — Amount in ₹ Crores (use . for decimals; parentheses for negatives)

    TIPS:
      - Use amounts as they appear in the bank's Schedule format (₹ Crores)
      - Negative amounts: use -1234.56 or (1234.56) format
      - Section names must match exactly: assets, liabilities, equity, off_balance_sheet, income_statement
      - The template below shows a PSU bank format (SBI/PNB style)
      - Private banks may use slightly different line item descriptions
    """
    rows = [
        # ASSETS (Schedule 6-11 of Indian Bank P&L / Balance Sheet)
        ("assets", "Cash in Hand",                               12345.00),
        ("assets", "Balance with Reserve Bank of India",         85000.00),
        ("assets", "Balances with Banks and Money at Call",       8500.00),
        ("assets", "Government Securities (SLR)",               450000.00),
        ("assets", "Other Approved Securities (PSU Bonds)",      25000.00),
        ("assets", "Other Investments (Shares, Debentures, MF)", 45000.00),
        ("assets", "Housing Loans",                             185000.00),
        ("assets", "Vehicle Loans",                              28000.00),
        ("assets", "Education Loans",                            15000.00),
        ("assets", "Gold Loans",                                 22000.00),
        ("assets", "MSME Advances",                             120000.00),
        ("assets", "Agriculture and Allied Activities",         180000.00),
        ("assets", "Personal Loans (Unsecured Consumer Credit)", 55000.00),
        ("assets", "Corporate Loans (Rated AA)",                 35000.00),
        ("assets", "Corporate Loans (Rated A)",                  42000.00),
        ("assets", "Corporate Loans (Unrated)",                  95000.00),
        ("assets", "NBFC Advances",                              18000.00),
        ("assets", "Commercial Real Estate Loans",               12000.00),
        ("assets", "Credit Card Receivables",                     8500.00),
        ("assets", "Fixed Assets (Premises and Equipment)",       9200.00),
        ("assets", "Deferred Tax Assets",                         3400.00),
        ("assets", "Other Assets (Accrued Interest, Prepaid)",   14200.00),

        # LIABILITIES (Schedule 1-5 of Balance Sheet)
        ("liabilities", "Capital (Equity Share Capital)",         8924.00),
        ("liabilities", "Deposits (Savings + Current + Term)",  3850000.00),
        ("liabilities", "Borrowings from RBI and Other Banks",  185000.00),
        ("liabilities", "Subordinated Debt (Tier 2 Bonds)",      25000.00),
        ("liabilities", "Perpetual Debt Instrument (AT1 Bonds)", 15000.00),
        ("liabilities", "Other Liabilities and Provisions",      42000.00),

        # EQUITY (Schedule for Equity / Capital & Reserves)
        ("equity", "Paid Up Capital",                              8924.00),
        ("equity", "Share Premium (Securities Premium Account)",   8250.00),
        ("equity", "Statutory Reserves",                          95000.00),
        ("equity", "Capital Reserves",                             3200.00),
        ("equity", "Investment Fluctuation Reserve (IFR)",         8500.00),
        ("equity", "Revenue and Other Reserves",                  22000.00),
        ("equity", "Revaluation Reserve",                          4500.00),
        ("equity", "Balance in Profit and Loss Account",          18500.00),
        ("equity", "Provision for Standard Assets",                8200.00),
        ("equity", "Intangible Assets",                           -1200.00),

        # OFF-BALANCE SHEET (Contingent Liabilities — Schedule 12)
        ("off_balance_sheet", "Bank Guarantees",                  85000.00),
        ("off_balance_sheet", "Letters of Credit (Trade LC)",     42000.00),
        ("off_balance_sheet", "Acceptances and Endorsements",     28000.00),
        ("off_balance_sheet", "Forward Exchange Contracts",       15000.00),
        ("off_balance_sheet", "Claims Not Acknowledged as Debts",  3200.00),
        ("off_balance_sheet", "Other Contingent Liabilities",      4500.00),

        # INCOME STATEMENT (Schedules 13-16 of P&L Account)
        ("income_statement", "Interest Earned (Interest on Advances)", 185000.00),
        ("income_statement", "Interest on Investments",                  85000.00),
        ("income_statement", "Interest on Balances with RBI",            4200.00),
        ("income_statement", "Interest Expended (Interest on Deposits)", 125000.00),
        ("income_statement", "Interest on Borrowings",                   12000.00),
        ("income_statement", "Commission, Exchange and Brokerage",        8500.00),
        ("income_statement", "Profit on Sale of Investments",             3200.00),
        ("income_statement", "Dividend Income",                            850.00),
        ("income_statement", "Miscellaneous Income",                      2100.00),
    ]

    df = pd.DataFrame(rows, columns=["section", "line_item", "amount_cr"])
    df.to_csv(output_path, index=False)
    print(f"✅ Generated bank_balance_sheet.csv: {df.shape[0]} rows → {output_path}")
    print(f"   IMPORTANT: Replace sample amounts with your bank's actual figures!")


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 4 : CSV LOADERS
# Functions that read the CSV files and validate their structure
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

def load_risk_weights(filepath: str) -> pd.DataFrame:
    """
    Load the risk weight lookup table from risk_weights.csv.

    VALIDATION: Checks that required columns are present and risk_weight_pct
    is numeric. Prints summary of categories by risk weight band.

    RETURNS: DataFrame with columns [asset_id, description, keywords,
             risk_weight_pct, category, rbi_reference, notes]
    """
    # Read CSV into DataFrame
    df = pd.read_csv(filepath, dtype=str)

    # ── Validate required columns ───────────────────────────────────────────
    required_cols = ["asset_id", "description", "keywords", "risk_weight_pct", "category"]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"risk_weights.csv missing columns: {missing}. "
                         f"Regenerate template with GENERATE_TEMPLATES = True")

    # ── Convert risk_weight_pct to numeric ──────────────────────────────────
    # pd.to_numeric with errors='coerce' converts bad values to NaN (not crash)
    df["risk_weight_pct"] = pd.to_numeric(df["risk_weight_pct"], errors="coerce")
    invalid_rw = df[df["risk_weight_pct"].isna()]
    if len(invalid_rw) > 0:
        print(f"  ⚠️  {len(invalid_rw)} rows have invalid risk_weight_pct — set to 100%:")
        print(f"     {invalid_rw['asset_id'].tolist()}")
        df["risk_weight_pct"].fillna(100.0, inplace=True)  # Default to 100% if missing

    # ── Print summary ───────────────────────────────────────────────────────
    rw_summary = df.groupby("risk_weight_pct").size().reset_index(name="count")
    print(f"✅ [LOADER] Loaded risk_weights.csv: {len(df)} categories")
    for _, row in rw_summary.iterrows():
        print(f"   → RW {row['risk_weight_pct']:>5.0f}%: {row['count']} categories")

    return df


def load_ccf_table(filepath: str) -> pd.DataFrame:
    """
    Load the Credit Conversion Factor table from ccf_table.csv.

    VALIDATION: Checks columns, ensures CCF is between 0.00 and 1.00,
    and counterparty_rw is numeric.

    RETURNS: DataFrame with columns [obs_id, description, keywords, ccf,
             counterparty_rw, rbi_reference, notes]
    """
    df = pd.read_csv(filepath, dtype=str)

    # ── Validate ─────────────────────────────────────────────────────────────
    required_cols = ["obs_id", "description", "keywords", "ccf", "counterparty_rw"]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"ccf_table.csv missing columns: {missing}. Regenerate template.")

    # Convert CCF and counterparty_rw to numeric
    df["ccf"]             = pd.to_numeric(df["ccf"], errors="coerce").fillna(1.00)
    df["counterparty_rw"] = pd.to_numeric(df["counterparty_rw"], errors="coerce").fillna(100.0)

    # Validate CCF is in [0, 1]
    invalid_ccf = df[(df["ccf"] < 0) | (df["ccf"] > 1)]
    if len(invalid_ccf) > 0:
        print(f"  ⚠️  {len(invalid_ccf)} CCF values outside [0,1]. Clamping to [0,1].")
        df["ccf"] = df["ccf"].clip(0.0, 1.0)   # Clamp to valid range

    print(f"✅ [LOADER] Loaded ccf_table.csv: {len(df)} OBS categories")
    return df


def parse_amount(val: Any) -> float:
    """
    Convert a raw CSV cell value to a float (in ₹ Crores).

    HANDLES:
      - Plain numbers: "12345.67"
      - Numbers with commas: "12,345.67"
      - Parentheses for negatives: "(1234.56)" → -1234.56
      - Lakh / Crore suffixes: "1234 Cr", "50000 Lakh"
      - NaN / empty cells → 0.0

    ASSUMPTION (A1): Default unit is ₹ Crores. Lakhs are divided by 100.
    """
    if pd.isna(val):
        return 0.0   # Empty cell treated as zero

    if isinstance(val, (int, float)):
        return float(val)   # Already numeric

    # Convert to string, remove currency symbols and whitespace
    val = str(val).strip()
    val = val.replace('₹', '').replace('Rs.', '').replace('Rs', '')
    val = val.replace(',', '').replace(' ', '')   # Remove commas and spaces

    # Handle parentheses notation for negatives: (1234) → -1234
    if val.startswith('(') and val.endswith(')'):
        val = '-' + val[1:-1]

    # Handle unit suffixes
    multiplier = 1.0
    val_lower = val.lower()
    if val_lower.endswith(('crore', 'crores', 'cr')):
        val = re.sub(r'(crores?|cr)$', '', val_lower)   # Strip the suffix
    elif val_lower.endswith(('lakh', 'lakhs')):
        val = re.sub(r'(lakhs?)$', '', val_lower)
        multiplier = 0.01   # 1 Lakh = 0.01 Crore

    try:
        return float(val) * multiplier
    except (ValueError, TypeError):
        return 0.0   # Non-parseable values → 0


def load_balance_sheet(filepath: str, bank_name: str = "", reporting_date: str = "") -> dict:
    """
    Load and parse a bank's balance sheet from CSV into a structured dictionary.

    EXPECTED CSV FORMAT (3 columns):
      Column 1: section   — One of: assets | liabilities | equity |
                            off_balance_sheet | income_statement
      Column 2: line_item — Description of the item (text)
      Column 3: amount_cr — Amount in ₹ Crores

    RETURNS:
      dict with keys: bank_name, reporting_date, assets, liabilities,
                      equity, off_balance_sheet, income_statement
      Each section value is a pandas DataFrame with columns [line_item, amount]

    HOW SECTION DETECTION WORKS:
      1. If CSV has ≥ 3 columns and first column contains section keywords → use column 1
      2. If CSV has 2 columns → read as sequential sections (legacy format)
    """
    # Valid section names (what we expect in column 1 of the CSV)
    VALID_SECTIONS = {
        "assets"            : "assets",
        "asset"             : "assets",
        "liabilities"       : "liabilities",
        "liability"         : "liabilities",
        "equity"            : "equity",
        "capital"           : "equity",
        "off_balance_sheet" : "off_balance_sheet",
        "obs"               : "off_balance_sheet",
        "contingent"        : "off_balance_sheet",
        "income_statement"  : "income_statement",
        "income"            : "income_statement",
        "profit_and_loss"   : "income_statement",
        "p&l"               : "income_statement",
    }

    # ── Read raw CSV ──────────────────────────────────────────────────────────
    ext = os.path.splitext(filepath)[1].lower()
    if ext == '.csv':
        df_raw = pd.read_csv(filepath, header=None, dtype=str)
    elif ext in ('.xlsx', '.xls'):
        df_raw = pd.read_excel(filepath, sheet_name=0, header=None, dtype=str)
    else:
        raise ValueError(f"Unsupported file type '{ext}'. Use .csv or .xlsx")

    df_raw = df_raw.dropna(how='all').reset_index(drop=True)   # Remove blank rows

    # ── Detect and skip header row ────────────────────────────────────────────
    # Check if row 0 contains header words (section, item, amount, particular)
    first_row_text = ' '.join([str(c).lower() for c in df_raw.iloc[0] if pd.notna(c)])
    has_header = any(w in first_row_text for w in
                     ['section', 'line_item', 'amount', 'particular', 'item'])
    if has_header:
        df_raw = df_raw.iloc[1:].reset_index(drop=True)   # Skip header row

    # ── Assign column names ───────────────────────────────────────────────────
    ncols = df_raw.shape[1]
    if ncols >= 3:
        # 3-column format: section | line_item | amount_cr [extra cols ignored]
        df_raw.columns = ['section', 'line_item', 'amount'] + \
                          [f'_extra_{i}' for i in range(ncols - 3)]
    elif ncols == 2:
        # 2-column format: line_item | amount (section detected from content)
        df_raw.columns = ['line_item', 'amount']
        df_raw['section'] = ''
    else:
        raise ValueError(f"CSV must have at least 2 columns. Found: {ncols}")

    # ── Convert amounts to floats ─────────────────────────────────────────────
    df_raw['amount'] = df_raw['amount'].apply(parse_amount)

    # ── Initialize result structure ────────────────────────────────────────────
    result = {
        "bank_name"       : bank_name or os.path.splitext(os.path.basename(filepath))[0],
        "reporting_date"  : reporting_date,
        "assets"          : [],     # Each section is a list, converted to DataFrame later
        "liabilities"     : [],
        "equity"          : [],
        "off_balance_sheet": [],
        "income_statement": [],
    }

    # ── Iterate through rows and route to correct section ─────────────────────
    current_section = None   # Used for 2-column format fallback
    for _, row in df_raw.iterrows():
        item    = str(row.get('line_item', '')).strip()
        sec_raw = str(row.get('section',   '')).strip().lower().replace(' ', '_')
        amt     = row['amount']

        if not item or item.lower() in ('nan', 'none', ''):
            continue   # Skip empty rows

        # Route using section column (3-col format)
        if 'section' in df_raw.columns and sec_raw in VALID_SECTIONS:
            section = VALID_SECTIONS[sec_raw]
        elif current_section:
            section = current_section   # Inherit from last known section (2-col)
        else:
            continue   # Cannot determine section — skip row

        # Append the item to the correct section list (include zero amounts too)
        if section in result and isinstance(result[section], list):
            result[section].append({"line_item": item, "amount": amt})

    # ── Convert section lists to DataFrames ───────────────────────────────────
    for sec in ["assets", "liabilities", "equity", "off_balance_sheet", "income_statement"]:
        if result[sec]:   # Non-empty list → DataFrame
            result[sec] = pd.DataFrame(result[sec])
        else:             # Empty → empty DataFrame with correct columns
            result[sec] = pd.DataFrame(columns=["line_item", "amount"])

    # ── Print loading summary ─────────────────────────────────────────────────
    print(f"\n{'='*65}")
    print(f"  BALANCE SHEET LOADED: {result['bank_name']}")
    print(f"  Reporting Date: {result['reporting_date']}")
    print(f"{'='*65}")
    for sec in ["assets", "liabilities", "equity", "off_balance_sheet", "income_statement"]:
        df_sec = result[sec]
        n_items = len(df_sec)
        total   = df_sec['amount'].sum() if n_items > 0 else 0.0
        print(f"  {sec:<25}: {n_items:>3} items | Total = ₹{total:>15,.0f} Cr")

    return result


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 5 : KEYWORD MATCHING ENGINE
# This is the "brain" of the analyzer — it maps each balance sheet line item
# to a risk weight category using three strategies in priority order:
#   1. Exact substring match (fastest, highest confidence)
#   2. Word intersection match (handles paraphrasing)
#   3. Fuzzy similarity match (last resort, lowest confidence)
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

def normalise_text(text: str) -> str:
    """
    Normalize a text string for consistent keyword matching.

    STEPS:
      1. Lowercase everything
      2. Remove special chars except word-chars, spaces, &, -, /
      3. Collapse multiple spaces to one
      4. Expand common abbreviations (govt → government, & → and)

    This ensures "Govt. Securities" and "Government Securities" both match.
    """
    text = str(text).lower().strip()
    text = re.sub(r"[^\w\s&\-/()]", " ", text)   # Remove non-word chars (keep & - /)
    text = re.sub(r"\s+", " ", text)               # Collapse whitespace

    # Expand abbreviations for better matching
    abbrev = {
        "govt"   : "government",
        " & "    : " and ",
        "adv"    : "advances",
        "inv"    : "investments",
        "a/c"    : "account",
        "p&l"    : "profit and loss",
        "fd"     : "fixed deposit",
        "od"     : "overdraft",
        "cc"     : "cash credit",
    }
    for short, long in abbrev.items():
        text = text.replace(short, long)

    return text.strip()


def match_risk_weight(line_item: str, amount: float, rw_table: pd.DataFrame) -> dict:
    """
    Match a balance sheet line item to a risk weight category.

    THREE-STRATEGY MATCHING (in order of priority):
      Strategy 1 — Exact Substring:  keyword appears as substring in line item
                   Confidence: 0.80 – 1.00 | Threshold: 0.75
      Strategy 2 — Word Intersection: count common content words (stop-words removed)
                   Confidence: Jaccard similarity | Threshold: 0.45
      Strategy 3 — Fuzzy Similarity:  character-level sequence similarity (SequenceMatcher)
                   Confidence: 0.00 – 1.00 | Threshold: 0.55

    SPECIAL CASE — "unrated" keyword:
      Checked FIRST because fuzzy matching might otherwise map "unrated corporate"
      to "rated A" (both contain "rated"). Bug fix inherited from v2.

    RETURNS: dict with matched_id, risk_weight_pct, rwa, confidence, match_type, category
    """
    norm = normalise_text(line_item)   # Normalize the input line item

    # ── SPECIAL CASE: "unrated" must be caught before any rating keyword ──────
    # "unrated" contains "rated" — without this check, fuzzy matching can
    # incorrectly map it to "rated A" or "rated AA" (false positive).
    if "unrated" in norm:
        rw_pct = 100.0
        return {
            "matched_id"       : "corporate_unrated",
            "risk_weight_pct"  : rw_pct,
            "rwa"              : amount * rw_pct / 100.0,
            "confidence"       : 0.95,
            "match_type"       : "exact_special",
            "category"         : "corporate",
        }

    # Initialise best-match trackers
    best_id   = None
    best_rw   = 100.0          # Default RW if nothing matches
    best_conf = 0.0
    best_type = "default"
    best_cat  = "unclassified"

    # ── STRATEGY 1: Exact Substring Match ─────────────────────────────────────
    # For each keyword in each RW category, check if it appears in the line item.
    # Longer keyword matches are scored higher (more specific = more confident).
    for _, cat_row in rw_table.iterrows():
        keywords = str(cat_row["keywords"]).split("|")   # Split pipe-separated keywords
        for kw in keywords:
            kw_norm = normalise_text(kw)
            if kw_norm and kw_norm in norm:
                # Score: ratio of keyword length to line-item length
                # A longer keyword match relative to total text = higher confidence
                score = len(kw_norm) / max(len(norm), 1)
                conf  = max(min(score * 1.5, 1.0), 0.80)   # Scale to [0.80, 1.00]
                if conf > best_conf:
                    best_id   = cat_row["asset_id"]
                    best_rw   = float(cat_row["risk_weight_pct"])
                    best_conf = conf
                    best_type = "exact"
                    best_cat  = str(cat_row["category"])

    if best_conf >= 0.75:   # Exact match is reliable above 0.75
        return _build_match_result(best_id, best_rw, amount, best_conf, best_type, best_cat)

    # ── STRATEGY 2: Word Intersection (Jaccard Similarity) ────────────────────
    # Remove common stop-words that don't carry meaning for classification.
    # Then compute how many content words overlap between line item and keyword.
    stop_words = {
        "the", "of", "and", "in", "on", "to", "for", "with", "a", "an",
        "by", "at", "as", "is", "are", "from", "its", "total", "other",
        "including", "net", "gross", "all", "such", "per", "under", "above",
    }
    norm_words = set(norm.split()) - stop_words   # Content words from line item

    for _, cat_row in rw_table.iterrows():
        keywords = str(cat_row["keywords"]).split("|")
        for kw in keywords:
            kw_words = set(normalise_text(kw).split()) - stop_words
            if not kw_words:
                continue   # Skip if keyword has no content words after stop-word removal
            overlap = norm_words & kw_words   # Intersection of word sets
            if overlap:
                # Jaccard similarity = |intersection| / |union|
                score = len(overlap) / len(norm_words | kw_words)
                if score > best_conf:
                    best_id   = cat_row["asset_id"]
                    best_rw   = float(cat_row["risk_weight_pct"])
                    best_conf = score
                    best_type = "word_intersection"
                    best_cat  = str(cat_row["category"])

    if best_conf >= 0.45:   # Word intersection is reliable above 0.45
        return _build_match_result(best_id, best_rw, amount, best_conf, best_type, best_cat)

    # ── STRATEGY 3: Fuzzy Sequence Similarity ─────────────────────────────────
    # SequenceMatcher computes character-level similarity ratio.
    # This is the "last resort" — lower confidence but better than nothing.
    for _, cat_row in rw_table.iterrows():
        keywords = str(cat_row["keywords"]).split("|")
        for kw in keywords:
            kw_norm = normalise_text(kw)
            score   = SequenceMatcher(None, norm, kw_norm).ratio()
            if score > best_conf:
                best_id   = cat_row["asset_id"]
                best_rw   = float(cat_row["risk_weight_pct"])
                best_conf = score
                best_type = "fuzzy"
                best_cat  = str(cat_row["category"])

    if best_conf >= 0.55:   # Fuzzy match accepted above 0.55
        return _build_match_result(best_id, best_rw, amount, best_conf, best_type, best_cat)

    # ── DEFAULT: No match found ────────────────────────────────────────────────
    # Conservative assumption: unclassified items get 100% RW
    return {
        "matched_id"      : "unclassified",
        "risk_weight_pct" : 100.0,
        "rwa"             : amount,   # RWA = amount × 100% = amount
        "confidence"      : 0.0,
        "match_type"      : "default_100pct",
        "category"        : "unclassified",
    }


def _build_match_result(matched_id, rw_pct, amount, conf, match_type, category) -> dict:
    """Helper to build the standardised match result dictionary."""
    return {
        "matched_id"      : matched_id,
        "risk_weight_pct" : rw_pct,
        "rwa"             : amount * rw_pct / 100.0,   # RWA = Exposure × RW%
        "confidence"      : round(conf, 3),
        "match_type"      : match_type,
        "category"        : category,
    }


def match_ccf(obs_item: str, amount: float, ccf_table: pd.DataFrame) -> dict:
    """
    Match an off-balance-sheet item to its Credit Conversion Factor (CCF).

    OBS FORMULA:
      Step 1: Credit Equivalent Amount = Notional Amount × CCF
      Step 2: RWA = Credit Equivalent × Counterparty Risk Weight %

    RETURNS: dict with matched_id, ccf, credit_equivalent, rwa, counterparty_rw
    """
    norm = normalise_text(obs_item)

    for _, row in ccf_table.iterrows():
        keywords = str(row["keywords"]).split("|")
        for kw in keywords:
            if normalise_text(kw) in norm:
                ccf              = float(row["ccf"])
                counterparty_rw  = float(row["counterparty_rw"])
                credit_equivalent = amount * ccf
                # RWA = credit equivalent amount × counterparty risk weight
                rwa              = credit_equivalent * (counterparty_rw / 100.0)
                return {
                    "matched_id"      : row["obs_id"],
                    "ccf"             : ccf,
                    "credit_equivalent": credit_equivalent,
                    "counterparty_rw" : counterparty_rw,
                    "rwa"             : rwa,
                }

    # Default: unclassified OBS → conservative 100% CCF and 100% RW
    return {
        "matched_id"       : "unclassified_obs",
        "ccf"              : 1.00,
        "credit_equivalent": amount,
        "counterparty_rw"  : 100.0,
        "rwa"              : amount,
    }


def match_capital_component(line_item: str) -> Optional[dict]:
    """
    Identify if a balance sheet equity/liability item is a regulatory capital component.

    Uses CAPITAL_KEYWORDS dict (defined in Section 2) to classify items into:
      - CET1 (add / deduct)
      - AT1 (add)
      - Tier 2 (add)

    RETURNS: dict {tier, action, component, confidence} or None if not capital
    """
    norm = normalise_text(line_item)

    for bucket_key, components in CAPITAL_KEYWORDS.items():
        # bucket_key format: "cet1_add", "cet1_deduct", "at1_add", "tier2_add"
        tier_part   = bucket_key.split("_")[0]    # e.g., "cet1", "at1", "tier2"
        action_part = "add" if "add" in bucket_key else "deduct"

        for comp_name, keywords in components.items():
            for kw in keywords:
                if kw.lower() in norm:
                    return {
                        "tier"      : tier_part,
                        "action"    : action_part,
                        "component" : comp_name,
                        "confidence": 0.90,
                    }

    return None   # Not a capital component


print("✅ [SECTION 5] Keyword matching engine loaded.")
print("   Three strategies: Exact → Word Intersection → Fuzzy")


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 6 : COMPUTE CAPITAL COMPONENTS
# Assembles CET1, AT1, Tier 1, Tier 2, and Total Capital from balance sheet
# ─────────────────────────────────────────────────────────────────────────────
# CAPITAL STRUCTURE OVERVIEW (Basel III — RBI Master Circular):
#
#   TIER 1 CAPITAL (Going-concern capital — absorbs losses while bank operates)
#   ├── CET1  (Common Equity Tier 1): Ordinary shares + retained earnings +
#   │         disclosed reserves - intangibles - losses - excess DTA
#   └── AT1   (Additional Tier 1): Perpetual debt instruments (PDI/AT1 bonds)
#              with loss-absorption triggers
#
#   TIER 2 CAPITAL (Gone-concern capital — absorbs losses in insolvency)
#   └── T2: Subordinated debt (≥5 yr maturity) + general provisions +
#           45% of revaluation reserve (max Tier 2 ≤ Tier 1)
#
#   TOTAL CAPITAL = Tier 1 + Tier 2
#   CRAR = Total Capital / Total RWA × 100
# ==============================================================================

def compute_capital(bs: dict, credit_rwa_total: float = 0.0) -> dict:
    """
    Compute the full capital hierarchy from balance sheet equity/liability data.

    PARAMETERS:
      bs              — Balance sheet dict (from load_balance_sheet)
      credit_rwa_total — Total credit RWA (needed for Std Provision Tier 2 cap)

    RETURNS: dict with keys:
      cet1_components, at1_components, tier2_components,
      CET1, AT1, TIER1, TIER2, TOTAL_CAPITAL, capital_df (DataFrame)
    """
    # ── Initialize capital buckets ─────────────────────────────────────────────
    cet1_add     = {}   # Items that ADD to CET1
    cet1_deduct  = {}   # Items DEDUCTED from CET1
    at1_add      = {}   # AT1 additions
    tier2_add    = {}   # Tier 2 additions

    # Track special items for later processing
    revaluation_reserve_total = 0.0   # Will split 55% (excluded) / 45% (Tier 2)
    dta_amount = 0.0                  # Will apply 10% CET1 threshold rule

    # ── Step 1: Scan equity section for capital components ────────────────────
    for _, row in bs["equity"].iterrows():
        item = row["line_item"]
        amt  = row["amount"]
        norm = normalise_text(item)

        # ── Special: Revaluation Reserve → split 55%/45% ──────────────────────
        # Per RBI Master Circular para 4.3.2(c):
        # Only 45% of revaluation reserve (with 55% haircut) is eligible for Tier 2.
        # Rationale: Revaluation gains are unrealized and volatile → heavy discount.
        if "revaluation" in norm and "reserve" in norm:
            revaluation_reserve_total = amt
            reval_eligible = amt * 0.45   # 45% goes to Tier 2
            # reval_excluded = amt * 0.55 → NOT counted anywhere in capital
            tier2_add["revaluation_reserve_45pct"] = reval_eligible
            continue   # Skip normal matching for this item

        # ── Special: Standard Asset Provision / General Provision → Tier 2 ──────
        # Per RBI Master Circular para 4.4.3:
        # Provision for standard assets is eligible for Tier 2 (capped at 1.25% of credit RWA)
        # This is different from specific provisions for NPAs (which reduce the exposure).
        if ("provision for standard" in norm or
            "standard asset provision" in norm or
            "floating provision" in norm):
            tier2_add["general_provisions"] = (
                tier2_add.get("general_provisions", 0.0) + amt
            )
            continue

        # ── Normal: Match to capital keyword table ─────────────────────────────
        match = match_capital_component(item)
        if match:
            bucket = f"{match['tier']}_{match['action']}"   # e.g., "cet1_add"
            if bucket == "cet1_add":
                cet1_add[match["component"]] = (
                    cet1_add.get(match["component"], 0.0) + amt
                )
            elif bucket == "cet1_deduct":
                cet1_deduct[match["component"]] = (
                    cet1_deduct.get(match["component"], 0.0) + abs(amt)
                    # Use abs() because deductions may appear as negative numbers
                )
            elif bucket == "at1_add":
                at1_add[match["component"]] = (
                    at1_add.get(match["component"], 0.0) + amt
                )
            elif bucket == "tier2_add":
                tier2_add[match["component"]] = (
                    tier2_add.get(match["component"], 0.0) + amt
                )

    # ── Step 2: Scan liabilities for AT1 and Tier 2 instruments ──────────────
    # Perpetual Debt Instruments (AT1) and Subordinated Debt (Tier 2) appear
    # in the liabilities section of the balance sheet
    for _, row in bs["liabilities"].iterrows():
        match = match_capital_component(row["line_item"])
        if match and match["tier"] in ("at1", "tier2"):
            bucket = f"{match['tier']}_add"
            if match["tier"] == "at1":
                at1_add[match["component"]] = (
                    at1_add.get(match["component"], 0.0) + row["amount"]
                )
            elif match["tier"] == "tier2":
                tier2_add[match["component"]] = (
                    tier2_add.get(match["component"], 0.0) + row["amount"]
                )

    # ── Step 3: Find DTA from assets section ──────────────────────────────────
    for _, row in bs["assets"].iterrows():
        if "deferred tax" in normalise_text(row["line_item"]):
            dta_amount = row["amount"]
            break   # Take the first match

    # ── Step 4: DTA Threshold Deduction Rule ──────────────────────────────────
    # Per RBI Master Circular para 5.5(iv):
    # DTAs that arise due to timing differences and depend on future profitability
    # must be deducted from CET1 to the extent they exceed 10% of gross CET1.
    # The "10% CET1 threshold" is calculated on CET1 BEFORE DTA deduction.
    cet1_gross = sum(cet1_add.values())   # CET1 before any deductions

    dta_threshold = cet1_gross * 0.10     # 10% of gross CET1
    dta_excess    = max(0.0, dta_amount - dta_threshold)   # Amount above threshold

    if dta_excess > 0:
        cet1_deduct["dta_excess_above_10pct_cet1"] = dta_excess
        # Note: DTA below threshold (dta_threshold amount) still gets 100% RW
        # (handled in the on-BS RWA calculation in Section 7)

    # ── Step 5: Compute CET1, AT1, Tier 1 ────────────────────────────────────
    CET1  = sum(cet1_add.values()) - sum(cet1_deduct.values())
    AT1   = sum(at1_add.values())
    TIER1 = CET1 + AT1

    # ── Step 6: Apply Standard Provision Cap (1.25% of Credit RWA) ───────────
    # Per RBI para 4.4.3: Provisions for standard (performing) assets
    # count as Tier 2 capital up to maximum 1.25% of credit risk RWA.
    # ASSUMPTION: credit_rwa_total is the combined on-BS + off-BS credit RWA.
    if "general_provisions" in tier2_add and credit_rwa_total > 0:
        std_prov_raw     = tier2_add["general_provisions"]
        std_prov_cap     = credit_rwa_total * 0.0125   # 1.25% cap
        std_prov_eligible = min(std_prov_raw, std_prov_cap)
        tier2_add["general_provisions"] = std_prov_eligible
        if std_prov_raw > std_prov_eligible:
            print(f"  ℹ️  Std Asset Provision: ₹{std_prov_raw:,.0f} Cr "
                  f"capped at 1.25% × ₹{credit_rwa_total:,.0f} = ₹{std_prov_eligible:,.0f} Cr")

    TIER2_raw = sum(tier2_add.values())

    # ── Step 7: Apply Tier 2 ≤ Tier 1 cap ────────────────────────────────────
    # Per RBI Master Circular para 4.1: Total Tier 2 cannot exceed Tier 1.
    TIER2       = min(TIER2_raw, TIER1)
    TOTAL_CAP   = TIER1 + TIER2

    # ── Step 8: Build capital DataFrame for reporting ─────────────────────────
    cap_rows = []
    for comp, amt in cet1_add.items():
        cap_rows.append({"Tier": "CET1", "Action": "Add",
                          "Component": comp, "Amount_Cr": amt, "Notes": ""})
    for comp, amt in cet1_deduct.items():
        cap_rows.append({"Tier": "CET1", "Action": "Deduct",
                          "Component": comp, "Amount_Cr": -amt, "Notes": ""})
    cap_rows.append({"Tier": "CET1", "Action": "Total",
                      "Component": "NET CET1", "Amount_Cr": CET1, "Notes": ""})

    for comp, amt in at1_add.items():
        cap_rows.append({"Tier": "AT1", "Action": "Add",
                          "Component": comp, "Amount_Cr": amt, "Notes": ""})
    cap_rows.append({"Tier": "AT1", "Action": "Total",
                      "Component": "NET AT1", "Amount_Cr": AT1, "Notes": ""})
    cap_rows.append({"Tier": "Tier1", "Action": "Total",
                      "Component": "TIER 1 = CET1 + AT1", "Amount_Cr": TIER1, "Notes": ""})

    for comp, amt in tier2_add.items():
        cap_rows.append({"Tier": "Tier2", "Action": "Add",
                          "Component": comp, "Amount_Cr": amt, "Notes": ""})
    if TIER2 < TIER2_raw:
        cap_rows.append({"Tier": "Tier2", "Action": "Cap",
                          "Component": "Tier2 capped at Tier1",
                          "Amount_Cr": TIER2, "Notes": "Tier2 ≤ Tier1 per RBI para 4.1"})
    cap_rows.append({"Tier": "Tier2", "Action": "Total",
                      "Component": "NET TIER 2", "Amount_Cr": TIER2, "Notes": ""})
    cap_rows.append({"Tier": "Total", "Action": "Total",
                      "Component": "TOTAL CAPITAL (T1+T2)",
                      "Amount_Cr": TOTAL_CAP, "Notes": ""})

    capital_df = pd.DataFrame(cap_rows)

    # ── Print capital summary ─────────────────────────────────────────────────
    if VERBOSE:
        print(f"\n{'='*65}")
        print(f"  CAPITAL COMPONENTS BREAKDOWN")
        print(f"{'='*65}")
        print(f"\n  ── CET1 Additions ──")
        for comp, amt in cet1_add.items():
            print(f"    (+) {comp:<40} ₹{amt:>12,.0f} Cr")
        print(f"  ── CET1 Deductions ──")
        for comp, amt in cet1_deduct.items():
            print(f"    (-) {comp:<40} ₹{amt:>12,.0f} Cr")
        if dta_amount > 0 and dta_excess == 0:
            print(f"    [DTA ₹{dta_amount:,.0f} Cr is within 10% CET1 threshold "
                  f"(₹{dta_threshold:,.0f} Cr) — no deduction]")
        print(f"  {'─'*58}")
        print(f"  CET1  = ₹{CET1:>15,.0f} Cr")

        print(f"\n  ── AT1 Additions ──")
        for comp, amt in at1_add.items():
            print(f"    (+) {comp:<40} ₹{amt:>12,.0f} Cr")
        if not at1_add:
            print(f"    (No AT1 instruments identified)")
        print(f"  AT1   = ₹{AT1:>15,.0f} Cr")
        print(f"  TIER1 = ₹{TIER1:>15,.0f} Cr")

        print(f"\n  ── Tier 2 Additions ──")
        for comp, amt in tier2_add.items():
            print(f"    (+) {comp:<40} ₹{amt:>12,.0f} Cr")
        if revaluation_reserve_total > 0:
            excl = revaluation_reserve_total * 0.55
            print(f"    [Reval Reserve: ₹{revaluation_reserve_total:,.0f} Cr | "
                  f"55% excluded = ₹{excl:,.0f} | 45% in T2 = ₹{revaluation_reserve_total*0.45:,.0f}]")
        print(f"  TIER2 = ₹{TIER2:>15,.0f} Cr")
        print(f"  TOTAL CAPITAL = ₹{TOTAL_CAP:>12,.0f} Cr")

    return {
        "cet1_add"       : cet1_add,
        "cet1_deduct"    : cet1_deduct,
        "at1_add"        : at1_add,
        "tier2_add"      : tier2_add,
        "CET1"           : CET1,
        "AT1"            : AT1,
        "TIER1"          : TIER1,
        "TIER2"          : TIER2,
        "TOTAL_CAPITAL"  : TOTAL_CAP,
        "capital_df"     : capital_df,
        "dta_amount"     : dta_amount,
        "dta_threshold"  : dta_threshold,
        "dta_excess"     : dta_excess,
        "revaluation_total": revaluation_reserve_total,
    }


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 7 : CREDIT RISK RWA — ON-BALANCE SHEET
# Apply risk weights to each asset on the balance sheet
# ─────────────────────────────────────────────────────────────────────────────
# FORMULA: RWA_i = Exposure_i × Risk_Weight_i / 100
# Total On-BS Credit RWA = Σ(RWA_i) for all assets
# ==============================================================================

def compute_on_bs_rwa(bs_assets: pd.DataFrame, rw_table: pd.DataFrame) -> Tuple[pd.DataFrame, float]:
    """
    Compute credit RWA for all on-balance-sheet assets.

    METHODOLOGY:
      - Standardized Approach (SA): each asset mapped to a risk weight
        based on asset class (not borrower's specific rating, unless explicitly
        labelled in the balance sheet — e.g., "Corporate Loans Rated AA")
      - ASSUMPTION A2: SA used throughout (not IRB)
      - ASSUMPTION A3: No collateral or CRM benefit applied

    RETURNS:
      (df_results, total_on_bs_rwa)
      df_results has one row per balance sheet asset with all intermediate values
    """
    results = []   # Will hold one dict per asset

    for _, row in bs_assets.iterrows():
        item   = str(row["line_item"])
        amount = float(row["amount"])

        # Skip items with zero or negligible amounts (below ₹1 Cr)
        if abs(amount) < 1.0:
            continue

        # Match the line item to a risk weight category
        m = match_risk_weight(item, amount, rw_table)

        results.append({
            "Line_Item"         : item,
            "Gross_Amount_Cr"   : amount,        # Original balance sheet amount
            "Matched_Category"  : m["matched_id"],
            "Risk_Weight_Pct"   : m["risk_weight_pct"],
            "RWA_Cr"            : m["rwa"],       # = Amount × RW%
            "Category"          : m["category"],
            "Match_Type"        : m["match_type"],
            "Confidence"        : m["confidence"],
            "Notes"             : (
                "⚠️ Low confidence — review" if m["confidence"] < 0.60 else ""
            ),
        })

    df = pd.DataFrame(results)
    total_rwa = df["RWA_Cr"].sum() if len(df) > 0 else 0.0

    if VERBOSE:
        print(f"\n{'='*65}")
        print(f"  ON-BALANCE SHEET CREDIT RISK RWA")
        print(f"{'='*65}")
        display(df[["Line_Item", "Gross_Amount_Cr", "Risk_Weight_Pct",
                     "RWA_Cr", "Matched_Category", "Confidence"]])
        print(f"\n  Total On-BS Assets: ₹{df['Gross_Amount_Cr'].sum():,.0f} Cr")
        print(f"  Total On-BS RWA:    ₹{total_rwa:,.0f} Cr")

        # Risk weight distribution
        rw_dist = df.groupby("Risk_Weight_Pct")["Gross_Amount_Cr"].sum()
        print(f"\n  Asset Distribution by Risk Weight:")
        for rw, amt in rw_dist.items():
            pct_of_total = amt / df["Gross_Amount_Cr"].sum() * 100
            print(f"    RW {rw:>5.0f}%: ₹{amt:>12,.0f} Cr ({pct_of_total:>5.1f}% of total assets)")

    return df, total_rwa


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 8 : CREDIT RISK RWA — OFF-BALANCE SHEET
# Apply CCF → Credit Equivalent → RWA for contingent liabilities
# ─────────────────────────────────────────────────────────────────────────────
# FORMULA (2 steps):
#   Step 1: Credit_Equivalent = Notional_OBS_Amount × CCF
#   Step 2: RWA = Credit_Equivalent × Counterparty_Risk_Weight / 100
# Source: RBI Master Circular Basel III — Section 8 (OBS Exposures)
# ==============================================================================

def compute_off_bs_rwa(bs_obs: pd.DataFrame, ccf_table: pd.DataFrame) -> Tuple[pd.DataFrame, float]:
    """
    Compute credit RWA for off-balance-sheet (contingent) exposures.

    KEY CONCEPTS:
      Contingent liabilities like guarantees and LCs are not on the balance sheet
      because they MIGHT not crystallize. CCF adjusts for this probability:
      - Bank Guarantee (CCF=1.00): HIGH probability of crystallizing → 100% converted
      - Trade LC (CCF=0.20): LOW probability (self-liquidating) → only 20% converted
      - Forward FX (CCF=0.10): Very LOW probability → 10% converted

    ASSUMPTION A5: After CCF, uniform 100% counterparty RW unless table specifies otherwise.
    """
    results = []

    for _, row in bs_obs.iterrows():
        item   = str(row["line_item"])
        amount = float(row["amount"])

        if abs(amount) < 1.0:
            continue

        # Match to CCF table
        m = match_ccf(item, amount, ccf_table)

        results.append({
            "Line_Item"           : item,
            "Notional_Amount_Cr"  : amount,
            "CCF"                 : m["ccf"],
            "Credit_Equivalent_Cr": m["credit_equivalent"],  # = Notional × CCF
            "Counterparty_RW_Pct" : m["counterparty_rw"],
            "RWA_Cr"              : m["rwa"],                 # = Credit Equiv × RW%
            "Matched_OBS_Category": m["matched_id"],
        })

    df = pd.DataFrame(results)
    total_rwa = df["RWA_Cr"].sum() if len(df) > 0 else 0.0
    credit_equiv_total = df["Credit_Equivalent_Cr"].sum() if len(df) > 0 else 0.0

    if VERBOSE and len(df) > 0:
        print(f"\n{'='*65}")
        print(f"  OFF-BALANCE SHEET CREDIT RISK RWA")
        print(f"{'='*65}")
        display(df)
        print(f"\n  Total Notional OBS:       ₹{df['Notional_Amount_Cr'].sum():,.0f} Cr")
        print(f"  Total Credit Equivalent:  ₹{credit_equiv_total:,.0f} Cr")
        print(f"  Total Off-BS RWA:         ₹{total_rwa:,.0f} Cr")

    return df, total_rwa


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 9 : MARKET RISK RWA
# Estimate market risk capital charge for the trading book
# ─────────────────────────────────────────────────────────────────────────────
# WHAT IS MARKET RISK?
# Risk of loss from movements in market prices — interest rates, FX rates,
# equity prices. Affects the TRADING BOOK (held-for-trading securities).
#
# RBI APPROACH FOR INDIAN BANKS:
# Banks use Standardized Duration Approach (SDA) from RBI guidelines.
# SDA assigns "price sensitivity" charges based on interest rate sensitivity
# zones and coupon rates.
#
# OUR APPROXIMATION (ASSUMPTION A4):
# We use 2% capital charge on total investment book as an approximation.
# Indian banks hold ~60-70% in G-Secs (low duration risk because they use
# held-to-maturity classification). Actual SDA charge is typically 1-3% of book.
# REPLACE THIS with the bank's actual Pillar 3 market risk capital disclosure.
# ==============================================================================

def compute_market_risk_rwa(bs_assets: pd.DataFrame,
                             min_crar_pct: float = 9.0) -> Tuple[float, float]:
    """
    Estimate market risk RWA using 2% capital charge on investment book.

    STEPS:
      1. Sum all investment-related assets (securities, bonds, T-bills, etc.)
      2. Apply 2% capital charge estimate
      3. Back-calculate RWA: RWA = Capital_Charge / (CRAR_min / 100)
         [Because: Capital = RWA × CRAR% → RWA = Capital / CRAR%]

    PARAMETERS:
      bs_assets     — Assets DataFrame
      min_crar_pct  — RBI minimum CRAR (default 9%; used to back-calculate RWA)

    RETURNS: (market_risk_capital, market_risk_rwa)

    IMPORTANT: Replace MARKET_RISK_CAPITAL with actual SDA output for precise results.
    Source of 2% estimate: Survey of Indian bank Pillar 3 disclosures (FY24-25)
    showing market risk capital typically 1.5-3.5% of investment book value.
    """
    # Keywords that identify investment/trading book items
    inv_keywords = [
        "investment", "securit", "bond", "debenture", "treasury",
        "t-bill", "share", "mutual", "hft", "afs", "htf", "trading",
        "government securities", "approved securities", "non-slr",
    ]

    # Sum all investment-like assets
    inv_total = 0.0
    for _, row in bs_assets.iterrows():
        item_lower = str(row["line_item"]).lower()
        if any(kw in item_lower for kw in inv_keywords):
            inv_total += float(row["amount"])

    # Market risk capital charge: 2% of investment book (ASSUMPTION A4)
    market_risk_capital = inv_total * 0.02

    # Back-calculate RWA from capital charge:
    # Capital_Charge = RWA × (CRAR_min / 100)
    # → RWA = Capital_Charge / (CRAR_min / 100)
    market_risk_rwa = market_risk_capital / (min_crar_pct / 100.0) if min_crar_pct > 0 else 0.0

    if VERBOSE:
        print(f"\n{'='*65}")
        print(f"  MARKET RISK RWA (Estimated)")
        print(f"{'='*65}")
        print(f"  Investment Book Total:     ₹{inv_total:>12,.0f} Cr")
        print(f"  Capital Charge (2% est.):  ₹{market_risk_capital:>12,.0f} Cr")
        print(f"  Market Risk RWA:           ₹{market_risk_rwa:>12,.0f} Cr")
        print(f"  ⚠️  ASSUMPTION A4: 2% estimate. Replace with actual SDA capital charge")
        print(f"      from bank's Pillar 3 Market Discipline Disclosures.")

    return market_risk_capital, market_risk_rwa


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 10 : OPERATIONAL RISK RWA — Basic Indicator Approach (BIA)
# ─────────────────────────────────────────────────────────────────────────────
# WHAT IS OPERATIONAL RISK?
# Risk of loss from inadequate internal processes, people, systems, or external
# events (fraud, system failures, legal risk). Example: the 2016 PNB-Nirav Modi
# scandal was an operational risk event.
#
# BASIC INDICATOR APPROACH (BIA) — simplest method:
#   Op_Risk_Capital = α × Average_Gross_Income (3-year positive GI years)
#   where α = 15% (fixed by Basel III / RBI)
#   Op_Risk_RWA = Op_Risk_Capital / (min_CRAR / 100)
#
# GROSS INCOME DEFINITION (RBI):
#   = Net Interest Income (NII) + Net Non-Interest Income
#   = (Interest Earned - Interest Expended) + (Other Income - Operating Expenses on non-interest)
#   Simplified: = (Interest Earned - Interest Expended) + Other Income [no double-counting]
#
# ASSUMPTION A5: Using single year (not 3-year average).
# ASSUMPTION A12: Interest Expended estimated if not in CSV.
# ==============================================================================

def compute_op_risk_rwa(bs_income: pd.DataFrame,
                         bs_liabilities: pd.DataFrame,
                         min_crar_pct: float = 9.0,
                         bia_alpha: float = 0.15,
                         gross_income_yr_m1: float = 0.0,
                         gross_income_yr_m2: float = 0.0) -> Tuple[float, float, dict]:
    """
    Compute operational risk RWA using Basic Indicator Approach (BIA).

    PROCESS:
      1. Classify income statement items into: interest_earned, interest_expended, other_income
      2. Compute Gross Income = (Interest Earned - Interest Expended) + Other Income
      3. If 3-year data provided: use average of up to 3 years (exclude negative GI years)
      4. Op Risk Capital = 15% × Average Gross Income
      5. Op Risk RWA = Op Risk Capital / (min_CRAR%)

    PARAMETERS:
      bs_income         — Income statement DataFrame
      bs_liabilities    — Liabilities DataFrame (for estimating interest expended)
      min_crar_pct      — RBI min CRAR (9%) for back-calculating RWA
      bia_alpha         — BIA factor (15%, fixed by Basel III)
      gross_income_yr_m1— Previous year GI (0 = not provided)
      gross_income_yr_m2— Two-years-ago GI (0 = not provided)

    RETURNS: (op_risk_capital, op_risk_rwa, breakdown_dict)
    """
    # ── Classify P&L items ─────────────────────────────────────────────────────
    # Interest earned keywords (schedule 13 of Indian bank P&L)
    ie_kws = ["interest on advances", "interest/discount", "income on investment",
              "interest on balances", "interest on rbi", "other interest income",
              "interest earned", "interest income", "interest on loans",
              "interest on government securities", "interest on investments",
              "discount on bills"]

    # Interest expended keywords (schedule 15 of Indian bank P&L)
    ix_kws = ["interest on deposit", "interest expended", "interest on reserve bank",
              "interest on rbi borrowing", "interest on borrowing", "interest paid",
              "other interest expended", "interest on bonds and debentures",
              "interest on refinance", "finance cost"]

    # Other income keywords (schedule 14 of Indian bank P&L)
    oi_kws = ["commission", "exchange", "brokerage", "profit on sale",
              "profit on revaluation", "profit on exchange", "dividend",
              "miscellaneous income", "profit/loss on", "profit on",
              "fee income", "processing fee", "other income", "service charges",
              "rental income", "recovery of written off accounts"]

    interest_earned    = 0.0
    interest_expended  = 0.0
    other_income       = 0.0

    for _, row in bs_income.iterrows():
        norm  = normalise_text(row["line_item"])
        amt   = float(row["amount"])
        matched = False

        # Interest Expended: CHECK FIRST (some items overlap with earned keywords)
        for kw in ix_kws:
            if kw in norm:
                interest_expended += amt
                matched = True
                break
        if matched:
            continue

        # Interest Earned
        for kw in ie_kws:
            if kw in norm:
                interest_earned += amt
                matched = True
                break
        if matched:
            continue

        # Other Income
        for kw in oi_kws:
            if kw in norm:
                other_income += amt
                break

    # ── Estimate Interest Expended if not found in CSV ─────────────────────────
    # ASSUMPTION A12: Use deposit cost ratio if interest expended not in income CSV
    if interest_expended < 1.0 and interest_earned > 0:
        total_deposits  = 0.0
        total_borrowings = 0.0
        for _, row in bs_liabilities.iterrows():
            norm = normalise_text(row["line_item"])
            if "deposit" in norm:
                total_deposits   += float(row["amount"])
            elif "borrowing" in norm or "rbi" in norm or "bond" in norm:
                total_borrowings += float(row["amount"])

        # FY2024-25 approximate costs:
        # PSU banks: ~4.8% deposit cost, ~6.5% borrowing cost
        # Private banks: ~5.5% deposit cost, ~7.0% borrowing cost
        est_deposit_cost   = total_deposits   * 0.048
        est_borrowing_cost = total_borrowings * 0.065
        interest_expended  = est_deposit_cost + est_borrowing_cost

        print(f"  ⚠️  ASSUMPTION A12: Interest Expended not in income CSV.")
        print(f"      Estimated from deposits ₹{total_deposits:,.0f}×4.8% + "
              f"borrowings ₹{total_borrowings:,.0f}×6.5%")
        print(f"      Estimated Interest Expended = ₹{interest_expended:,.0f} Cr")

    # ── Compute Gross Income ───────────────────────────────────────────────────
    # NII = Net Interest Income = Interest Earned - Interest Expended
    # Gross Income (BIA) = NII + Net Non-Interest Income ≈ NII + Other Income
    nii          = interest_earned - interest_expended
    gross_income = nii + other_income   # Current year gross income

    # ── 3-Year Average (if prior years provided) ───────────────────────────────
    # Basel III requires average of 3 years, excluding years with negative GI
    # ASSUMPTION A5: Only current year used if prior years not provided (= 0)
    gi_years = [gross_income]
    if gross_income_yr_m1 > 0:
        gi_years.append(gross_income_yr_m1)
    if gross_income_yr_m2 > 0:
        gi_years.append(gross_income_yr_m2)

    # Filter out negative GI years (Basel III requirement)
    positive_gi_years = [gi for gi in gi_years if gi > 0]
    avg_gross_income  = (sum(positive_gi_years) / len(positive_gi_years)
                         if positive_gi_years else 0.0)

    # ── Compute Op Risk Capital and RWA ───────────────────────────────────────
    op_risk_capital = bia_alpha * avg_gross_income   # 15% × Avg GI
    op_risk_rwa     = (op_risk_capital / (min_crar_pct / 100.0)
                       if min_crar_pct > 0 else 0.0)

    breakdown = {
        "interest_earned_cr"   : interest_earned,
        "interest_expended_cr" : interest_expended,
        "nii_cr"               : nii,
        "other_income_cr"      : other_income,
        "gross_income_cr"      : gross_income,
        "gi_years_used"        : len(positive_gi_years),
        "avg_gross_income_cr"  : avg_gross_income,
        "bia_alpha"            : bia_alpha,
        "op_risk_capital_cr"   : op_risk_capital,
        "op_risk_rwa_cr"       : op_risk_rwa,
    }

    if VERBOSE:
        print(f"\n{'='*65}")
        print(f"  OPERATIONAL RISK RWA — Basic Indicator Approach (BIA)")
        print(f"{'='*65}")
        print(f"  Interest Earned:      ₹{interest_earned:>12,.0f} Cr")
        print(f"  Interest Expended:    ₹{interest_expended:>12,.0f} Cr")
        print(f"  NII:                  ₹{nii:>12,.0f} Cr")
        print(f"  Other Income:         ₹{other_income:>12,.0f} Cr")
        print(f"  Gross Income (curr):  ₹{gross_income:>12,.0f} Cr")
        if len(gi_years) > 1:
            print(f"  Years averaged:       {len(positive_gi_years)} "
                  f"(GI years: {[f'₹{g:,.0f}' for g in gi_years]})")
        print(f"  Avg Gross Income:     ₹{avg_gross_income:>12,.0f} Cr")
        print(f"  BIA Alpha:            {bia_alpha*100:.0f}%")
        print(f"  Op Risk Capital:      ₹{op_risk_capital:>12,.0f} Cr")
        print(f"  Op Risk RWA:          ₹{op_risk_rwa:>12,.0f} Cr")
        if len(positive_gi_years) < 3:
            print(f"  ⚠️  ASSUMPTION A5: Used {len(positive_gi_years)} year(s) instead of 3.")
            print(f"      Provide GROSS_INCOME_YR_MINUS1 and GROSS_INCOME_YR_MINUS2 for full compliance.")

    return op_risk_capital, op_risk_rwa, breakdown


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 11 : TOTAL RWA AND CAPITAL RATIOS
# ─────────────────────────────────────────────────────────────────────────────
# FRAMEWORK:
#   Total RWA = Credit Risk RWA + Market Risk RWA + Operational Risk RWA
#   Capital ratios use the same denominator (Total RWA) but different numerators:
#     CET1 Ratio  = CET1 / Total RWA × 100
#     Tier 1 Ratio = Tier 1 / Total RWA × 100
#     CRAR        = Total Capital / Total RWA × 100
#     Leverage    = Tier 1 / Total Exposure × 100
#       where Total Exposure = All on-BS assets + Credit Equivalents of OBS items
# ==============================================================================

def compute_ratios(capital: dict,
                   on_bs_rwa: float,
                   off_bs_rwa: float,
                   market_rwa: float,
                   op_rwa: float,
                   bs: dict,
                   df_obs: pd.DataFrame,
                   bank_name: str) -> Tuple[pd.DataFrame, dict]:
    """
    Compute all Basel III capital ratios and return results.

    RATIOS COMPUTED:
      1. CET1 Ratio = CET1 / Total RWA
      2. Tier 1 Ratio = Tier 1 / Total RWA
      3. CRAR (Capital Adequacy Ratio) = Total Capital / Total RWA
      4. Leverage Ratio = Tier 1 / Total Exposure (on-BS + OBS credit equiv)

    PARAMETERS:
      capital    — Output of compute_capital()
      on_bs_rwa  — From compute_on_bs_rwa()
      off_bs_rwa — From compute_off_bs_rwa()
      market_rwa — From compute_market_risk_rwa()
      op_rwa     — From compute_op_risk_rwa()
      bs         — Balance sheet dict
      df_obs     — OBS results DataFrame
      bank_name  — For D-SIB surcharge lookup

    RETURNS: (ratios_df, summary_dict)
    """
    # ── Total RWA (denominator for capital ratios) ─────────────────────────────
    credit_rwa_total = on_bs_rwa + off_bs_rwa
    total_rwa        = credit_rwa_total + market_rwa + op_rwa

    CET1  = capital["CET1"]
    TIER1 = capital["TIER1"]
    TIER2 = capital["TIER2"]
    TOTAL = capital["TOTAL_CAPITAL"]

    # ── Capital Ratios ─────────────────────────────────────────────────────────
    # Guard against division by zero (in case balance sheet is empty)
    cet1_ratio  = (CET1  / total_rwa * 100) if total_rwa > 0 else 0.0
    tier1_ratio = (TIER1 / total_rwa * 100) if total_rwa > 0 else 0.0
    crar        = (TOTAL / total_rwa * 100) if total_rwa > 0 else 0.0

    # ── Leverage Ratio ─────────────────────────────────────────────────────────
    # Total Exposure = On-BS assets + Credit Equivalent of OBS
    # Source: RBI Master Direction on Leverage Ratio (DBR 2019)
    total_on_bs_exposure = bs["assets"]["amount"].sum()
    obs_credit_equiv     = (df_obs["Credit_Equivalent_Cr"].sum()
                            if "Credit_Equivalent_Cr" in df_obs.columns else 0.0)
    total_exposure       = total_on_bs_exposure + obs_credit_equiv
    leverage_ratio       = (TIER1 / total_exposure * 100) if total_exposure > 0 else 0.0

    # ── D-SIB Surcharge ────────────────────────────────────────────────────────
    dsib_surcharge = DSIB_SURCHARGES.get(bank_name, 0.0)
    is_dsib        = dsib_surcharge > 0

    # D-SIB minimum = Basel III with CCB + D-SIB surcharge (ALL applied to CET1 and CRAR)
    cet1_min_applicable  = RBI_MINIMUMS["cet1_with_ccb_pct"]  + dsib_surcharge
    tier1_min_applicable = RBI_MINIMUMS["tier1_with_ccb_pct"] + dsib_surcharge
    crar_min_applicable  = RBI_MINIMUMS["crar_with_ccb_pct"]  + dsib_surcharge
    lev_min_applicable   = (RBI_MINIMUMS["leverage_dsib_pct"] if is_dsib
                            else RBI_MINIMUMS["leverage_other_pct"])

    # ── Print Results ──────────────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print(f"  BASEL III RESULTS — {bank_name}")
    print(f"  Reporting Date: {bs['reporting_date']}")
    print(f"{'='*70}")

    print(f"\n  ── Risk-Weighted Assets (RWA) ──")
    print(f"  Credit Risk (On-Balance Sheet)   ₹{on_bs_rwa:>14,.0f} Cr")
    print(f"  Credit Risk (Off-Balance Sheet)  ₹{off_bs_rwa:>14,.0f} Cr")
    print(f"  {'─'*50}")
    print(f"  Total Credit Risk RWA            ₹{credit_rwa_total:>14,.0f} Cr")
    print(f"  Market Risk RWA (Estimated)      ₹{market_rwa:>14,.0f} Cr")
    print(f"  Operational Risk RWA (BIA)       ₹{op_rwa:>14,.0f} Cr")
    print(f"  {'─'*50}")
    print(f"  TOTAL RWA                        ₹{total_rwa:>14,.0f} Cr")

    print(f"\n  ── Capital ──")
    print(f"  CET1 (Common Equity Tier 1)      ₹{CET1:>14,.0f} Cr")
    print(f"  AT1 (Additional Tier 1)          ₹{capital['AT1']:>14,.0f} Cr")
    print(f"  Tier 1 = CET1 + AT1              ₹{TIER1:>14,.0f} Cr")
    print(f"  Tier 2                           ₹{TIER2:>14,.0f} Cr")
    print(f"  TOTAL CAPITAL                    ₹{TOTAL:>14,.0f} Cr")

    print(f"\n  ── Ratios vs RBI Minimums {'(incl. D-SIB surcharge)' if is_dsib else ''} ──")
    fmt = "  {:<28} {:>8.2f}%   Min: {:>6.2f}%   {}"

    def status(val, mn):
        return "✅ PASS" if val >= mn else "❌ FAIL"

    print(fmt.format("CET1 Ratio", cet1_ratio, cet1_min_applicable,
                     status(cet1_ratio, cet1_min_applicable)))
    print(fmt.format("Tier 1 Ratio", tier1_ratio, tier1_min_applicable,
                     status(tier1_ratio, tier1_min_applicable)))
    print(fmt.format("CRAR (Capital Adequacy)", crar, crar_min_applicable,
                     status(crar, crar_min_applicable)))
    print(fmt.format("Leverage Ratio", leverage_ratio, lev_min_applicable,
                     status(leverage_ratio, lev_min_applicable)))

    if is_dsib:
        print(f"\n  D-SIB Surcharge: {dsib_surcharge:.2f}% included in minimums above")

    # ── RWA Composition (%) ────────────────────────────────────────────────────
    print(f"\n  ── RWA Composition ──")
    print(f"  Credit Risk:  {credit_rwa_total/total_rwa*100:>6.1f}%")
    print(f"  Market Risk:  {market_rwa/total_rwa*100:>6.1f}%")
    print(f"  Op Risk:      {op_rwa/total_rwa*100:>6.1f}%")

    # Build ratios DataFrame
    ratios_data = [
        ("CET1 Ratio",              cet1_ratio,    cet1_min_applicable,  status(cet1_ratio, cet1_min_applicable)),
        ("Tier 1 Ratio",            tier1_ratio,   tier1_min_applicable, status(tier1_ratio, tier1_min_applicable)),
        ("CRAR (Capital Adequacy)", crar,           crar_min_applicable,  status(crar, crar_min_applicable)),
        ("Leverage Ratio",          leverage_ratio, lev_min_applicable,   status(leverage_ratio, lev_min_applicable)),
    ]
    ratios_df = pd.DataFrame(ratios_data,
                              columns=["Ratio_Name", "Computed_Pct",
                                       "RBI_Minimum_Pct", "Pass_Fail"])

    # Return summary dictionary
    summary = {
        "bank_name"             : bank_name,
        "reporting_date"        : bs["reporting_date"],
        "on_bs_rwa_cr"          : on_bs_rwa,
        "off_bs_rwa_cr"         : off_bs_rwa,
        "credit_rwa_total_cr"   : credit_rwa_total,
        "market_rwa_cr"         : market_rwa,
        "op_rwa_cr"             : op_rwa,
        "total_rwa_cr"          : total_rwa,
        "CET1_cr"               : CET1,
        "AT1_cr"                : capital["AT1"],
        "TIER1_cr"              : TIER1,
        "TIER2_cr"              : TIER2,
        "TOTAL_CAPITAL_cr"      : TOTAL,
        "cet1_ratio_pct"        : cet1_ratio,
        "tier1_ratio_pct"       : tier1_ratio,
        "crar_pct"              : crar,
        "leverage_ratio_pct"    : leverage_ratio,
        "cet1_min_pct"          : cet1_min_applicable,
        "tier1_min_pct"         : tier1_min_applicable,
        "crar_min_pct"          : crar_min_applicable,
        "lev_min_pct"           : lev_min_applicable,
        "dsib_surcharge_pct"    : dsib_surcharge,
        "total_exposure_cr"     : total_exposure,
        "cet1_pass"             : cet1_ratio  >= cet1_min_applicable,
        "tier1_pass"            : tier1_ratio >= tier1_min_applicable,
        "crar_pass"             : crar        >= crar_min_applicable,
        "leverage_pass"         : leverage_ratio >= lev_min_applicable,
        "overall_compliant"     : (cet1_ratio  >= cet1_min_applicable and
                                   tier1_ratio >= tier1_min_applicable and
                                   crar        >= crar_min_applicable  and
                                   leverage_ratio >= lev_min_applicable),
    }

    return ratios_df, summary


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 12 : RBI COMPLIANCE CHECK
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

def check_compliance(summary: dict) -> pd.DataFrame:
    """
    Generate a detailed compliance report comparing computed ratios vs RBI minimums.

    CONSEQUENCE OF BREACH (per RBI guidelines):
      CET1 < 5.5%  → Supervisory action + PCA (Prompt Corrective Action) trigger
      CET1 < CCB   → Dividend/bonus restrictions based on conservation buffer buffer
      CRAR < 9%    → Mandatory capital restoration plan required
      Leverage < min → Corrective actions; risk of PCA
    """
    checks = [
        {
            "Requirement"       : "Minimum CET1 Ratio",
            "Prescribed_By"     : "RBI Master Circular Basel III Para 3.1(i)",
            "Minimum_Pct"       : RBI_MINIMUMS["min_cet1_pct"],
            "Computed_Pct"      : summary["cet1_ratio_pct"],
            "Buffer_Pct"        : summary["cet1_ratio_pct"] - RBI_MINIMUMS["min_cet1_pct"],
            "Status"            : "PASS" if summary["cet1_ratio_pct"] >= RBI_MINIMUMS["min_cet1_pct"] else "FAIL",
            "Consequence_If_Fail": "RBI supervisory action; possible Prompt Corrective Action (PCA)",
        },
        {
            "Requirement"       : "CET1 + Capital Conservation Buffer",
            "Prescribed_By"     : "RBI Master Circular Basel III Para 15.1",
            "Minimum_Pct"       : RBI_MINIMUMS["cet1_with_ccb_pct"],
            "Computed_Pct"      : summary["cet1_ratio_pct"],
            "Buffer_Pct"        : summary["cet1_ratio_pct"] - RBI_MINIMUMS["cet1_with_ccb_pct"],
            "Status"            : "PASS" if summary["cet1_ratio_pct"] >= RBI_MINIMUMS["cet1_with_ccb_pct"] else "FAIL",
            "Consequence_If_Fail": "Restrictions on dividend, share buyback, discretionary bonus payments",
        },
        {
            "Requirement"       : "CET1 + CCB + D-SIB Surcharge",
            "Prescribed_By"     : "RBI D-SIB Framework 2022",
            "Minimum_Pct"       : summary["cet1_min_pct"],
            "Computed_Pct"      : summary["cet1_ratio_pct"],
            "Buffer_Pct"        : summary["cet1_ratio_pct"] - summary["cet1_min_pct"],
            "Status"            : "PASS" if summary["cet1_pass"] else "FAIL",
            "Consequence_If_Fail": "D-SIB must replenish surcharge within 12 months or face restrictions",
        },
        {
            "Requirement"       : "Minimum Tier 1 Ratio",
            "Prescribed_By"     : "RBI Master Circular Basel III Para 3.1(ii)",
            "Minimum_Pct"       : RBI_MINIMUMS["min_tier1_pct"],
            "Computed_Pct"      : summary["tier1_ratio_pct"],
            "Buffer_Pct"        : summary["tier1_ratio_pct"] - RBI_MINIMUMS["min_tier1_pct"],
            "Status"            : "PASS" if summary["tier1_ratio_pct"] >= RBI_MINIMUMS["min_tier1_pct"] else "FAIL",
            "Consequence_If_Fail": "RBI supervisory action; PCA if Tier 1 falls below 8%",
        },
        {
            "Requirement"       : "Tier 1 + CCB + D-SIB Surcharge",
            "Prescribed_By"     : "RBI Master Circular Basel III + D-SIB Framework",
            "Minimum_Pct"       : summary["tier1_min_pct"],
            "Computed_Pct"      : summary["tier1_ratio_pct"],
            "Buffer_Pct"        : summary["tier1_ratio_pct"] - summary["tier1_min_pct"],
            "Status"            : "PASS" if summary["tier1_pass"] else "FAIL",
            "Consequence_If_Fail": "Capital restoration plan required; D-SIB surcharge replenishment",
        },
        {
            "Requirement"       : "Minimum CRAR",
            "Prescribed_By"     : "RBI Master Circular Basel III Para 3.1(iii)",
            "Minimum_Pct"       : RBI_MINIMUMS["min_crar_pct"],
            "Computed_Pct"      : summary["crar_pct"],
            "Buffer_Pct"        : summary["crar_pct"] - RBI_MINIMUMS["min_crar_pct"],
            "Status"            : "PASS" if summary["crar_pct"] >= RBI_MINIMUMS["min_crar_pct"] else "FAIL",
            "Consequence_If_Fail": "Mandatory capital restoration plan; PCA if CRAR falls below 9%",
        },
        {
            "Requirement"       : "CRAR + CCB + D-SIB Surcharge",
            "Prescribed_By"     : "RBI Master Circular Basel III + D-SIB Framework",
            "Minimum_Pct"       : summary["crar_min_pct"],
            "Computed_Pct"      : summary["crar_pct"],
            "Buffer_Pct"        : summary["crar_pct"] - summary["crar_min_pct"],
            "Status"            : "PASS" if summary["crar_pass"] else "FAIL",
            "Consequence_If_Fail": "Capital raising required; dividend restrictions",
        },
        {
            "Requirement"       : "Leverage Ratio",
            "Prescribed_By"     : "RBI Master Direction on Leverage Ratio (DBR 2019)",
            "Minimum_Pct"       : summary["lev_min_pct"],
            "Computed_Pct"      : summary["leverage_ratio_pct"],
            "Buffer_Pct"        : summary["leverage_ratio_pct"] - summary["lev_min_pct"],
            "Status"            : "PASS" if summary["leverage_pass"] else "FAIL",
            "Consequence_If_Fail": "RBI corrective action; possible risk to funding and operations",
        },
    ]

    df = pd.DataFrame(checks)

    # ── Print compliance table ─────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print(f"  RBI COMPLIANCE CHECK — {summary['bank_name']}")
    print(f"{'='*70}")
    for _, row in df.iterrows():
        icon = "✅" if row["Status"] == "PASS" else "❌"
        print(f"  {icon} {row['Requirement']:<35} "
              f"Computed: {row['Computed_Pct']:>6.2f}%  "
              f"Min: {row['Minimum_Pct']:>5.2f}%  "
              f"Buffer: {row['Buffer_Pct']:>+6.2f}%")

    overall = summary["overall_compliant"]
    print(f"\n  {'─'*60}")
    print(f"  Overall: {'✅ COMPLIANT WITH RBI BASEL III NORMS' if overall else '❌ NON-COMPLIANT — ACTION REQUIRED'}")
    print(f"  {'─'*60}")

    # ── Compare vs Reported FY25 ───────────────────────────────────────────────
    reported = REPORTED_RATIOS_FY25.get(summary["bank_name"])
    if reported:
        print(f"\n  ── vs {summary['bank_name']} Reported FY25 Ratios ──")
        print(f"  {'Metric':<26} {'Computed':>10} {'Reported':>10} {'Gap':>8}")
        for label, comp_key, rep_key in [("CET1 Ratio", "cet1_ratio_pct", "cet1"),
                                          ("Tier 1 Ratio", "tier1_ratio_pct", "tier1"),
                                          ("CRAR", "crar_pct", "crar")]:
            comp_val = summary[comp_key]
            rep_val  = reported[rep_key]
            gap      = comp_val - rep_val
            print(f"  {label:<26} {comp_val:>9.2f}% {rep_val:>9.2f}% {gap:>+7.2f}%")
        print(f"\n  Note: Gap is expected. Our approach uses SA without CRM, estimated")
        print(f"  market risk (2% of book), and BIA op risk. Bank uses loan-level data,")
        print(f"  actual SDA charges, and full CRM offsets for its disclosed ratios.")

    return df


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 13 : EXPORT RESULTS TO CSV
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

def export_results(output_dir: str,
                   bank_name: str,
                   reporting_date: str,
                   df_on_bs: pd.DataFrame,
                   df_off_bs: pd.DataFrame,
                   capital_df: pd.DataFrame,
                   ratios_df: pd.DataFrame,
                   compliance_df: pd.DataFrame,
                   summary: dict,
                   op_breakdown: dict,
                   market_capital: float,
                   market_rwa: float) -> None:
    """
    Export all analysis results to CSV files in output_dir.

    FILES CREATED:
      output_on_bs_rwa.csv       → On-BS asset RWA table
      output_off_bs_rwa.csv      → OBS credit equivalent & RWA table
      output_capital.csv         → Capital component breakdown
      output_ratios.csv          → All capital ratios
      output_compliance.csv      → RBI compliance check (pass/fail table)
      output_rwa_composition.csv → RWA breakdown by risk type and asset category
      output_summary.csv         → Executive summary of all key numbers
    """
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)

    # Clean bank name for file naming (remove spaces and special chars)
    bank_safe = re.sub(r'[^\w]', '_', bank_name)
    date_safe = reporting_date.replace('-', '')

    # ── Helper function ────────────────────────────────────────────────────────
    def save(df, filename, description):
        path = os.path.join(output_dir, filename)
        df.to_csv(path, index=False)
        print(f"  ✅ Saved {description:<45} → {path}")

    print(f"\n{'='*65}")
    print(f"  EXPORTING RESULTS TO CSV (output_dir = '{output_dir}')")
    print(f"{'='*65}")

    # ── 1. On-Balance Sheet RWA ───────────────────────────────────────────────
    save(df_on_bs, f"output_on_bs_rwa_{bank_safe}_{date_safe}.csv",
         "On-Balance Sheet RWA")

    # ── 2. Off-Balance Sheet RWA ──────────────────────────────────────────────
    save(df_off_bs, f"output_off_bs_rwa_{bank_safe}_{date_safe}.csv",
         "Off-Balance Sheet RWA")

    # ── 3. Capital Components ─────────────────────────────────────────────────
    save(capital_df, f"output_capital_{bank_safe}_{date_safe}.csv",
         "Capital Components (CET1, AT1, Tier2)")

    # ── 4. Capital Ratios ─────────────────────────────────────────────────────
    save(ratios_df, f"output_ratios_{bank_safe}_{date_safe}.csv",
         "Capital Ratios")

    # ── 5. Compliance Report ──────────────────────────────────────────────────
    save(compliance_df, f"output_compliance_{bank_safe}_{date_safe}.csv",
         "RBI Compliance Check")

    # ── 6. RWA Composition by Asset Category ─────────────────────────────────
    if len(df_on_bs) > 0:
        rwa_by_cat = df_on_bs.groupby("Category").agg(
            Total_Exposure_Cr=("Gross_Amount_Cr", "sum"),
            Total_RWA_Cr=("RWA_Cr", "sum"),
            Item_Count=("Line_Item", "count"),
        ).reset_index()
        rwa_by_cat["Avg_RW_Pct"] = (
            rwa_by_cat["Total_RWA_Cr"] / rwa_by_cat["Total_Exposure_Cr"] * 100
        ).round(1)
        rwa_by_cat["Pct_of_Total_RWA"] = (
            rwa_by_cat["Total_RWA_Cr"] / summary["total_rwa_cr"] * 100
        ).round(2)
        save(rwa_by_cat, f"output_rwa_by_category_{bank_safe}_{date_safe}.csv",
             "RWA by Asset Category")

    # ── 7. Executive Summary ──────────────────────────────────────────────────
    summary_rows = [
        ("Bank",                   bank_name,                          "—"),
        ("Reporting Date",         reporting_date,                     "—"),
        ("Analysis Date",          datetime.today().strftime("%Y-%m-%d"), "—"),
        ("On-BS Credit RWA",       f"{summary['on_bs_rwa_cr']:,.0f}",  "₹ Crore"),
        ("Off-BS Credit RWA",      f"{summary['off_bs_rwa_cr']:,.0f}", "₹ Crore"),
        ("Total Credit RWA",       f"{summary['credit_rwa_total_cr']:,.0f}", "₹ Crore"),
        ("Market Risk RWA",        f"{market_rwa:,.0f}",              "₹ Crore"),
        ("Op Risk RWA (BIA)",      f"{summary['op_rwa_cr']:,.0f}",    "₹ Crore"),
        ("TOTAL RWA",              f"{summary['total_rwa_cr']:,.0f}", "₹ Crore"),
        ("CET1",                   f"{summary['CET1_cr']:,.0f}",      "₹ Crore"),
        ("AT1",                    f"{summary['AT1_cr']:,.0f}",       "₹ Crore"),
        ("Tier 1",                 f"{summary['TIER1_cr']:,.0f}",     "₹ Crore"),
        ("Tier 2",                 f"{summary['TIER2_cr']:,.0f}",     "₹ Crore"),
        ("Total Capital",          f"{summary['TOTAL_CAPITAL_cr']:,.0f}", "₹ Crore"),
        ("CET1 Ratio (Computed)",  f"{summary['cet1_ratio_pct']:.2f}", "%"),
        ("Tier 1 Ratio (Computed)",f"{summary['tier1_ratio_pct']:.2f}", "%"),
        ("CRAR (Computed)",        f"{summary['crar_pct']:.2f}",       "%"),
        ("Leverage Ratio",         f"{summary['leverage_ratio_pct']:.2f}", "%"),
        ("RBI Min CET1 (incl CCB+DSB)", f"{summary['cet1_min_pct']:.2f}", "%"),
        ("RBI Min CRAR (incl CCB+DSB)", f"{summary['crar_min_pct']:.2f}", "%"),
        ("CET1 Compliant",         str(summary["cet1_pass"]),          "True/False"),
        ("Tier1 Compliant",        str(summary["tier1_pass"]),         "True/False"),
        ("CRAR Compliant",         str(summary["crar_pass"]),          "True/False"),
        ("Leverage Compliant",     str(summary["leverage_pass"]),      "True/False"),
        ("OVERALL COMPLIANT",      str(summary["overall_compliant"]),  "True/False"),
        ("D-SIB Surcharge",        f"{summary['dsib_surcharge_pct']:.2f}", "%"),
        ("Gross Income (BIA)",     f"{op_breakdown.get('avg_gross_income_cr', 0):,.0f}", "₹ Crore"),
        ("BIA Capital Charge",     f"{op_breakdown.get('op_risk_capital_cr', 0):,.0f}", "₹ Crore"),
        ("Market Risk Capital",    f"{market_capital:,.0f}",           "₹ Crore"),
    ]
    summary_df = pd.DataFrame(summary_rows, columns=["Metric", "Value", "Unit"])
    save(summary_df, f"output_summary_{bank_safe}_{date_safe}.csv", "Executive Summary")

    print(f"\n  All files saved to: '{os.path.abspath(output_dir)}'")


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# SECTION 14 : MAIN EXECUTION
# The main() function orchestrates all steps in the correct order.
# ─────────────────────────────────────────────────────────────────────────────
# ==============================================================================

def main():
    """
    Main execution function — runs all steps in sequence.

    ORDER OF EXECUTION:
      1. (Optional) Generate CSV templates
      2. Load risk weights CSV
      3. Load CCF table CSV
      4. Load balance sheet CSV
      5. Compute on-BS credit RWA (Section 7)
      6. Compute off-BS credit RWA (Section 8)
      7. Compute capital (with provisional credit RWA for Std Prov cap) (Section 6)
      8. Compute market risk RWA (Section 9)
      9. Compute op risk RWA (Section 10)
      10. Compute total RWA and ratios (Section 11)
      11. Compliance check (Section 12)
      12. Export all results to CSV (Section 13)
    """

    # ── STEP 0: Generate Templates ─────────────────────────────────────────────
    if GENERATE_TEMPLATES:
        print("\n  GENERATE_TEMPLATES = True → Creating sample CSV files...\n")
        generate_risk_weight_template(RISK_WEIGHTS_CSV)
        generate_ccf_template(CCF_TABLE_CSV)
        generate_balance_sheet_template(BALANCE_SHEET_CSV)
        print(f"\n  ✅ Template files created. Next steps:")
        print(f"     1. Open '{BALANCE_SHEET_CSV}' and replace sample data with your bank's figures")
        print(f"     2. Set GENERATE_TEMPLATES = False in the Configuration section")
        print(f"     3. Run the script again to get Basel III analysis")
        return   # Exit here — don't proceed with analysis on template data

    # ── STEP 1: Validate input files exist ────────────────────────────────────
    for fpath, fname in [(BALANCE_SHEET_CSV, "Balance Sheet"),
                          (RISK_WEIGHTS_CSV,  "Risk Weights"),
                          (CCF_TABLE_CSV,     "CCF Table")]:
        if not os.path.exists(fpath):
            print(f"\n  ❌ ERROR: {fname} CSV not found at '{fpath}'")
            print(f"     Set GENERATE_TEMPLATES = True to create sample files first.")
            sys.exit(1)   # Exit with error

    # ── STEP 2: Load CSV data files ────────────────────────────────────────────
    print("\n  Loading input files...")
    rw_table  = load_risk_weights(RISK_WEIGHTS_CSV)    # Risk weight lookup table
    ccf_table = load_ccf_table(CCF_TABLE_CSV)          # CCF lookup table
    bs        = load_balance_sheet(BALANCE_SHEET_CSV,   # Balance sheet data
                                    bank_name=BANK_NAME,
                                    reporting_date=REPORTING_DATE)

    # ── STEP 3: On-Balance Sheet Credit RWA ───────────────────────────────────
    df_on_bs, on_bs_rwa = compute_on_bs_rwa(bs["assets"], rw_table)

    # ── STEP 4: Off-Balance Sheet Credit RWA ──────────────────────────────────
    df_off_bs, off_bs_rwa = compute_off_bs_rwa(bs["off_balance_sheet"], ccf_table)

    # Total credit RWA (needed for Standard Provision cap in capital computation)
    credit_rwa_total = on_bs_rwa + off_bs_rwa

    # ── STEP 5: Compute Capital Components ────────────────────────────────────
    # Pass credit_rwa_total so Std Provision Tier 2 cap (1.25%) can be applied correctly
    capital = compute_capital(bs, credit_rwa_total=credit_rwa_total)

    # ── STEP 6: Market Risk RWA ────────────────────────────────────────────────
    market_capital, market_rwa = compute_market_risk_rwa(
        bs["assets"],
        min_crar_pct=RBI_MINIMUMS["min_crar_pct"]
    )

    # ── STEP 7: Operational Risk RWA (BIA) ────────────────────────────────────
    op_capital, op_rwa, op_breakdown = compute_op_risk_rwa(
        bs["income_statement"],
        bs["liabilities"],
        min_crar_pct = RBI_MINIMUMS["min_crar_pct"],
        bia_alpha    = RBI_MINIMUMS["bia_alpha"],
        gross_income_yr_m1 = GROSS_INCOME_YR_MINUS1,
        gross_income_yr_m2 = GROSS_INCOME_YR_MINUS2,
    )

    # ── STEP 8: Total RWA and Capital Ratios ──────────────────────────────────
    ratios_df, summary = compute_ratios(
        capital    = capital,
        on_bs_rwa  = on_bs_rwa,
        off_bs_rwa = off_bs_rwa,
        market_rwa = market_rwa,
        op_rwa     = op_rwa,
        bs         = bs,
        df_obs     = df_off_bs,
        bank_name  = BANK_NAME,
    )

    # ── STEP 9: Compliance Check ───────────────────────────────────────────────
    compliance_df = check_compliance(summary)

    # ── STEP 10: Export All Results to CSV ────────────────────────────────────
    export_results(
        output_dir     = OUTPUT_DIR,
        bank_name      = BANK_NAME,
        reporting_date = REPORTING_DATE,
        df_on_bs       = df_on_bs,
        df_off_bs      = df_off_bs,
        capital_df     = capital["capital_df"],
        ratios_df      = ratios_df,
        compliance_df  = compliance_df,
        summary        = summary,
        op_breakdown   = op_breakdown,
        market_capital = market_capital,
        market_rwa     = market_rwa,
    )

    # ── STEP 11: Flag Low-Confidence Matches for Review ───────────────────────
    print(f"\n{'='*65}")
    print(f"  QUALITY CHECK — Items Requiring Manual Review")
    print(f"{'='*65}")

    if len(df_on_bs) > 0:
        # Unclassified items (no keyword match found)
        unclassified = df_on_bs[df_on_bs["Matched_Category"] == "unclassified"]
        if len(unclassified) > 0:
            print(f"\n  ⚠️  UNCLASSIFIED ITEMS ({len(unclassified)} — default 100% RW applied):")
            display(unclassified[["Line_Item", "Gross_Amount_Cr", "RWA_Cr"]])
            print(f"  → Add matching keywords to risk_weights.csv for these items")

        # Low-confidence matches (matched but uncertain)
        low_conf = df_on_bs[(df_on_bs["Confidence"] < 0.60) &
                             (df_on_bs["Matched_Category"] != "unclassified")]
        if len(low_conf) > 0:
            print(f"\n  ⚠️  LOW CONFIDENCE MATCHES ({len(low_conf)} items):")
            display(low_conf[["Line_Item", "Gross_Amount_Cr",
                               "Risk_Weight_Pct", "Matched_Category", "Confidence"]])
            print(f"  → Review these matches; update keywords if incorrect")

        if len(unclassified) == 0 and len(low_conf) == 0:
            print(f"\n  ✅ All balance sheet items classified with good confidence.")

    print(f"\n{'='*70}")
    print(f"  ✅ ANALYSIS COMPLETE — {BANK_NAME}")
    print(f"     Results exported to '{os.path.abspath(OUTPUT_DIR)}'")
    print(f"{'='*70}")


# ==============================================================================
# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────
# When the script is run directly (python basel3_analyzer.py), call main().
# When imported as a module (import basel3_analyzer), main() is NOT called
# automatically — the functions are available for use in other scripts.
# ==============================================================================
if __name__ == "__main__":
    main()
