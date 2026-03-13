"""Terminal output formatting for payroll breakdowns and action checklists."""

import calendar


def _fmt(amount: float) -> str:
    """Format a dollar amount with commas and 2 decimal places."""
    if amount < 0:
        return f"-${abs(amount):,.2f}"
    return f"${amount:,.2f}"


def _month_label(year: int, month: int) -> str:
    return f"{calendar.month_name[month]} {year}"


def show_payroll_breakdown(year: int, month: int, gross_revenue: float, payroll: dict) -> None:
    """Print formatted payroll breakdown for a single month."""
    label = _month_label(year, month)
    trad_401k = round(payroll['employee_401k'] - payroll['employee_401k_roth'], 2)

    print(f"\n  {label} Payroll")
    print(f"  {'=' * 50}")
    print(f"  Gross Revenue:                  {_fmt(gross_revenue):>12}")
    print(f"  Gross Wage:                     {_fmt(payroll['gross_wage']):>12}")
    print()
    print(f"  Employee Withholdings:")
    print(f"    Social Security (6.2%):       {_fmt(payroll['employee_ss']):>12}")
    print(f"    Medicare (1.45%):             {_fmt(payroll['employee_medicare']):>12}")
    print(f"    Federal Income Tax:           {_fmt(payroll['employee_fit']):>12}")
    print(f"    401(k) Deferral:              {_fmt(payroll['employee_401k']):>12}")

    # Show Roth/traditional split if applicable
    if trad_401k > 0 and payroll['employee_401k_roth'] > 0:
        print(f"      Traditional:                {_fmt(trad_401k):>12}")
        print(f"      Roth:                       {_fmt(payroll['employee_401k_roth']):>12}")

    print(f"  Net Pay:                        {_fmt(payroll['net_pay']):>12}")
    print()
    print(f"  Employer Costs:")
    print(f"    Social Security (6.2%):       {_fmt(payroll['employer_ss']):>12}")
    print(f"    Medicare (1.45%):             {_fmt(payroll['employer_medicare']):>12}")

    futa_note = "  (wage base reached)" if payroll['employer_futa'] == 0 else ""
    print(f"    FUTA (0.6%):                  {_fmt(payroll['employer_futa']):>12}{futa_note}")
    print(f"    401(k) Match (25%):           {_fmt(payroll['employer_401k']):>12}")
    print()
    print(f"  Distribution:                   {_fmt(payroll['distribution']):>12}")
    print()


def show_action_checklist(actions: list[dict], month_seq: int = 0, payroll: dict = None) -> None:
    """Print action checklist. Merges net pay and distribution into one display line.

    month_seq: if > 0, action numbers display as month_seq.N (e.g. 1.1, 1.2).
               if 0, display as plain integers (1, 2, 3).
    payroll: if provided, used to show EFTPS subcategory breakdown.
    """
    print(f"  Action Checklist")
    print(f"  {'-' * 50}")

    def _label(n):
        return f"{month_seq}.{n}" if month_seq else str(n)

    # Separate net pay, distribution, and middle items
    net_pay_action = None
    dist_action = None
    middle = []
    for a in actions:
        desc = a['description'].lower()
        if 'net pay' in desc:
            net_pay_action = a
        elif 'distribution' in desc:
            dist_action = a
        else:
            middle.append(a)

    # 1. Combined net pay + distribution
    if net_pay_action and dist_action:
        both_done = net_pay_action.get('completed') and dist_action.get('completed')
        check = "x" if both_done else " "
        total = round(net_pay_action['amount'] + dist_action['amount'], 2)
        lbl = _label(1)
        print(f"  [{check}] {lbl:>5}. Transfer net pay + distribution to employee account")
        print(f"         {_fmt(net_pay_action['amount'])} + {_fmt(dist_action['amount'])} = {_fmt(total)}")

    # 2-N. Remaining items
    for i, action in enumerate(middle, 2):
        check = "x" if action.get('completed') else " "
        lbl = _label(i)
        print(f"  [{check}] {lbl:>5}. {action['description']}")

        # Show EFTPS subcategory breakdown if payroll data available
        if 'eftps' in action['description'].lower() and payroll:
            ss = round(payroll['employee_ss'] + payroll['employer_ss'], 2)
            med = round(payroll['employee_medicare'] + payroll['employer_medicare'], 2)
            fit = payroll['employee_fit']
            print(f"         {_fmt(ss)} + {_fmt(med)} + {_fmt(fit)} = {_fmt(action['amount'])}")
        else:
            print(f"         {_fmt(action['amount'])}")
    print()


