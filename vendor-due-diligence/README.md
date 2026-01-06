# Vendor Due Diligence Agent

An AI-powered tool for automating open source vendor due diligence assessments. Give it a vendor URL and a questionnaire template - it will crawl the vendor's public documentation and automatically complete the assessment.

## Features

- **Intelligent Web Crawling**: Automatically discovers and prioritises security/privacy-relevant pages (trust centres, privacy policies, DPAs, etc.)
- **Document Extraction**: Parses both HTML pages and PDF documents
- **AI-Powered Analysis**: Uses Claude to intelligently answer questionnaire questions based on extracted evidence
- **Structured Output**: Generates professional Excel reports with confidence levels and source citations
- **Executive Summary**: Auto-generates a summary of the vendor's security/privacy posture

## Quick Start

### 1. Installation

```bash
cd vendor-due-diligence
pip install -r requirements.txt

# Install Playwright for JavaScript-heavy sites (optional)
playwright install chromium
```

### 2. Set up your API key

```bash
export ANTHROPIC_API_KEY='your-api-key-here'
```

### 3. Run an assessment

```bash
python main.py salesforce.com templates/sample_ddq.xlsx --output results/salesforce_assessment.xlsx
```

## Usage

### Basic Usage

```bash
python main.py <vendor_url> <questionnaire.xlsx> [options]
```

### Options

| Option | Description |
|--------|-------------|
| `--output, -o` | Output file path (default: auto-generated) |
| `--max-pages` | Maximum pages to crawl (default: 50) |

### Examples

```bash
# Basic assessment
python main.py stripe.com templates/sample_ddq.xlsx

# With custom output path
python main.py hubspot.com templates/sample_ddq.xlsx -o results/hubspot_jan2025.xlsx

# Crawl more pages for thorough assessment
python main.py microsoft.com templates/sample_ddq.xlsx --max-pages 100
```

## Questionnaire Template Format

The tool auto-detects columns from your Excel template. It looks for columns containing:

| Expected Content | Column Names Recognised |
|-----------------|------------------------|
| Question ID | id, ref, reference, number, no, #, control id |
| Question Text | question, query, requirement, control, item |
| Category | category, domain, section, area, topic |

### Minimum Requirements

Your template needs at least a column with questions. The tool will:
- Auto-generate IDs if none provided
- Use blank categories if not specified
- Handle various column naming conventions

### Sample Template

A sample template (`templates/sample_ddq.xlsx`) is included covering:
- Security certifications (SOC 2, ISO 27001, etc.)
- Data processing and privacy practices
- Subprocessor management
- Incident response
- International data transfers
- Business continuity

## Output

The tool generates an Excel file with three sheets:

### 1. Summary Sheet
- Vendor details
- Questions answered vs total
- Confidence breakdown
- Executive summary

### 2. Detailed Answers Sheet
| Column | Description |
|--------|-------------|
| ID | Question reference |
| Category | Question category |
| Question | Full question text |
| Answer | AI-generated response |
| Confidence | High/Medium/Low/Not Found |
| Sources | URLs where information was found |
| Evidence | Relevant quotes from sources |

### 3. Sources Sheet
- All URLs referenced
- Count of times each was cited

## How It Works

```
┌─────────────────────────────────────────────────────────────┐
│                    ORCHESTRATOR (main.py)                   │
└─────────────────────────────────────────────────────────────┘
                              │
         ┌────────────────────┼────────────────────┐
         ▼                    ▼                    ▼
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│   CRAWLER       │  │   EXTRACTOR     │  │   ANSWERER      │
│                 │  │                 │  │                 │
│ • Discover      │  │ • Parse HTML    │  │ • Analyse with  │
│   relevant      │  │ • Extract PDF   │  │   Claude        │
│   pages         │  │ • Structure     │  │ • Map to        │
│ • Score by      │  │   content       │  │   questions     │
│   relevance     │  │ • Find certs    │  │ • Generate      │
│ • Find docs     │  │   & dates       │  │   evidence      │
└─────────────────┘  └─────────────────┘  └─────────────────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │  EXCEL HANDLER  │
                    │                 │
                    │ • Read template │
                    │ • Write results │
                    │ • Format output │
                    └─────────────────┘
```

### 1. Intelligent Crawling
The crawler starts from the vendor's homepage and:
- Prioritises paths like `/trust`, `/security`, `/privacy`, `/legal`
- Scores pages by relevance (keywords in URL, title, content)
- Discovers linked PDFs (DPAs, security whitepapers, etc.)
- Respects rate limits (configurable)

### 2. Content Extraction
For each relevant page:
- Extracts main content using trafilatura
- Identifies certifications mentioned (SOC 2, ISO 27001, etc.)
- Extracts tables (e.g., subprocessor lists)
- Parses PDFs with pdfplumber

### 3. AI Analysis
Claude analyses the extracted content to:
- Answer each questionnaire question
- Assign confidence levels based on evidence quality
- Cite sources and relevant quotes
- Generate an executive summary

## Configuration

Edit `config.py` to customise:

```python
# Crawling settings
crawl_config.max_pages = 50          # Pages to crawl
crawl_config.max_depth = 3           # Link depth
crawl_config.rate_limit = 1.0        # Seconds between requests

# Add custom priority paths
crawl_config.priority_paths.append("/compliance")

# Add custom relevance keywords
crawl_config.relevance_keywords.append("hipaa")
```

## Using with Claude Code

This project is designed to work well with Claude Code. You can:

1. **Run directly**: 
   ```
   claude> run python main.py stripe.com templates/sample_ddq.xlsx
   ```

2. **Extend functionality**:
   - Add new extractors for specific document types
   - Customise the question-answering prompts
   - Add new output formats

3. **Debug incrementally**:
   ```python
   # Test crawler only
   from agents.crawler import discover_vendor_pages
   result = await discover_vendor_pages("salesforce.com")
   
   # Test extractor only
   from agents.extractor import extract_content
   contents = await extract_content(["https://trust.salesforce.com"])
   ```

## Limitations

- **Public information only**: Cannot access authenticated/private pages
- **JavaScript-heavy sites**: Some content may not be extracted (use Playwright for these)
- **Rate limiting**: Respects vendor servers - large sites take time
- **Accuracy**: AI answers should be reviewed by a human analyst

## Troubleshooting

### "Template file not found"
Ensure you're using the correct path relative to where you run the command.

### "ANTHROPIC_API_KEY not set"
```bash
export ANTHROPIC_API_KEY='your-key'
```

### Pages not being discovered
- Increase `--max-pages`
- Check if the site requires JavaScript (enable Playwright)
- Some vendors block automated crawlers

### Low confidence answers
- The vendor may not publish the information publicly
- Try increasing `max_pages` to discover more content
- Check if relevant docs are behind authentication

## Contributing

Areas for improvement:
- Add Playwright integration for JavaScript-rendered pages
- Support more document formats (Word docs)
- Add caching for repeated assessments
- Parallel crawling for faster execution
- Integration with vendor security portals (via API keys)

## License

MIT License - use freely for your vendor assessments.
