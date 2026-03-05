# accounting

Payroll and accounting CLI for a single-employee S-corp.

## Motivation

A single-employee S-corp needs monthly payroll processing: computing withholdings, employer taxes, 401k contributions, and owner distributions from each revenue receipt. Each month also requires a specific sequence of transfers and tax deposits to different accounts.

This tool automates the calculations and generates a trackable checklist of action items, eliminating manual spreadsheet work and reducing the chance of missed steps.

## How It Works

Each month, the owner receives gross revenue and runs `accounting receive <amount>`. The tool looks up the year's tax parameters (brackets, salary, 401k cap, SS wage base) and any prior months' YTD figures from a local SQLite database. It then computes the full payroll: employee withholdings (SS, Medicare, FIT, 401k), employer costs (SS, Medicare, FUTA, 401k match), net pay, EFTPS deposit, and owner distribution.

From the payroll result, it builds a list of action items -- transfers to employee accounts, 401k contributions, and EFTPS tax deposits -- and stores everything in the database. The owner works through the checklist, marking each item complete. YTD accumulators automatically handle annual caps on Social Security wages, FUTA wages, and 401k contributions.

## Project Structure

- `src/accounting/calc.py` pure payroll math, no side effects
- `src/accounting/cli.py` argparse entry point and command handlers
- `src/accounting/configs.py` stable tax rates, paths, default parameters
- `src/accounting/db.py` SQLite persistence and YTD queries
- `src/accounting/display.py` terminal output formatting
- `tests/test_calc.py` unit tests for payroll calculations

## Requirements

- Python 3.10+

## Setup

```bash
uv sync
accounting init
```

## Usage

```bash
# Record a monthly revenue receipt
accounting receive 15000
accounting receive 15000 --month 2026-03
accounting receive 15000 --roth-fraction 0.5
accounting receive 15000 --401k-pct 0.15

# Check payroll status
accounting status
accounting status --month 2026-01

# Mark an action item complete
accounting complete 3

# Undo a month
accounting undo 2026-03

# View year summary or tax parameters
accounting summary
accounting params --year 2026
```
