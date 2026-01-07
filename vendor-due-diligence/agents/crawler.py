#!/usr/bin/env python3
"""
Web crawler agent for vendor due diligence.

Discovers and prioritizes vendor security/privacy-related pages.
"""

import asyncio
import aiohttp
from dataclasses import dataclass, field
from typing import List, Set, Optional
from urllib.parse import urljoin, urlparse, quote, unquote
from bs4 import BeautifulSoup
import re
from loguru import logger
import time
from pathlib import Path


@dataclass
class PageInfo:
    """Information about a discovered page."""
    url: str
    title: str = ""
    relevance_score: float = 0.0
    depth: int = 0
    content_type: str = "text/html"
    size_bytes: Optional[int] = None
    found_links: List[str] = field(default_factory=list)


@dataclass
class DocumentInfo:
    """Information about a discovered document (PDF, etc.)."""
    url: str
    title: str = ""
    doc_type: str = "pdf"
    size_bytes: Optional[int] = None
    parent_page: str = ""


@dataclass
class CrawlResult:
    """Results of the crawling process."""
    vendor_url: str
    pages_discovered: List[PageInfo] = field(default_factory=list)
    documents_found: List[DocumentInfo] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    total_crawl_time: float = 0.0


class VendorCrawler:
    """
    Intelligent web crawler for vendor due diligence.

    Discovers and prioritizes security/privacy-related pages.
    """

    # Priority URL patterns (higher score = more relevant)
    PRIORITY_PATTERNS = {
        r'/(trust|security|privacy|legal|compliance|safety)': 3.0,
        r'/(data.*protection|dpa|gdpr|ccpa)': 2.5,
        r'/(terms|policy|policies|agreement)': 2.0,
        r'/(soc|iso|certification|audit|pen.*test)': 2.5,
        r'/(incident|breach|response)': 2.0,
        r'/(subprocessor|vendor|supplier)': 1.5,
        r'/(contact|support|help)': 1.0,
    }

    # Relevance keywords for content scoring
    RELEVANCE_KEYWORDS = {
        'high': ['soc 2', 'iso 27001', 'gdpr', 'ccpa', 'data protection', 'privacy policy',
                'security', 'compliance', 'audit', 'certification', 'penetration test',
                'vulnerability', 'incident response', 'data processing', 'subprocessor'],
        'medium': ['terms of service', 'legal', 'agreement', 'policy', 'encryption',
                  'backup', 'disaster recovery', 'business continuity', 'uptime'],
        'low': ['contact', 'support', 'help', 'about', 'company']
    }

    # Common document extensions to look for
    DOC_EXTENSIONS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx'}

    def __init__(self, max_pages=50, max_depth=3, rate_limit=1.0):
        self.max_pages = max_pages
        self.max_depth = max_depth
        self.rate_limit = rate_limit
        self.session = None
        self.visited_urls: Set[str] = set()
        self.discovered_pages: List[PageInfo] = []
        self.discovered_docs: List[DocumentInfo] = []
        self.errors: List[str] = []

    async def discover_vendor_pages(self, vendor_url: str) -> CrawlResult:
        """
        Main entry point for discovering vendor pages.

        Args:
            vendor_url: Base vendor URL (e.g., 'salesforce.com')

        Returns:
            CrawlResult with discovered pages and documents
        """
        start_time = time.time()

        # Normalize vendor URL
        if not vendor_url.startswith(('http://', 'https://')):
            vendor_url = f'https://{vendor_url}'

        logger.info(f"Starting crawl of {vendor_url}")

        # Create session with appropriate headers
        timeout = aiohttp.ClientTimeout(total=30)
        headers = {
            'User-Agent': 'Mozilla/5.0 (compatible; VendorDueDiligenceBot/1.0)',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        }

        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            self.session = session

            # Start with the homepage
            await self._crawl_page(vendor_url, depth=0)

            # Continue crawling until we hit limits
            queue = [(vendor_url, 0)]
            processed = 0

            while queue and processed < self.max_pages:
                current_url, depth = queue.pop(0)

                if current_url in self.visited_urls or depth > self.max_depth:
                    continue

                page_info = await self._crawl_page(current_url, depth)
                if page_info:
                    # Add discovered links to queue
                    for link in page_info.found_links:
                        if link not in self.visited_urls:
                            queue.append((link, depth + 1))

                    # Sort queue by relevance score (highest first)
                    queue.sort(key=lambda x: self._estimate_url_relevance(x[0]), reverse=True)

                processed += 1

                # Rate limiting
                await asyncio.sleep(self.rate_limit)

        crawl_time = time.time() - start_time

        # Sort results by relevance
        self.discovered_pages.sort(key=lambda p: p.relevance_score, reverse=True)

        logger.info(f"Crawl complete: {len(self.discovered_pages)} pages, "
                   f"{len(self.discovered_docs)} documents in {crawl_time:.1f}s")

        return CrawlResult(
            vendor_url=vendor_url,
            pages_discovered=self.discovered_pages,
            documents_found=self.discovered_docs,
            errors=self.errors,
            total_crawl_time=crawl_time
        )

    async def _crawl_page(self, url: str, depth: int) -> Optional[PageInfo]:
        """Crawl a single page and extract information."""
        if url in self.visited_urls:
            return None

        self.visited_urls.add(url)

        try:
            async with self.session.get(url) as response:
                if response.status != 200:
                    self.errors.append(f"HTTP {response.status} for {url}")
                    return None

                content_type = response.headers.get('Content-Type', '').lower()
                content_length = response.headers.get('Content-Length')
                size_bytes = int(content_length) if content_length else None

                # Handle documents separately
                if any(ext in url.lower() for ext in self.DOC_EXTENSIONS):
                    doc_info = DocumentInfo(
                        url=url,
                        title=Path(url).name,
                        doc_type=Path(url).suffix[1:] if Path(url).suffix else 'unknown',
                        size_bytes=size_bytes
                    )
                    self.discovered_docs.append(doc_info)
                    logger.debug(f"Found document: {url}")
                    return None

                # Only process HTML content
                if 'text/html' not in content_type:
                    return None

                html = await response.text()
                soup = BeautifulSoup(html, 'html.parser')

                # Extract page information
                title = soup.title.string.strip() if soup.title else ""

                # Calculate relevance score
                relevance_score = self._calculate_relevance_score(url, title, soup)

                # Find links
                links = self._extract_links(soup, url)

                page_info = PageInfo(
                    url=url,
                    title=title,
                    relevance_score=relevance_score,
                    depth=depth,
                    content_type=content_type,
                    size_bytes=size_bytes,
                    found_links=links
                )

                self.discovered_pages.append(page_info)
                logger.debug(f"Crawled: {url} (score: {relevance_score:.2f})")

                return page_info

        except Exception as e:
            error_msg = f"Error crawling {url}: {str(e)}"
            self.errors.append(error_msg)
            logger.warning(error_msg)
            return None

    def _calculate_relevance_score(self, url: str, title: str, soup: BeautifulSoup) -> float:
        """Calculate how relevant a page is for due diligence."""
        score = 0.0

        # URL pattern scoring
        url_lower = url.lower()
        for pattern, pattern_score in self.PRIORITY_PATTERNS.items():
            if re.search(pattern, url_lower):
                score += pattern_score

        # Content-based scoring
        text_content = soup.get_text().lower()
        title_lower = title.lower()

        # High-value keywords
        for keyword in self.RELEVANCE_KEYWORDS['high']:
            count = text_content.count(keyword) + title_lower.count(keyword) * 2
            score += count * 0.5

        # Medium-value keywords
        for keyword in self.RELEVANCE_KEYWORDS['medium']:
            count = text_content.count(keyword) + title_lower.count(keyword) * 2
            score += count * 0.3

        # Low-value keywords
        for keyword in self.RELEVANCE_KEYWORDS['low']:
            count = text_content.count(keyword) + title_lower.count(keyword) * 2
            score += count * 0.1

        # Boost for security-specific elements
        if soup.find(string=re.compile(r'(soc\s*2|iso\s*27001)', re.IGNORECASE)):
            score += 2.0

        if soup.find(string=re.compile(r'(gdpr|ccpa|data\s+protection)', re.IGNORECASE)):
            score += 1.5

        # Look for certification badges/logos
        if soup.find('img', src=re.compile(r'(soc|iso|aicpa)', re.IGNORECASE)):
            score += 1.0

        return score

    def _estimate_url_relevance(self, url: str) -> float:
        """Quick relevance estimation based on URL only."""
        score = 0.0
        url_lower = url.lower()

        for pattern, pattern_score in self.PRIORITY_PATTERNS.items():
            if re.search(pattern, url_lower):
                score += pattern_score

        return score

    def _extract_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Extract relevant links from a page."""
        links = []
        base_domain = urlparse(base_url).netloc

       # Extract base registered domain (handles www. and subdomains)
        import tldextract
        base_extracted = tldextract.extract(base_url)
        base_registered_domain = f"{base_extracted.domain}.{base_extracted.suffix}"
        
        for link in soup.find_all('a', href=True):
            href = link['href']
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)

            # Only follow links on the same registered domain (allows subdomains)
            link_extracted = tldextract.extract(full_url)
            link_registered_domain = f"{link_extracted.domain}.{link_extracted.suffix}"
            if link_registered_domain != base_registered_domain:
                continue

            # Skip common non-content URLs
            if any(skip in href.lower() for skip in ['#', 'javascript:', 'mailto:', 'tel:']):
                continue

            # Clean up the URL
            clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            if parsed.query and 'page=' not in parsed.query:  # Keep some query params
                clean_url += f"?{parsed.query}"

            if clean_url not in links and clean_url != base_url:
                links.append(clean_url)

        # Look for document links specifically
        for link in soup.find_all('a', href=True):
            href = link['href']
            if any(ext in href.lower() for ext in self.DOC_EXTENSIONS):
                doc_url = urljoin(base_url, href)
                if doc_url not in [d.url for d in self.discovered_docs]:
                    doc_info = DocumentInfo(
                        url=doc_url,
                        title=link.get_text().strip() or Path(href).name,
                        doc_type=Path(href).suffix[1:] if Path(href).suffix else 'unknown',
                        parent_page=base_url
                    )
                    self.discovered_docs.append(doc_info)
                    logger.debug(f"Found linked document: {doc_url}")

        return links


async def discover_vendor_pages(vendor_url: str) -> CrawlResult:
    """
    Convenience function for discovering vendor pages.

    Args:
        vendor_url: Base vendor URL

    Returns:
        CrawlResult with discovered pages and documents
    """
    from config import crawl_config

    crawler = VendorCrawler(
        max_pages=crawl_config.max_pages,
        max_depth=crawl_config.max_depth,
        rate_limit=crawl_config.rate_limit
    )

    return await crawler.discover_vendor_pages(vendor_url)
