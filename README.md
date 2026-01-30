# Strategic Financial Analysis Tool

## Overview
This project is an a analysis tool made to benchmark corporate financial health over a multi-year period. I made this over the course of a few months from 2025 to 2026.

## Key Features
* **Multi-Year Trend Analysis:** Analyses the last 5 years of financial data to identify momentum in credit risk and efficiency.
* **Financial Accuracy:** Uses **Average Equity/Assets** for ROE and ROA calculations to correctly align flow and stock variables.
* **Robust Data Handling:** Includes fallback logic for missing line items (e.g., summing 'Long Term' + 'Current' debt if 'Total Debt' is not reported).
* **Automated Reporting:** Generates a consolidated CSV dataset and trend visualisations with risk thresholds.

## Methodology
The tool calculates the following metrics for comparative analysis:
1.  **Profitability:** Return on Equity (ROE) & Return on Assets (ROA).
2.  **Leverage:** Debt-to-Equity Ratio (Solvency check).
3.  **Liquidity:** Current Ratio (Short-term obligation check).

## Installation

1.  Clone the repository:
    ```bash
    git clone [https://github.com/YOUR_USERNAME/financial-analysis-tool.git](https://github.com/YOUR_USERNAME/financial-analysis-tool.git)
    cd financial-analysis-tool
    ```

2.  Install the required dependencies:
    ```bash
    pip install -r requirements.txt
    ```

## Usage

Run the script:

```bash
python main.py
