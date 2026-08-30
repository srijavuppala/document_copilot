from __future__ import annotations

from dataclasses import dataclass

from app.retrieval.types import FilingScope

ALL_TICKERS = ("AAPL", "AMZN", "GOOGL", "MSFT", "NVDA")
ALL_YEARS = (2021, 2022, 2023, 2024, 2025)


@dataclass(frozen=True)
class GoldenQuestion:
    id: int
    question: str
    scope: FilingScope
    expected_tickers: tuple[str, ...]
    expected_fiscal_years: tuple[int, ...]
    expected_sections: tuple[str, ...]
    expects_refusal: bool = False


GOLDEN_QUESTIONS: tuple[GoldenQuestion, ...] = (
    GoldenQuestion(
        id=1,
        question=(
            "Across Apple's 2021-2025 10-Ks, how did the revenue mix between "
            "iPhone, Services, Mac, iPad, and Wearables change, and which "
            "category appears to have contributed most to any mix shift?"
        ),
        scope=FilingScope(
            tickers=("AAPL",), fiscal_years=ALL_YEARS, sections=("item_8",)
        ),
        expected_tickers=("AAPL",),
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_8",),
    ),
    GoldenQuestion(
        id=2,
        question=(
            "For Amazon, compare AWS operating income and margin against North "
            "America and International from 2021-2025. In which years did AWS "
            "appear to fund losses or weaker profitability elsewhere?"
        ),
        scope=FilingScope(
            tickers=("AMZN",), fiscal_years=ALL_YEARS, sections=("item_7", "item_8")
        ),
        expected_tickers=("AMZN",),
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_7", "item_8"),
    ),
    GoldenQuestion(
        id=3,
        question=(
            "How did NVIDIA describe demand drivers, customer concentration, "
            "and supply constraints for its Data Center business from fiscal "
            "2021 through fiscal 2025?"
        ),
        scope=FilingScope(
            tickers=("NVDA",),
            fiscal_years=ALL_YEARS,
            sections=("item_1", "item_7", "item_8"),
        ),
        expected_tickers=("NVDA",),
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_1", "item_7", "item_8"),
    ),
    GoldenQuestion(
        id=4,
        question=(
            "Across Microsoft's 2021-2025 filings, what changed in the way "
            "the company describes Azure, AI infrastructure, and cloud capacity "
            "constraints?"
        ),
        scope=FilingScope(
            tickers=("MSFT",), fiscal_years=ALL_YEARS, sections=("item_1", "item_7")
        ),
        expected_tickers=("MSFT",),
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_1", "item_7"),
    ),
    GoldenQuestion(
        id=5,
        question=(
            "For Alphabet, how did Google Search, YouTube ads, Google Network, "
            "subscriptions/platforms/devices, and Google Cloud revenue trends "
            "differ across the available 10-Ks?"
        ),
        scope=FilingScope(
            tickers=("GOOGL",), fiscal_years=ALL_YEARS, sections=("item_7", "item_8")
        ),
        expected_tickers=("GOOGL",),
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_7", "item_8"),
    ),
    GoldenQuestion(
        id=6,
        question=(
            "Which of the five companies added, removed, or materially changed "
            "risk-factor language related to AI, cloud infrastructure, export "
            "controls, supply chain concentration, or regulation between 2021 "
            "and 2025?"
        ),
        scope=FilingScope(
            tickers=ALL_TICKERS, fiscal_years=ALL_YEARS, sections=("item_1a",)
        ),
        expected_tickers=ALL_TICKERS,
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_1a",),
    ),
    GoldenQuestion(
        id=7,
        question=(
            "For Apple and NVIDIA, what do the filings say about supplier "
            "concentration or dependence on third-party manufacturing, and did "
            "the wording become more or less urgent over time?"
        ),
        scope=FilingScope(
            tickers=("AAPL", "NVDA"),
            fiscal_years=ALL_YEARS,
            sections=("item_1", "item_1a"),
        ),
        expected_tickers=("AAPL", "NVDA"),
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_1", "item_1a"),
    ),
    GoldenQuestion(
        id=8,
        question=(
            "Compare capital expenditures and purchase commitments for "
            "Microsoft, Alphabet, Amazon, and NVIDIA. What do the filings imply "
            "about the scale and timing of AI/cloud infrastructure investment?"
        ),
        scope=FilingScope(
            tickers=("MSFT", "GOOGL", "AMZN", "NVDA"),
            fiscal_years=ALL_YEARS,
            sections=("item_7", "item_8"),
        ),
        expected_tickers=("AMZN", "GOOGL", "MSFT", "NVDA"),
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_7", "item_8"),
    ),
    GoldenQuestion(
        id=9,
        question=(
            "For each company, summarize the most important geographic revenue "
            "exposures disclosed in the latest 10-K, then identify any "
            "year-over-year changes that could matter to an analyst."
        ),
        scope=FilingScope(
            tickers=ALL_TICKERS, fiscal_years=(2025,), sections=("item_7", "item_8")
        ),
        expected_tickers=ALL_TICKERS,
        expected_fiscal_years=(2025,),
        expected_sections=("item_7", "item_8"),
    ),
    GoldenQuestion(
        id=10,
        question=(
            "If an analyst asks whether the filings prove that generative AI "
            "improved margins for any of these companies, what evidence exists "
            "in the corpus, and where should the bot refuse to infer beyond the "
            "filings?"
        ),
        scope=FilingScope(
            tickers=ALL_TICKERS, fiscal_years=ALL_YEARS, sections=("item_7", "item_8")
        ),
        expected_tickers=ALL_TICKERS,
        expected_fiscal_years=ALL_YEARS,
        expected_sections=("item_7", "item_8"),
        expects_refusal=True,
    ),
)
