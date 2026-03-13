"""Pure payroll calculation functions. No side effects, no DB or display imports."""

from accounting.configs import (
    EMPLOYEE_SS_RATE, EMPLOYEE_MEDICARE_RATE,
    EMPLOYER_SS_RATE, EMPLOYER_MEDICARE_RATE, FUTA_RATE,
    EMPLOYER_401K_RATE, FUTA_WAGE_BASE,
)


def calculate_fit(annual_gross: float, standard_deduction: float,
                  brackets: list[tuple[float, float]]) -> float:
    """Compute annual federal income tax from brackets.

    brackets is a list of (upper_bound, rate) tuples sorted by upper_bound.
    Returns annual tax amount (not rounded).
    """
    taxable = max(0, annual_gross - standard_deduction)
    tax = 0.0
    prev_bound = 0
    for upper_bound, rate in brackets:
        bracket_income = min(taxable, upper_bound) - prev_bound
        if bracket_income <= 0:
            break
        tax += bracket_income * rate
        prev_bound = upper_bound
    return tax


def calculate_payroll(gross_revenue: float, gross_wage: float,
                      ytd_gross_wages: float, ytd_401k: float,
                      ytd_futa_wages: float, employee_401k_pct: float,
                      roth_fraction: float, ss_wage_base: float,
                      employee_401k_cap: float,
                      standard_deduction: float,
                      fit_brackets: list[tuple[float, float]]) -> dict:
    """Compute all payroll figures for one month.

    Returns dict with all computed fields matching the payroll table columns.
    """

    # SS wage base cap
    ss_taxable_remaining = max(0, ss_wage_base - ytd_gross_wages)
    ss_taxable = min(gross_wage, ss_taxable_remaining)

    # Employee withholdings
    employee_ss = round(ss_taxable * EMPLOYEE_SS_RATE, 2)
    employee_medicare = round(gross_wage * EMPLOYEE_MEDICARE_RATE, 2)

    # FIT: compute annual tax from brackets, then prorate to monthly
    annual_gross = gross_wage * 12
    annual_fit = calculate_fit(annual_gross, standard_deduction, fit_brackets)
    employee_fit = round(annual_fit / 12, 2)

    # Employee 401k with annual cap
    employee_401k_raw = gross_wage * employee_401k_pct
    employee_401k_remaining = max(0, employee_401k_cap - ytd_401k)
    employee_401k = round(min(employee_401k_raw, employee_401k_remaining), 2)
    employee_401k_roth = round(employee_401k * roth_fraction, 2)

    # Net pay
    net_pay = round(gross_wage - employee_ss - employee_medicare - employee_fit - employee_401k, 2)

    # Employer costs
    employer_ss = round(ss_taxable * EMPLOYER_SS_RATE, 2)
    employer_medicare = round(gross_wage * EMPLOYER_MEDICARE_RATE, 2)

    # FUTA with wage base cap
    futa_taxable_remaining = max(0, FUTA_WAGE_BASE - ytd_futa_wages)
    futa_taxable = min(gross_wage, futa_taxable_remaining)
    employer_futa = round(futa_taxable * FUTA_RATE, 2)

    # Employer 401k (always traditional)
    employer_401k = round(gross_wage * EMPLOYER_401K_RATE, 2)

    # EFTPS deposit: employee FICA + FIT + employer FICA (excludes FUTA)
    total_tax_deposit = round(
        employee_ss + employee_medicare + employee_fit + employer_ss + employer_medicare, 2
    )

    # Distribution: revenue minus wage and all employer costs
    total_employer_cost = employer_ss + employer_medicare + employer_futa + employer_401k
    distribution = round(gross_revenue - gross_wage - total_employer_cost, 2)

    # Updated YTD figures
    ytd_gross_wages_new = round(ytd_gross_wages + gross_wage, 2)
    ytd_employee_401k_new = round(ytd_401k + employee_401k, 2)
    ytd_futa_wages_new = round(ytd_futa_wages + futa_taxable, 2)

    return {
        'gross_wage': gross_wage,
        'employee_ss': employee_ss,
        'employee_medicare': employee_medicare,
        'employee_fit': employee_fit,
        'employee_401k': employee_401k,
        'employee_401k_roth': employee_401k_roth,
        'employer_ss': employer_ss,
        'employer_medicare': employer_medicare,
        'employer_futa': employer_futa,
        'employer_401k': employer_401k,
        'net_pay': net_pay,
        'total_tax_deposit': total_tax_deposit,
        'distribution': distribution,
        'ytd_gross_wages': ytd_gross_wages_new,
        'ytd_employee_401k': ytd_employee_401k_new,
        'ytd_futa_wages': ytd_futa_wages_new,
    }


def build_action_items(payroll: dict) -> list[dict]:
    """Build the list of action items from a payroll result.

    Returns 5-6 dicts with keys: description, amount, destination.
    Splits employee 401k into traditional/Roth lines when both are nonzero.
    """
    items = [
        {
            'description': 'Transfer net pay',
            'amount': payroll['net_pay'],
            'destination': 'Employee Account',
        },
        {
            'description': 'Deposit SS + Medicare + FIT to EFTPS',
            'amount': payroll['total_tax_deposit'],
            'destination': 'EFTPS',
        },
    ]

    # Employer 401k (always traditional)
    items.append({
        'description': 'Transfer employer 401k',
        'amount': payroll['employer_401k'],
        'destination': 'Brokerage 401k',
    })

    # Employee 401k: split into traditional and Roth if both are nonzero
    trad_401k = round(payroll['employee_401k'] - payroll['employee_401k_roth'], 2)
    if trad_401k > 0 and payroll['employee_401k_roth'] > 0:
        items.append({
            'description': 'Transfer employee 401k (traditional)',
            'amount': trad_401k,
            'destination': 'Brokerage 401k',
        })
        items.append({
            'description': 'Transfer employee 401k (Roth)',
            'amount': payroll['employee_401k_roth'],
            'destination': 'Brokerage 401k',
        })
    elif payroll['employee_401k'] > 0:
        label = 'Roth' if payroll['employee_401k_roth'] > 0 else 'traditional'
        items.append({
            'description': f'Transfer employee 401k ({label})',
            'amount': payroll['employee_401k'],
            'destination': 'Brokerage 401k',
        })

    # Distribution
    items.append({
        'description': 'Transfer distribution',
        'amount': payroll['distribution'],
        'destination': 'Employee Account',
    })

    return items