def show_year_summary(year: int, summary: dict) -> None:
    """Print YTD or full-year summary."""
    print(f"\n  {year} Year Summary ({summary['months_processed']} months processed)")
    print(f"  {'=' * 50}")
    print(f"  Total Revenue:                  {_fmt(summary['total_revenue']):>12}")
    print(f"  Total Gross Wages:              {_fmt(summary['total_wages']):>12}")
    print(f"  Total Net Pay:                  {_fmt(summary['total_net_pay']):>12}")
    print(f"  Total Distributions:            {_fmt(summary['total_distributions']):>12}")
    print()
    print(f"  Tax Deposits (EFTPS):")
    print(f"    Total Deposited:              {_fmt(summary['total_tax_deposits']):>12}")
    print(f"    Employee SS:                  {_fmt(summary['total_employee_ss']):>12}")
    print(f"    Employee Medicare:            {_fmt(summary['total_employee_medicare']):>12}")
    print(f"    Employee FIT:                 {_fmt(summary['total_employee_fit']):>12}")
    print(f"    Employer SS:                  {_fmt(summary['total_employer_ss']):>12}")
    print(f"    Employer Medicare:            {_fmt(summary['total_employer_medicare']):>12}")
    print()
    print(f"  FUTA (annual deposit):")
    print(f"    Total Accrued:                {_fmt(summary['total_employer_futa']):>12}")
    print()

    # 401k breakdown
    trad_employee = round(summary['total_employee_401k'] - summary['total_employee_401k_roth'], 2)
    print(f"  401(k) Contributions:")
    print(f"    Employee Traditional:         {_fmt(trad_employee):>12}")
    print(f"    Employee Roth:                {_fmt(summary['total_employee_401k_roth']):>12}")
    print(f"    Employer (Traditional):       {_fmt(summary['total_employer_401k']):>12}")
    total_401k = round(summary['total_employee_401k'] + summary['total_employer_401k'], 2)
    print(f"    Total:                        {_fmt(total_401k):>12}")
    print()


def show_tax_params(year: int, params: dict) -> None:
    """Print formatted tax parameters for a year."""
    filing_labels = {'mfj': 'Married Filing Jointly', 'single': 'Single', 'mfs': 'Married Filing Separately'}
    filing_label = filing_labels.get(params['filing_status'], params['filing_status'])

    print(f"\n  {year} Tax Parameters")
    print(f"  {'=' * 55}")
    print(f"  Annual Salary:              {_fmt(params['annual_salary']):>12}")
    print(f"  Monthly Gross Wage:         {_fmt(params['monthly_gross_wage']):>12}")
    print(f"  Employee 401(k) Deferral:       {params['employee_401k_pct']:.0%}")
    print(f"  Employee 401(k) Cap:        {_fmt(params['employee_401k_cap']):>12}")
    print(f"  SS Wage Base:               {_fmt(params['ss_wage_base']):>12}")
    print(f"  Filing Status:              {filing_label:>12}")
    print(f"  Standard Deduction:         {_fmt(params['standard_deduction']):>12}")
    print()

    brackets = params.get('fit_brackets', [])
    if brackets:
        print(f"  FIT Brackets ({filing_label}):")
        prev = 0
        for upper_bound, rate in brackets:
            if upper_bound == float('inf'):
                print(f"    {_fmt(prev):>12} +              {rate:.0%}")
            else:
                print(f"    {_fmt(prev):>12} - {_fmt(upper_bound):<12}  {rate:.0%}")
            prev = upper_bound
        print()

    sources = []
    for key in ('employee_401k_cap_url', 'ss_wage_base_url', 'fit_brackets_url'):
        url = params.get(key)
        if url:
            label = key.replace('_url', '').replace('_', ' ')
            sources.append((label, url))

    if sources:
        print(f"  Sources:")
        for label, url in sources:
            print(f"    {label}: {url}")
        print()


def show_error(message: str) -> None:
    """Print an error message."""
    print(f"\n  Error: {message}\n")
