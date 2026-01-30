import yfinance as yf
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.ticker as mtick
from pathlib import Path
from typing import Dict, Tuple, List, Optional, Union

# --- Configuration & Model Governance ---
CONFIG = {
    "years_to_analyse": 5,
    "img_dpi": 150,
    "save_dir": "outputs"
}

# Standardised Risk Thresholds
THRESHOLDS = {
    "debt_to_equity_high": 2.0,
    "roe_target": 0.15,
    "roa_target": 0.05, 
    "current_ratio_min": 1.0
}

def get_val(series: pd.Series, key: str) -> float:
    """Safely extracts numeric values, coercing errors to NaN."""
    val = series.get(key, np.nan)
    # Force float conversion, handling both strings and numpy types
    return float(pd.to_numeric(val, errors='coerce'))

def slice_history(df: pd.DataFrame, years: int) -> pd.DataFrame:
    """
    Slices the DataFrame to the last N years based on the Date index.
    Robust against missing years or irregular reporting periods.
    """
    if df.empty:
        return df
    
    end_date = df.index.max()
    start_date = end_date - pd.DateOffset(years=years)
    return df.loc[df.index >= start_date]

def fetch_financial_history(ticker_symbol: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Fetches balance sheet and income statement with warm-up call."""
    ticker = yf.Ticker(ticker_symbol)
    try:
        _ = ticker.history(period="5d")
    except Exception:
        pass 
    
    bs = ticker.balance_sheet
    inc = ticker.financials

    if bs.empty or inc.empty:
        raise ValueError(f"No financial data found for {ticker_symbol}")

    print(f"[{ticker_symbol}] Data fetched. Latest BS: {bs.columns[0]}")
    return bs, inc

def calculate_ratios_time_series(bs: pd.DataFrame, inc: pd.DataFrame) -> pd.DataFrame:
    """
    Calculates ratios using Average Equity/Assets where possible to match 
    flow (Income) with average stock (Balance Sheet).
    """
    # Strict alignment
    common_dates = bs.columns.intersection(inc.columns)
    if len(common_dates) == 0:
        raise ValueError("Balance Sheet and Income Statement have no matching dates.")

    dates_sorted = sorted(common_dates)
    results = []

    for i, date in enumerate(dates_sorted):
        bs_col = bs[date]
        inc_col = inc[date]
        
        # --- Data Extraction ---
        tot_assets = get_val(bs_col, "Total Assets")
        tot_equity = get_val(bs_col, "Stockholders Equity")
        
        # Debt Fallback Logic
        tot_debt = get_val(bs_col, "Total Debt")
        if pd.isna(tot_debt):
            lt_debt = get_val(bs_col, "Long Term Debt")
            curr_debt = get_val(bs_col, "Current Debt")
            parts = [d for d in [lt_debt, curr_debt] if pd.notna(d)]
            if parts:
                tot_debt = sum(parts)

        curr_assets = get_val(bs_col, "Current Assets")
        curr_liab = get_val(bs_col, "Current Liabilities")
        net_income = get_val(inc_col, "Net Income")

        # --- Average Stock Calculation ---
        avg_equity = tot_equity 
        avg_assets = tot_assets 
        
        if i > 0:
            prev_date = dates_sorted[i-1]
            prev_equity = get_val(bs[prev_date], "Stockholders Equity")
            prev_assets = get_val(bs[prev_date], "Total Assets")
            
            if pd.notna(prev_equity) and pd.notna(tot_equity):
                avg_equity = (prev_equity + tot_equity) / 2
            
            if pd.notna(prev_assets) and pd.notna(tot_assets):
                avg_assets = (prev_assets + tot_assets) / 2

        # --- Ratio Logic ---
        row: Dict[str, Union[pd.Timestamp, float]] = {"Date": date}  # type: ignore
        
        if pd.notna(curr_assets) and pd.notna(curr_liab) and curr_liab != 0:
            row["Current Ratio"] = curr_assets / curr_liab
        else:
            row["Current Ratio"] = np.nan

        if pd.notna(tot_debt) and pd.notna(tot_equity) and tot_equity != 0:
            row["Debt-to-Equity"] = tot_debt / tot_equity
        else:
            row["Debt-to-Equity"] = np.nan

        if pd.notna(net_income) and pd.notna(avg_equity) and avg_equity != 0:
            row["ROE"] = net_income / avg_equity
        else:
            row["ROE"] = np.nan

        if pd.notna(net_income) and pd.notna(avg_assets) and avg_assets != 0:
            row["ROA"] = net_income / avg_assets
        else:
            row["ROA"] = np.nan

        metrics = ["Current Ratio", "Debt-to-Equity", "ROE", "ROA"]
        if any(pd.notna(row.get(m)) for m in metrics):
            results.append(row)

    if not results:
        raise ValueError("Could not calculate any ratios.")

    df_ratios = pd.DataFrame(results).set_index("Date").sort_index()
    return df_ratios

def generate_summary_stats(data_dict: Dict[str, pd.DataFrame]):
    """
    Creates a summary table and prints it without mutating global state.
    """
    summary_rows = []
    
    for ticker, df in data_dict.items():
        # Correct Date-aware slicing
        recent = slice_history(df, CONFIG["years_to_analyse"])
        
        row = {
            "Ticker": ticker,
            "Avg ROE": recent["ROE"].mean(),
            "Avg ROA": recent["ROA"].mean(),
            "Max Leverage": recent["Debt-to-Equity"].max(),
            "Min Liquidity": recent["Current Ratio"].min()
        }
        summary_rows.append(row)
        
    summary_df = pd.DataFrame(summary_rows).set_index("Ticker")
    
    # Save raw numeric data
    out_dir = Path(CONFIG["save_dir"])
    out_dir.mkdir(exist_ok=True)
    summary_df.to_csv(out_dir / "summary_stats.csv")
    
    print("\n--- Risk Summary (Last 5 Years) ---")
    
    # Create a separate display dataframe for formatting
    display_df = summary_df.copy()
    
    def fmt_pct(x): 
        return f"{x:.2%}" if pd.notna(x) else "N/A"
    
    def fmt_x(x): 
        return f"{x:.2f}x" if pd.notna(x) else "N/A"

    display_df["Avg ROE"] = display_df["Avg ROE"].apply(fmt_pct)
    display_df["Avg ROA"] = display_df["Avg ROA"].apply(fmt_pct)
    display_df["Max Leverage"] = display_df["Max Leverage"].apply(fmt_x)
    display_df["Min Liquidity"] = display_df["Min Liquidity"].apply(fmt_x)
    
    print(display_df)

def plot_trend_comparison(data_dict: Dict[str, pd.DataFrame]):
    """
    Plots trends with Date-aware slicing and safe layout saving.
    """
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle(f"Multi-Year Competitor Analysis (Last {CONFIG['years_to_analyse']} Years)", fontsize=16)

    metrics = [
        ("ROE", "Profitability: ROE"),
        ("ROA", "Efficiency: ROA"),
        ("Debt-to-Equity", "Leverage: Debt-to-Equity"),
        ("Current Ratio", "Liquidity: Current Ratio")
    ]

    ax_flat = axes.flatten()

    for i, (metric, title) in enumerate(metrics):
        ax = ax_flat[i]
        is_percent = metric in ["ROE", "ROA"]

        # 1. Distinct Threshold Labels
        if metric == "ROE":
            ax.axhline(THRESHOLDS["roe_target"], color='green', ls=':', label="Target ROE (15%)")
        elif metric == "ROA":
            ax.axhline(THRESHOLDS["roa_target"], color='green', ls=':', label="Target ROA (5%)")
        elif metric == "Debt-to-Equity":
            ax.axhline(THRESHOLDS["debt_to_equity_high"], color='red', ls=':', label="Risk Limit (2.0x)")
        elif metric == "Current Ratio":
            ax.axhline(THRESHOLDS["current_ratio_min"], color='red', ls=':', label="Min Liq (1.0x)")

        # 2. Plot Lines
        for ticker, df in data_dict.items():
            # Correct Date-aware slicing
            df_slice = slice_history(df, CONFIG["years_to_analyse"])
            
            valid_data = df_slice[metric].dropna()
            if not valid_data.empty:
                ax.plot(valid_data.index, valid_data, marker='o', label=ticker, linewidth=2)

        # 3. Formatting
        ax.set_title(title)
        ax.grid(True, alpha=0.3)
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        
        if is_percent:
            ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))

        # Legend Outside
        handles, labels = ax.get_legend_handles_labels()
        by_label = dict(zip(labels, handles))
        ax.legend(by_label.values(), by_label.keys(), 
                  loc='upper left', bbox_to_anchor=(1, 1), fontsize='small')

    plt.tight_layout(rect=(0, 0.03, 1, 0.95))
    
    out_dir = Path(CONFIG["save_dir"])
    out_dir.mkdir(exist_ok=True)
    filename = out_dir / "trend_analysis_v3_4.png"
    
    # Use bbox_inches='tight' to prevent legend clipping
    plt.savefig(filename, dpi=CONFIG["img_dpi"], bbox_inches='tight')
    plt.close()
    print(f"\n[Chart] Saved to {filename}")

def save_consolidated_csv(data_dict: Dict[str, pd.DataFrame]):
    out_dir = Path(CONFIG["save_dir"])
    out_dir.mkdir(exist_ok=True)
    
    combined = pd.concat(data_dict.values(), axis=1, keys=data_dict.keys())
    combined.columns = [f"{ticker}_{metric}" for ticker, metric in combined.columns]
    
    combined.sort_index(inplace=True)
    combined.insert(0, "Year", pd.to_datetime(combined.index).year)
    
    combined.to_csv(out_dir / "combined_ratios.csv")
    print(f"[Data] Consolidated CSV saved.")

def main():
    competitors = ["KO", "PEP"]
    print(f"--- Strategic Financial Analysis Tool (v3.4) ---\n")
    
    analyzed_data = {}

    for ticker in competitors:
        try:
            bs, inc = fetch_financial_history(ticker)
            df_ratios = calculate_ratios_time_series(bs, inc)
            analyzed_data[ticker] = df_ratios
            print(f"  > {ticker} processed ({len(df_ratios)} years).")
        except Exception as e:
            print(f"  ! Error {ticker}: {e}")

    if len(analyzed_data) >= 2:
        save_consolidated_csv(analyzed_data)
        generate_summary_stats(analyzed_data)
        plot_trend_comparison(analyzed_data)
    else:
        print("Not enough data for comparison.")

if __name__ == "__main__":
    main()