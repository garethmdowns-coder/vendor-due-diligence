#!/usr/bin/env python3
"""
Configuration settings for vendor due diligence agent.

Centralizes crawling, extraction, and processing settings.
"""

from dataclasses import dataclass
from typing import List, Set


@dataclass
class CrawlConfig:
    """Configuration for web crawling."""

    # Crawling limits
    max_pages: int = 50
    max_depth: int = 3
    rate_limit: float = 1.0  # Seconds between requests

    # Priority URL patterns (added to default patterns)
    priority_paths: List[str] = None

    # Relevance keywords (added to default keywords)
    relevance_keywords: List[str] = None

    # User agent string
    user_agent: str = "Mozilla/5.0 (compatible; VendorDueDiligenceBot/1.0)"

    # Request timeout
    request_timeout: int = 30

    # Maximum concurrent requests
    max_concurrent_requests: int = 5

    def __post_init__(self):
        """Initialize default values for lists."""
        if self.priority_paths is None:
            self.priority_paths = []
        if self.relevance_keywords is None:
            self.relevance_keywords = []


@dataclass
class ExtractionConfig:
    """Configuration for content extraction."""

    # Maximum content length per page (characters)
    max_content_length: int = 10000

    # Maximum number of tables to extract per page
    max_tables_per_page: int = 5

    # Enable PDF extraction (requires additional libraries)
    enable_pdf_extraction: bool = False

    # Content extraction timeout
    extraction_timeout: int = 60


@dataclass
class AIConfig:
    """Configuration for AI processing."""

    # Claude model to use
    model_name: str = "claude-3-5-sonnet-20241022"

    # Maximum tokens per API request
    max_tokens: int = 4000

    # Batch size for processing questions
    question_batch_size: int = 5

    # Pause between API calls (seconds)
    api_rate_limit: float = 1.0

    # Maximum context length for content
    max_context_length: int = 15000


@dataclass
class OutputConfig:
    """Configuration for output formatting."""

    # Default output directory
    default_output_dir: str = "output"

    # Include summary sheet in Excel output
    include_summary: bool = True

    # Include sources sheet in Excel output
    include_sources: bool = True

    # Auto-generate filenames with timestamp
    auto_timestamp: bool = True

    # Excel formatting options
    use_color_coding: bool = True


# Global configuration instances
crawl_config = CrawlConfig()
extraction_config = ExtractionConfig()
ai_config = AIConfig()
output_config = OutputConfig()


def update_crawl_config(**kwargs):
    """Update crawling configuration."""
    for key, value in kwargs.items():
        if hasattr(crawl_config, key):
            setattr(crawl_config, key, value)
        else:
            raise ValueError(f"Invalid crawl config parameter: {key}")


def update_extraction_config(**kwargs):
    """Update extraction configuration."""
    for key, value in kwargs.items():
        if hasattr(extraction_config, key):
            setattr(extraction_config, key, value)
        else:
            raise ValueError(f"Invalid extraction config parameter: {key}")


def update_ai_config(**kwargs):
    """Update AI configuration."""
    for key, value in kwargs.items():
        if hasattr(ai_config, key):
            setattr(ai_config, key, value)
        else:
            raise ValueError(f"Invalid AI config parameter: {key}")


def update_output_config(**kwargs):
    """Update output configuration."""
    for key, value in kwargs.items():
        if hasattr(output_config, key):
            setattr(output_config, key, value)
        else:
            raise ValueError(f"Invalid output config parameter: {key}")


def get_config_summary() -> dict:
    """Get summary of all configuration settings."""
    return {
        "crawl": {
            "max_pages": crawl_config.max_pages,
            "max_depth": crawl_config.max_depth,
            "rate_limit": crawl_config.rate_limit,
        },
        "extraction": {
            "max_content_length": extraction_config.max_content_length,
            "enable_pdf_extraction": extraction_config.enable_pdf_extraction,
        },
        "ai": {
            "model_name": ai_config.model_name,
            "question_batch_size": ai_config.question_batch_size,
        },
        "output": {
            "default_output_dir": output_config.default_output_dir,
            "include_summary": output_config.include_summary,
        }
    }