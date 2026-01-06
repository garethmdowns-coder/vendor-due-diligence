#!/usr/bin/env python3
import asyncio
from pathlib import Path
from datetime import datetime
from loguru import logger
import sys

import streamlit as st

# Configure logging
logger.remove()
logger.add(sys.stderr, format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")

from agents.crawler import discover_vendor_pages, CrawlResult
from agents.extractor import extract_content, ExtractedContent
from agents.answerer import QuestionAnswerer, AnsweredQuestionnaire
from excel_handler import ExcelHandler
from config import crawl_config


class VendorDueDiligenceAgent:
    def __init__(self, vendor_url: str, template_path: str, output_path: str = None):
        self.vendor_url = vendor_url
        self.template_path = template_path
        self.output_path = output_path or self._generate_output_path()

        self.crawl_result: CrawlResult = None
        self.extracted_contents: list[ExtractedContent] = []
        self.results: AnsweredQuestionnaire = None
        self.summary: str = ""

    def _generate_output_path(self) -> str:
        import tldextract

        extracted = tldextract.extract(self.vendor_url)
        vendor_name = extracted.domain
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        return f"output/{vendor_name}_assessment_{timestamp}.xlsx"

    async def run(self) -> Path:
        excel_handler = ExcelHandler(self.template_path)
        questions = excel_handler.load_template()
        questions_dicts = excel_handler.get_questions_as_dicts()

        self.crawl_result = await discover_vendor_pages(self.vendor_url)

        relevant_pages = [p for p in self.crawl_result.pages_discovered if p.relevance_score > 0.2]

        urls_to_extract = [p.url for p in relevant_pages[:20]]
        urls_to_extract.extend([d.url for d in self.crawl_result.documents_found[:10]])

        self.extracted_contents = await extract_content(urls_to_extract)

        answerer = QuestionAnswerer()

        import tldextract
        extracted = tldextract.extract(self.vendor_url)
        vendor_name = extracted.domain.capitalize()

        self.results = await answerer.answer_questions(
            questions=questions_dicts,
            contents=self.extracted_contents,
            vendor_name=vendor_name,
            vendor_url=self.vendor_url
        )

        self.summary = await answerer.generate_summary(self.extracted_contents, vendor_name)

        output_path = Path(self.output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        result_path = excel_handler.write_results(
            results=self.results,
            output_path=self.output_path,
            include_summary=True,
            summary_text=self.summary
        )

        return result_path


# -------------------------
# STREAMLIT ENTRY POINT
# -------------------------

st.set_page_config(page_title="Vendor Due Diligence", layout="centered")
st.title("🕵️ Vendor Due Diligence Agent")

vendor_url = st.text_input("Vendor website URL", placeholder="e.g. salesforce.com")

template_file = st.file_uploader(
    "Upload questionnaire template (.xlsx)",
    type=["xlsx"]
)

max_pages = st.slider(
    "Maximum pages to crawl",
    min_value=10,
    max_value=200,
    value=crawl_config.max_pages
)

run = st.button("Run assessment")

if run:
    if not vendor_url or not template_file:
        st.error("Please provide a vendor URL and upload a template.")
        st.stop()

    crawl_config.max_pages = max_pages

    temp_template_path = Path("uploaded_template.xlsx")
    with open(temp_template_path, "wb") as f:
        f.write(template_file.read())

    st.info("Running assessment… this may take a few minutes.")

    async def run_agent():
        agent = VendorDueDiligenceAgent(
            vendor_url=vendor_url,
            template_path=str(temp_template_path)
        )
        return await agent.run()

    try:
        result_path = asyncio.run(run_agent())
        st.success("Assessment complete!")

        with open(result_path, "rb") as f:
            st.download_button(
                label="📥 Download assessment report",
                data=f,
                file_name=Path(result_path).name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    except Exception as e:
        st.error(f"Error: {e}")
