"""CLI entry point with argparse subcommands."""

import argparse
from datetime import date

from accounting.configs import DB_PATH
from accounting import db, calc, display


def _parse_month(month_str: str | None) -> tuple[int, int]:
    """Parse YYYY-MM string into (year, month). Defaults to current month."""
    if month_str is None:
        today = date.today()
        return today.year, today.month
    parts = month_str.split('-')
    return int(parts[0]), int(parts[1])


def cmd_init(args: argparse.Namespace) -> None:
    db.ensure_initialized(DB_PATH)
    print("\n  Database initialized.\n")


def cmd_receive(args: argparse.Namespace) -> None:
    db.ensure_initialized(DB_PATH)
    year, month = _parse_month(args.month)

    # Look up tax params for this year
    tax_params = db.get_tax_params(DB_PATH, year)
    if tax_params is None:
        display.show_error(f"No tax parameters found for {year}.")
        return

    # Check for duplicate
    if db.check_month_exists(DB_PATH, year, month):
        display.show_error(
            f"Month {year}-{month:02d} already processed. "
            f"Use 'accounting undo {year}-{month:02d}' first."
        )
        return

    # Get YTD figures from prior months
    ytd = db.get_ytd_figures(DB_PATH, year, month)

    # Resolve 401k deferral rate
    employee_401k_pct = (
        args.employee_401k_pct if args.employee_401k_pct is not None
        else tax_params['employee_401k_pct']
    )

    # Calculate payroll
    payroll = calc.calculate_payroll(
        gross_revenue=args.amount,
        gross_wage=tax_params['monthly_gross_wage'],
        ytd_gross_wages=ytd['ytd_gross_wages'],
        ytd_401k=ytd['ytd_401k'],
        ytd_futa_wages=ytd['ytd_futa_wages'],
        employee_401k_pct=employee_401k_pct,
        roth_fraction=args.roth_fraction,
        ss_wage_base=tax_params['ss_wage_base'],
        employee_401k_cap=tax_params['employee_401k_cap'],
        standard_deduction=tax_params['standard_deduction'],
        fit_brackets=tax_params['fit_brackets'],
    )

    # Build action items
    actions = calc.build_action_items(payroll)

    # Insert everything
    date_received = date.today().isoformat()
    db.insert_month(DB_PATH, year, month, args.amount, date_received, payroll, actions)

    # Display results
    display.show_payroll_breakdown(year, month, args.amount, payroll)
    status = db.get_month_status(DB_PATH, year, month)
    display.show_action_checklist(status['actions'], payroll=status['payroll'])


def cmd_status(args: argparse.Namespace) -> None:
    db.ensure_initialized(DB_PATH)

    if args.month:
        year, month = _parse_month(args.month)
        status = db.get_month_status(DB_PATH, year, month)
        if status is None:
            display.show_error(f"No payroll found for {year}-{month:02d}.")
            return
        display.show_payroll_breakdown(
            year, month, status['revenue']['gross_revenue'], status['payroll']
        )
        display.show_action_checklist(status['actions'], payroll=status['payroll'])
        return

    # Show all months with incomplete actions
    pending_months = db.get_months_with_incomplete_actions(DB_PATH)
    if not pending_months:
        print("\n  No incomplete actions.\n")
        return

    for seq, (year, month) in enumerate(pending_months, 1):
        status = db.get_month_status(DB_PATH, year, month)
        display.show_payroll_breakdown(
            year, month, status['revenue']['gross_revenue'], status['payroll']
        )
        display.show_action_checklist(status['actions'], month_seq=seq, payroll=status['payroll'])


