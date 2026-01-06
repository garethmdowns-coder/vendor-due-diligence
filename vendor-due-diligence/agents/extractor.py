#!/usr/bin/env python3
"""
Content extraction agent for vendor due diligence.

Extracts and structures content from discovered web pages and documents.
"""

import asyncio
import aiohttp
from dataclasses import dataclass, field
from typing import List, Dict, Set, Optional, Any
import re
from bs4 import BeautifulSoup
from loguru import logger
import time
import io
from urllib.parse import urlparse
from pathlib import Path


@dataclass
class ExtractedContent:
    """Structured content extracted from a web page or document."""
    url: str
    title: str
    content_type: str  # 'webpage', 'pdf', 'document'
    main_content: str
    tables: List[Dict[str, Any]] = field(default_factory=list)
    certifications_mentioned: Set[str] = field(default_factory=set)
    key_dates: Dict[str, str] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    extraction_errors: List[str] = field(default_factory=list)
    content_length: int = 0


class ContentExtractor:
    """
    Intelligent content extractor for vendor documentation.

    Extracts structured information from web pages and documents.
    """

    # Common certification patterns
    CERTIFICATION_PATTERNS = {
        r'soc\s*2(?:\s+type\s*[i12])?': 'SOC 2',
        r'iso\s*27001': 'ISO 27001',
        r'iso\s*9001': 'ISO 9001',
        r'pci\s*dss': 'PCI DSS',
        r'hipaa': 'HIPAA',
        r'gdpr': 'GDPR',
        r'ccpa': 'CCPA',
        r'ferpa': 'FERPA',
        r'fisma': 'FISMA',
        r'fedramp': 'FedRAMP',
        r'cloud\s*security\s*alliance': 'CSA',
        r'csa\s*star': 'CSA STAR',
        r'aicpa': 'AICPA'
    }

    # Date patterns
    DATE_PATTERNS = {
        'last_updated': [
            r'last\s+updated:?\s*([a-z]+ \d{1,2},?\s*\d{4})',
            r'updated\s*([a-z]+ \d{4})',
            r'effective\s*date:?\s*([a-z]+ \d{1,2},?\s*\d{4})'
        ],
        'effective_date': [
            r'effective\s*(?:date)?:?\s*([a-z]+ \d{1,2},?\s*\d{4})',
            r'effective\s+([a-z]+ \d{4})'
        ],
        'audit_date': [
            r'audit\s*(?:date|period)?:?\s*([a-z]+ \d{1,2},?\s*\d{4})',
            r'audited\s*([a-z]+ \d{4})'
        ]
    }

    def __init__(self):
        self.session = None

    async def extract_content(self, urls: List[str]) -> List[ExtractedContent]:
        """
        Extract content from a list of URLs.

        Args:
            urls: List of URLs to extract content from

        Returns:
            List of ExtractedContent objects
        """
        extracted_contents = []

        timeout = aiohttp.ClientTimeout(total=60)  # Longer timeout for documents
        headers = {
            'User-Agent': 'Mozilla/5.0 (compatible; VendorDueDiligenceBot/1.0)',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        }

        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            self.session = session

            # Process URLs with some parallelism
            semaphore = asyncio.Semaphore(5)  # Limit concurrent requests
            tasks = [self._extract_single_url(semaphore, url) for url in urls]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, ExtractedContent):
                    extracted_contents.append(result)
                elif isinstance(result, Exception):
                    logger.warning(f"Extraction failed: {str(result)}")

        logger.info(f"Successfully extracted content from {len(extracted_contents)}/{len(urls)} URLs")
        return extracted_contents

    async def _extract_single_url(self, semaphore: asyncio.Semaphore, url: str) -> Optional[ExtractedContent]:
        """Extract content from a single URL with rate limiting."""
        async with semaphore:
            try:
                return await self._do_extract_url(url)
            except Exception as e:
                logger.warning(f"Failed to extract {url}: {str(e)}")
                return None
            finally:
                # Small delay between requests
                await asyncio.sleep(0.5)

    async def _do_extract_url(self, url: str) -> ExtractedContent:
        """Actually extract content from URL."""
        logger.debug(f"Extracting content from: {url}")

        async with self.session.get(url) as response:
            if response.status != 200:
                raise Exception(f"HTTP {response.status} for {url}")

            content_type = response.headers.get('Content-Type', '').lower()
            content = await response.read()

            # Determine content type
            if 'application/pdf' in content_type or url.lower().endswith('.pdf'):
                return await self._extract_pdf_content(url, content)
            elif 'text/html' in content_type:
                return await self._extract_html_content(url, content.decode('utf-8', errors='ignore'))
            else:
                # Try to extract as text
                text_content = content.decode('utf-8', errors='ignore')
                return self._create_basic_extracted_content(url, text_content, 'document')

    async def _extract_html_content(self, url: str, html: str) -> ExtractedContent:
        """Extract content from HTML page."""
        soup = BeautifulSoup(html, 'html.parser')

        # Remove script and style elements
        for script in soup(["script", "style", "nav", "header", "footer"]):
            script.decompose()

        # Extract title
        title = soup.title.string.strip() if soup.title else Path(url).name

        # Extract main content
        main_content = self._extract_main_text(soup)

        # Extract tables
        tables = self._extract_tables(soup)

        # Find certifications
        certifications = self._find_certifications(main_content)

        # Extract dates
        dates = self._extract_dates(main_content)

        # Additional metadata
        metadata = {
            'page_title': title,
            'meta_description': self._get_meta_description(soup),
            'word_count': len(main_content.split()),
            'table_count': len(tables),
            'certification_count': len(certifications)
        }

        extracted = ExtractedContent(
            url=url,
            title=title,
            content_type='webpage',
            main_content=main_content,
            tables=tables,
            certifications_mentioned=certifications,
            key_dates=dates,
            metadata=metadata,
            content_length=len(main_content)
        )

        logger.debug(f"Extracted HTML: {len(main_content)} chars, "
                    f"{len(tables)} tables, {len(certifications)} certs")

        return extracted

    async def _extract_pdf_content(self, url: str, pdf_content: bytes) -> ExtractedContent:
        """Extract content from PDF document."""
        try:
            # For now, create a placeholder - PDF extraction requires additional libraries
            text = f"[PDF Document: {Path(url).name}]\n\nPDF extraction not implemented yet. "
            text += "This would typically extract text using libraries like PyPDF2 or pdfplumber."

            return ExtractedContent(
                url=url,
                title=Path(url).name,
                content_type='pdf',
                main_content=text,
                metadata={'file_size': len(pdf_content)},
                content_length=len(text)
            )

        except Exception as e:
            error_msg = f"PDF extraction failed: {str(e)}"
            return ExtractedContent(
                url=url,
                title=Path(url).name,
                content_type='pdf',
                main_content=f"[Error extracting PDF: {error_msg}]",
                extraction_errors=[error_msg],
                content_length=0
            )

    def _create_basic_extracted_content(self, url: str, content: str, content_type: str) -> ExtractedContent:
        """Create basic extracted content structure."""
        # Find certifications in raw text
        certifications = self._find_certifications(content)

        # Extract dates
        dates = self._extract_dates(content)

        return ExtractedContent(
            url=url,
            title=Path(url).name,
            content_type=content_type,
            main_content=content[:10000],  # Limit content length
            certifications_mentioned=certifications,
            key_dates=dates,
            content_length=len(content)
        )

    def _extract_main_text(self, soup: BeautifulSoup) -> str:
        """Extract main text content from HTML."""
        # Look for main content areas first
        main_selectors = [
            'main', 'article', '[role="main"]',
            '.content', '.main-content', '.page-content',
            '#content', '#main', '#main-content'
        ]

        main_content = None
        for selector in main_selectors:
            main_element = soup.select_one(selector)
            if main_element:
                main_content = main_element.get_text(strip=True, separator=' ')
                break

        # Fallback to body content
        if not main_content or len(main_content) < 200:
            main_content = soup.get_text(strip=True, separator=' ')

        # Clean up the text
        main_content = re.sub(r'\s+', ' ', main_content)
        main_content = re.sub(r'[^\w\s.,;:!?()\-\'\"\/&%$#@]', '', main_content)

        return main_content

    def _extract_tables(self, soup: BeautifulSoup) -> List[Dict[str, Any]]:
        """Extract structured table data."""
        tables = []

        for i, table in enumerate(soup.find_all('table')):
            table_data = {
                'id': i,
                'headers': [],
                'rows': [],
                'caption': ''
            }

            # Extract caption
            caption = table.find('caption')
            if caption:
                table_data['caption'] = caption.get_text(strip=True)

            # Extract headers
            header_row = table.find('tr')
            if header_row:
                headers = header_row.find_all(['th', 'td'])
                table_data['headers'] = [h.get_text(strip=True) for h in headers]

            # Extract data rows
            for row in table.find_all('tr')[1:]:  # Skip header row
                cells = row.find_all(['td', 'th'])
                row_data = [cell.get_text(strip=True) for cell in cells]
                if row_data:  # Only add non-empty rows
                    table_data['rows'].append(row_data)

            # Only include tables with actual data
            if table_data['headers'] or table_data['rows']:
                tables.append(table_data)

        return tables

    def _find_certifications(self, text: str) -> Set[str]:
        """Find security certifications mentioned in text."""
        certifications = set()
        text_lower = text.lower()

        for pattern, cert_name in self.CERTIFICATION_PATTERNS.items():
            if re.search(pattern, text_lower):
                certifications.add(cert_name)

        return certifications

    def _extract_dates(self, text: str) -> Dict[str, str]:
        """Extract key dates from text."""
        dates = {}
        text_lower = text.lower()

        for date_type, patterns in self.DATE_PATTERNS.items():
            for pattern in patterns:
                match = re.search(pattern, text_lower)
                if match:
                    dates[date_type] = match.group(1).strip()
                    break

        return dates

    def _get_meta_description(self, soup: BeautifulSoup) -> str:
        """Extract meta description."""
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc:
            return meta_desc.get('content', '').strip()
        return ''


async def extract_content(urls: List[str]) -> List[ExtractedContent]:
    """
    Convenience function for extracting content from URLs.

    Args:
        urls: List of URLs to extract content from

    Returns:
        List of ExtractedContent objects
    """
    extractor = ContentExtractor()
    return await extractor.extract_content(urls)