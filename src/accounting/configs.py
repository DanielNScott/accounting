import os

# --- Paths ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, 'data')
DB_PATH = os.path.join(DATA_DIR, 'accounting.db')

# --- Stable employee withholding rates ---
EMPLOYEE_SS_RATE = 0.062       # 6.2% (unchanged since 1990)
EMPLOYEE_MEDICARE_RATE = 0.0145  # 1.45% (unchanged since 1986)

# --- Stable employer cost rates ---
EMPLOYER_SS_RATE = 0.062       # 6.2% (unchanged since 1990)
EMPLOYER_MEDICARE_RATE = 0.0145  # 1.45% (unchanged since 1986)
FUTA_RATE = 0.006              # 0.6% net (6.0% - 5.4% state credit, unchanged since 1983)
FUTA_WAGE_BASE = 7_000         # FUTA wage base (unchanged since 1983)

# --- Employer 401k ---
EMPLOYER_401K_RATE = 0.25      # 25% of gross wage (employer match, always traditional)

# --- Default time-varying values for 2026 (used to seed tax_params table) ---
# Source: https://taxfoundation.org/data/all/federal/2026-tax-brackets/
DEFAULT_TAX_PARAMS_2026 = {
    'year': 2026,
    'annual_salary': 110_000,
    'employee_401k_pct': 0.20,
    'employee_401k_cap': 24_500,
    'ss_wage_base': 184_500,
    'filing_status': 'mfj',
    'standard_deduction': 32_200,
    'employee_401k_cap_url': 'https://www.irs.gov/newsroom/401k-limit-increases-to-23500-for-2025',
    'ss_wage_base_url': 'https://www.ssa.gov/oact/cola/cbb.html',
    'fit_brackets_url': 'https://taxfoundation.org/data/all/federal/2026-tax-brackets/',
}

# 2026 MFJ brackets: (upper_bound, rate)
# The last bracket has no upper bound (use float('inf') or a very large number)
DEFAULT_FIT_BRACKETS_2026 = [
    (24_800, 0.10),
    (100_800, 0.12),
    (211_400, 0.22),
    (403_550, 0.24),
    (512_450, 0.32),
    (768_700, 0.35),
    (float('inf'), 0.37),
]