def cmd_complete(args: argparse.Namespace) -> None:
    db.ensure_initialized(DB_PATH)

    # Parse action_id: either "N" (plain int) or "M.N" (month_seq.action)
    action_str = args.action_id
    if '.' in action_str:
        parts = action_str.split('.')
        month_seq = int(parts[0])
        pos = int(parts[1])
    else:
        month_seq = None
        pos = int(action_str)

    # Resolve which month to operate on
    if args.month:
        year, month = _parse_month(args.month)
        status = db.get_month_status(DB_PATH, year, month)
    elif month_seq is not None:
        # Look up by sequence number in pending months
        pending = db.get_months_with_incomplete_actions(DB_PATH)
        if month_seq < 1 or month_seq > len(pending):
            display.show_error(f"Month index {month_seq} out of range (1-{len(pending)}).")
            return
        year, month = pending[month_seq - 1]
        status = db.get_month_status(DB_PATH, year, month)
    else:
        status = db.get_latest_month(DB_PATH)

    if status is None:
        display.show_error("No payroll records found.")
        return

    # Map display positions to DB action IDs
    # Position 1 = net pay + distribution (two DB rows), positions 2+ = middle items
    actions = status['actions']
    net_pay_id = None
    dist_id = None
    middle_ids = []
    for a in actions:
        desc = a['description'].lower()
        if 'net pay' in desc:
            net_pay_id = a['id']
        elif 'distribution' in desc:
            dist_id = a['id']
        else:
            middle_ids.append(a['id'])

    num_display_items = 1 + len(middle_ids)
    if pos < 1 or pos > num_display_items:
        display.show_error(f"Action {pos} out of range (1-{num_display_items}).")
        return

    # Format label for output
    label = f"{month_seq}.{pos}" if month_seq else str(pos)

    # Complete the DB action(s)
    if pos == 1:
        for aid in [net_pay_id, dist_id]:
            if aid is not None:
                db.complete_action(DB_PATH, aid)
        print(f"\n  Action {label} marked complete: Transfer net pay + distribution to employee account\n")
    else:
        real_id = middle_ids[pos - 2]
        action = db.complete_action(DB_PATH, real_id)
        if action['completed']:
            print(f"\n  Action {label} marked complete: {action['description']}\n")


def cmd_undo(args: argparse.Namespace) -> None:
    db.ensure_initialized(DB_PATH)
    year, month = _parse_month(args.month)

    # Check it exists
    if not db.check_month_exists(DB_PATH, year, month):
        display.show_error(f"No records found for {year}-{month:02d}.")
        return

    # Confirm
    response = input(f"\n  Delete all records for {year}-{month:02d}? (y/N): ")
    if response.lower() != 'y':
        print("  Cancelled.\n")
        return

    db.delete_month(DB_PATH, year, month)
    print(f"  Deleted records for {year}-{month:02d}.\n")


def cmd_summary(args: argparse.Namespace) -> None:
    db.ensure_initialized(DB_PATH)
    year = args.year if args.year else date.today().year

    summary = db.get_year_summary(DB_PATH, year)
    if summary is None:
        display.show_error(f"No records found for {year}.")
        return

    display.show_year_summary(year, summary)


def cmd_params(args: argparse.Namespace) -> None:
    db.ensure_initialized(DB_PATH)
    year = args.year if args.year else date.today().year

    params = db.get_tax_params(DB_PATH, year)
    if params is None:
        display.show_error(f"No tax parameters found for {year}.")
        return

    display.show_tax_params(year, params)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog='accounting',
        description='Payroll and accounting CLI for a single-employee S-corp',
    )
    subparsers = parser.add_subparsers(dest='command', required=True)

    # init
    subparsers.add_parser('init', help='Initialize the database')

    # receive
    p_receive = subparsers.add_parser('receive', help='Process a monthly revenue receipt')
    p_receive.add_argument('amount', type=float, help='Gross revenue received')
    p_receive.add_argument('--month', type=str, default=None, help='Month (YYYY-MM), defaults to current')
    p_receive.add_argument(
        '--401k-pct', dest='employee_401k_pct', type=float,
        default=None, help='Employee 401k deferral rate (default: from tax params)',
    )
    p_receive.add_argument(
        '--roth-fraction', type=float, default=0.0,
        help='Fraction of employee 401k that is Roth (default: 0.0)',
    )

    # status
    p_status = subparsers.add_parser('status', help='Show payroll status')
    p_status.add_argument('--month', type=str, default=None, help='Month (YYYY-MM), defaults to latest')

    # complete
    p_complete = subparsers.add_parser('complete', help='Mark an action as completed')
    p_complete.add_argument('action_id', type=str, help='Action number: N or M.N (month.action)')
    p_complete.add_argument('--month', type=str, default=None, help='Month (YYYY-MM), defaults to latest')

    # undo
    p_undo = subparsers.add_parser('undo', help='Delete records for a month')
    p_undo.add_argument('month', type=str, help='Month to undo (YYYY-MM)')

    # summary
    p_summary = subparsers.add_parser('summary', help='Show year summary')
    p_summary.add_argument('--year', type=int, default=None, help='Year (default: current)')

    # params
    p_params = subparsers.add_parser('params', help='View tax parameters for a year')
    p_params.add_argument('--year', type=int, default=None, help='Year (default: current)')

    args = parser.parse_args()

    commands = {
        'init': cmd_init,
        'receive': cmd_receive,
        'status': cmd_status,
        'complete': cmd_complete,
        'undo': cmd_undo,
        'summary': cmd_summary,
        'params': cmd_params,
    }
    commands[args.command](args)
