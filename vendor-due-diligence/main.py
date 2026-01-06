#!/usr/bin/env python3
"""
Vendor Due Diligence Agent

An AI-powered tool for automating open source vendor due diligence assessments.

Usage:
    python main.py <vendor_url> <questionnaire.xlsx> [--output <output.xlsx>]
    
Example:
    python main.py salesforce.com templates/security_ddq.xlsx --output results/salesforce_assessment.xlsx
"""
import asyncio
import argparse
from pathlib import Path
from datetime import datetime
from loguru import logger
import sys

# Configure logging
logger.remove()
logger.add(sys.stderr, format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")

from agents.crawler import discover_vendor_pages, CrawlResult
from agents.extractor import extract_content, ExtractedContent
from agents.answerer import QuestionAnswerer, AnsweredQuestionnaire
from excel_handler import ExcelHandler
from config import crawl_config


class VendorDueDiligenceAgent:
    """
    Main orchestrator for vendor due diligence assessments.
    
    This agent:
    1. Crawls the vendor website to discover relevant pages
    2. Extracts content from those pages
    3. Uses Claude to answer questionnaire questions
    4. Generates a completed assessment report
    """
    
    def __init__(self, vendor_url: str, template_path: str, output_path: str = None):
        self.vendor_url = vendor_url
        self.template_path = template_path
        self.output_path = output_path or self._generate_output_path()
        
        self.crawl_result: CrawlResult = None
        self.extracted_contents: list[ExtractedContent] = []
        self.results: AnsweredQuestionnaire = None
        self.summary: str = ""
    
    def _generate_output_path(self) -> str:
        """Generate output filename based on vendor and date"""
        from urllib.parse import urlparse
        import tldextract
        
        extracted = tldextract.extract(self.vendor_url)
        vendor_name = extracted.domain
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        
        return f"output/{vendor_name}_assessment_{timestamp}.xlsx"
    
    async def run(self) -> Path:
        """
        Run the complete due diligence process.
        
        Returns:
            Path to the completed assessment Excel file
        """
        logger.info("=" * 60)
        logger.info("VENDOR DUE DILIGENCE AGENT")
        logger.info("=" * 60)
        logger.info(f"Vendor URL: {self.vendor_url}")
        logger.info(f"Template: {self.template_path}")
        logger.info(f"Output: {self.output_path}")
        logger.info("=" * 60)
        
        # Step 1: Load questionnaire template
        logger.info("\n📋 STEP 1: Loading questionnaire template...")
        excel_handler = ExcelHandler(self.template_path)
        questions = excel_handler.load_template()
        questions_dicts = excel_handler.get_questions_as_dicts()
        logger.info(f"   Loaded {len(questions)} questions")
        
        # Step 2: Crawl vendor website
        logger.info("\n🕷️  STEP 2: Crawling vendor website...")
        self.crawl_result = await discover_vendor_pages(self.vendor_url)
        
        relevant_pages = [p for p in self.crawl_result.pages_discovered if p.relevance_score > 0.2]
        logger.info(f"   Found {len(self.crawl_result.pages_discovered)} pages total")
        logger.info(f"   {len(relevant_pages)} pages appear relevant")
        logger.info(f"   {len(self.crawl_result.documents_found)} documents discovered")
        
        # Step 3: Extract content from relevant pages
        logger.info("\n📥 STEP 3: Extracting content from relevant sources...")
        
        # Get URLs to extract (top relevant pages + documents)
        urls_to_extract = [p.url for p in relevant_pages[:20]]  # Top 20 pages
        urls_to_extract.extend([d.url for d in self.crawl_result.documents_found[:10]])  # Top 10 docs
        
        self.extracted_contents = await extract_content(urls_to_extract)
        logger.info(f"   Successfully extracted content from {len(self.extracted_contents)} sources")
        
        # Show certifications found
        all_certs = set()
        for content in self.extracted_contents:
            all_certs.update(content.certifications_mentioned)
        if all_certs:
            logger.info(f"   Certifications identified: {', '.join(sorted(all_certs))}")
        
        # Step 4: Answer questions using Claude
        logger.info("\n🤖 STEP 4: Analysing content and answering questions...")
        
        answerer = QuestionAnswerer()
        
        # Extract vendor name from URL
        import tldextract
        extracted = tldextract.extract(self.vendor_url)
        vendor_name = extracted.domain.capitalize()
        
        self.results = await answerer.answer_questions(
            questions=questions_dicts,
            contents=self.extracted_contents,
            vendor_name=vendor_name,
            vendor_url=self.vendor_url
        )
        
        logger.info(f"   Answered {self.results.questions_answered}/{self.results.questions_total} questions")
        
        # Step 5: Generate executive summary
        logger.info("\n📊 STEP 5: Generating executive summary...")
        self.summary = await answerer.generate_summary(self.extracted_contents, vendor_name)
        
        # Step 6: Write results to Excel
        logger.info("\n📝 STEP 6: Writing results to Excel...")
        
        # Ensure output directory exists
        output_path = Path(self.output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        result_path = excel_handler.write_results(
            results=self.results,
            output_path=self.output_path,
            include_summary=True,
            summary_text=self.summary
        )
        
        # Final summary
        logger.info("\n" + "=" * 60)
        logger.info("✅ ASSESSMENT COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Vendor: {vendor_name}")
        logger.info(f"Questions answered: {self.results.questions_answered}/{self.results.questions_total}")
        
        # Confidence breakdown
        confidence_counts = {}
        for answer in self.results.answers:
            confidence_counts[answer.confidence] = confidence_counts.get(answer.confidence, 0) + 1
        logger.info(f"Confidence breakdown: {confidence_counts}")
        
        logger.info(f"\nOutput file: {result_path}")
        logger.info("=" * 60)
        
        return result_path


async def main():
    parser = argparse.ArgumentParser(
        description="AI-powered vendor due diligence agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python main.py salesforce.com templates/security_ddq.xlsx
    python main.py stripe.com templates/privacy_assessment.xlsx --output results/stripe.xlsx
        """
    )
    
    parser.add_argument(
        'vendor_url',
        help='Vendor website URL (e.g., salesforce.com)'
    )
    
    parser.add_argument(
        'template',
        help='Path to Excel questionnaire template'
    )
    
    parser.add_argument(
        '--output', '-o',
        help='Output file path (default: auto-generated)',
        default=None
    )
    
    parser.add_argument(
        '--max-pages',
        type=int,
        help=f'Maximum pages to crawl (default: {crawl_config.max_pages})',
        default=crawl_config.max_pages
    )
    
    args = parser.parse_args()
    
    # Update config if needed
    crawl_config.max_pages = args.max_pages
    
    # Validate template exists
    if not Path(args.template).exists():
        logger.error(f"Template file not found: {args.template}")
        sys.exit(1)
    
    # Run the agent
    agent = VendorDueDiligenceAgent(
        vendor_url=args.vendor_url,
        template_path=args.template,
        output_path=args.output
    )
    
    try:
        result_path = await agent.run()
        print(f"\n✅ Assessment complete: {result_path}")
    except KeyboardInterrupt:
        logger.warning("\n⚠️  Process interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n❌ Error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
