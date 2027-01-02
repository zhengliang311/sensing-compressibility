"""Build Table 1 and Supplementary Tables 1–8 from the archived JSON files."""
import sys
from contextlib import redirect_stdout
from io import StringIO
sys.dont_write_bytecode = True

from ledger import TABLES, figure_metrics
import score_tables
import portfolio_tables
import economics_table


if __name__ == "__main__":
    TABLES.mkdir(exist_ok=True)
    with redirect_stdout(StringIO()) as log:
        score_tables.generate()
        portfolio_tables.generate()
        economics_table.generate()
        figure_metrics()
    metrics = log.getvalue()
    (TABLES / "figure_table_metrics.txt").write_text(metrics, encoding="utf-8")
    print(metrics, end="")
