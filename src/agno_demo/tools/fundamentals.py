"""agno's Yahoo toolkit, with the ticker of the run (Fundamentals Analyst tools)."""

from agno.run.base import RunContext
from agno.tools.yfinance import YFinanceTools

from agno_demo.tools.run_ticker import run_symbol


# agno fills run_context and leaves it out of the schema that the model sees. The docstrings
# go to the model: they are agno's own, and they do not name it.
class RunFundamentalsTools(YFinanceTools):
    def get_stock_fundamentals(self, symbol: str, run_context: RunContext | None = None) -> str:
        """Use this function to get fundamental data for a given stock symbol yfinance API.

        Args:
            symbol (str): The stock symbol.
        """
        return super().get_stock_fundamentals(
            run_symbol("get_stock_fundamentals", symbol, run_context)
        )

    def get_analyst_recommendations(
        self, symbol: str, run_context: RunContext | None = None
    ) -> str:
        """Use this function to get analyst recommendations for a given stock symbol.

        Args:
            symbol (str): The stock symbol.
        """
        symbol = run_symbol("get_analyst_recommendations", symbol, run_context)
        result = super().get_analyst_recommendations(symbol)
        # agno's JSON has only periods and counts. Its error text already names the company.
        if not result.startswith("{"):
            return result
        return f"Analyst recommendations for {symbol}:\n{result}"
