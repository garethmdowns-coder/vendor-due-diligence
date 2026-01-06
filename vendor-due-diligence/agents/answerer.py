#!/usr/bin/env python3
"""
Question answering agent using Claude for vendor due diligence.

Analyzes extracted content and answers questionnaire questions with confidence levels.
"""

import asyncio
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum
import re
from loguru import logger
import anthropic
import os
from agents.extractor import ExtractedContent


class ConfidenceLevel(Enum):
    """Confidence levels for question answers."""
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    NOT_FOUND = "Not Found"


@dataclass
class QuestionAnswer:
    """A single answered question with evidence."""
    question_id: str
    question_text: str
    answer: str
    confidence: ConfidenceLevel
    evidence_sources: List[str] = field(default_factory=list)
    evidence_quotes: List[str] = field(default_factory=list)
    reasoning: str = ""
    category: str = ""


@dataclass
class AnsweredQuestionnaire:
    """Complete answered questionnaire."""
    vendor_name: str
    vendor_url: str
    questions_total: int
    questions_answered: int
    answers: List[QuestionAnswer] = field(default_factory=list)
    processing_time: float = 0.0


class QuestionAnswerer:
    """
    AI-powered question answerer using Claude.

    Analyzes vendor content and provides structured answers with evidence.
    """

    def __init__(self):
        """Initialize the question answerer with Claude client."""
        api_key = os.environ.get('ANTHROPIC_API_KEY')
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable is required")

        self.client = anthropic.Anthropic(api_key=api_key)

    async def answer_questions(
        self,
        questions: List[Dict[str, Any]],
        contents: List[ExtractedContent],
        vendor_name: str,
        vendor_url: str
    ) -> AnsweredQuestionnaire:
        """
        Answer questionnaire questions based on extracted content.

        Args:
            questions: List of question dictionaries
            contents: List of extracted content from vendor pages
            vendor_name: Name of the vendor
            vendor_url: Vendor URL

        Returns:
            AnsweredQuestionnaire with all answers
        """
        import time
        start_time = time.time()

        logger.info(f"Answering {len(questions)} questions using {len(contents)} content sources")

        # Prepare content context
        content_context = self._prepare_content_context(contents)

        # Process questions in batches for efficiency
        answers = []
        batch_size = 5  # Process 5 questions at a time

        for i in range(0, len(questions), batch_size):
            batch = questions[i:i + batch_size]
            batch_answers = await self._answer_question_batch(batch, content_context, vendor_name)
            answers.extend(batch_answers)

            # Brief pause between batches
            await asyncio.sleep(1)

        processing_time = time.time() - start_time

        result = AnsweredQuestionnaire(
            vendor_name=vendor_name,
            vendor_url=vendor_url,
            questions_total=len(questions),
            questions_answered=len([a for a in answers if a.confidence != ConfidenceLevel.NOT_FOUND]),
            answers=answers,
            processing_time=processing_time
        )

        logger.info(f"Completed answering in {processing_time:.1f}s. "
                   f"{result.questions_answered}/{len(questions)} questions answered")

        return result

    async def _answer_question_batch(
        self,
        questions: List[Dict[str, Any]],
        content_context: str,
        vendor_name: str
    ) -> List[QuestionAnswer]:
        """Answer a batch of questions."""
        # Prepare questions for the prompt
        questions_text = "\n".join([
            f"{i+1}. ID: {q.get('id', f'Q{i+1}')} | "
            f"Category: {q.get('category', 'General')} | "
            f"Question: {q.get('question', '')}"
            for i, q in enumerate(questions)
        ])

        prompt = f"""You are analyzing vendor documentation for due diligence purposes.

VENDOR: {vendor_name}

AVAILABLE CONTENT:
{content_context}

QUESTIONS TO ANSWER:
{questions_text}

For each question, provide your analysis in this exact format:

QUESTION_ID: [question_id]
ANSWER: [your detailed answer]
CONFIDENCE: [High/Medium/Low/Not Found]
EVIDENCE: [specific quotes from the content that support your answer]
SOURCES: [URLs where the evidence was found]
REASONING: [brief explanation of your confidence level]

---

Rules:
1. Only use information actually present in the provided content
2. Use "High" confidence when you find explicit, clear information
3. Use "Medium" confidence when information is implied or partially stated
4. Use "Low" confidence when making educated inferences
5. Use "Not Found" when no relevant information exists
6. Quote specific text as evidence when possible
7. Be accurate and conservative - if unsure, use lower confidence
8. Provide practical, actionable answers where possible"""

        try:
            # Call Claude API
            response = self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=4000,
                messages=[{"role": "user", "content": prompt}]
            )

            response_text = response.content[0].text

            # Parse the structured response
            return self._parse_batch_response(response_text, questions)

        except Exception as e:
            logger.error(f"Error calling Claude API: {str(e)}")
            # Return default "Not Found" answers
            return [
                QuestionAnswer(
                    question_id=q.get('id', f'Q{i+1}'),
                    question_text=q.get('question', ''),
                    answer="Unable to process question due to API error.",
                    confidence=ConfidenceLevel.NOT_FOUND,
                    category=q.get('category', '')
                )
                for i, q in enumerate(questions)
            ]

    def _parse_batch_response(self, response_text: str, questions: List[Dict[str, Any]]) -> List[QuestionAnswer]:
        """Parse Claude's structured response into QuestionAnswer objects."""
        answers = []

        # Split by question boundaries
        sections = re.split(r'\n---\n|\nQUESTION_ID:', response_text)

        for i, question in enumerate(questions):
            question_id = question.get('id', f'Q{i+1}')

            # Find matching section in response
            answer_text = "No information found."
            confidence = ConfidenceLevel.NOT_FOUND
            evidence_quotes = []
            evidence_sources = []
            reasoning = "No relevant information found in available content."

            # Look for this question's answer in the response
            for section in sections:
                if question_id in section or f"Q{i+1}" in section:
                    # Extract structured information
                    answer_match = re.search(r'ANSWER:\s*(.+?)(?=\nCONFIDENCE:|$)', section, re.DOTALL)
                    if answer_match:
                        answer_text = answer_match.group(1).strip()

                    confidence_match = re.search(r'CONFIDENCE:\s*(\w+)', section)
                    if confidence_match:
                        conf_text = confidence_match.group(1).strip()
                        try:
                            confidence = ConfidenceLevel(conf_text)
                        except ValueError:
                            # Handle "Not Found" case
                            if "not found" in conf_text.lower():
                                confidence = ConfidenceLevel.NOT_FOUND

                    evidence_match = re.search(r'EVIDENCE:\s*(.+?)(?=\nSOURCES:|$)', section, re.DOTALL)
                    if evidence_match:
                        evidence_text = evidence_match.group(1).strip()
                        if evidence_text and evidence_text != "None":
                            evidence_quotes = [evidence_text]

                    sources_match = re.search(r'SOURCES:\s*(.+?)(?=\nREASONING:|$)', section, re.DOTALL)
                    if sources_match:
                        sources_text = sources_match.group(1).strip()
                        if sources_text and sources_text != "None":
                            evidence_sources = [s.strip() for s in sources_text.split('\n') if s.strip()]

                    reasoning_match = re.search(r'REASONING:\s*(.+?)(?=\n---|$)', section, re.DOTALL)
                    if reasoning_match:
                        reasoning = reasoning_match.group(1).strip()

                    break

            answer = QuestionAnswer(
                question_id=question_id,
                question_text=question.get('question', ''),
                answer=answer_text,
                confidence=confidence,
                evidence_sources=evidence_sources,
                evidence_quotes=evidence_quotes,
                reasoning=reasoning,
                category=question.get('category', '')
            )

            answers.append(answer)

        return answers

    def _prepare_content_context(self, contents: List[ExtractedContent]) -> str:
        """Prepare content context for the AI prompt."""
        context_parts = []

        for content in contents:
            # Truncate very long content
            main_text = content.main_content[:2000] if len(content.main_content) > 2000 else content.main_content

            part = f"""
SOURCE: {content.url}
TITLE: {content.title}
TYPE: {content.content_type}

CONTENT:
{main_text}

CERTIFICATIONS MENTIONED: {', '.join(content.certifications_mentioned) if content.certifications_mentioned else 'None'}

KEY DATES: {', '.join([f'{k}: {v}' for k, v in content.key_dates.items()]) if content.key_dates else 'None'}
"""

            # Add table information if available
            if content.tables:
                part += f"\nTABLES FOUND: {len(content.tables)} table(s)\n"
                for i, table in enumerate(content.tables[:3]):  # Include first 3 tables
                    if table.get('headers'):
                        part += f"Table {i+1} Headers: {', '.join(table['headers'])}\n"

            context_parts.append(part)

        # Limit total context size
        full_context = "\n" + "="*50 + "\n".join(context_parts)
        if len(full_context) > 15000:  # Truncate if too long
            full_context = full_context[:15000] + "\n\n[Content truncated due to length...]"

        return full_context

    async def generate_summary(self, contents: List[ExtractedContent], vendor_name: str) -> str:
        """Generate executive summary of vendor's security/privacy posture."""
        logger.info("Generating executive summary...")

        # Prepare condensed content
        content_summary = self._prepare_summary_context(contents)

        prompt = f"""You are analyzing vendor documentation for an executive summary.

VENDOR: {vendor_name}

AVAILABLE CONTENT SUMMARY:
{content_summary}

Generate a concise executive summary (2-3 paragraphs) covering:

1. **Security Posture**: Key certifications, compliance standards, security practices
2. **Data Handling**: Privacy policies, data processing practices, international transfers
3. **Risk Assessment**: Overall risk level and key considerations for this vendor

Write in a professional tone suitable for business stakeholders. Focus on actionable insights and risk factors.

EXECUTIVE SUMMARY:"""

        try:
            response = self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=1000,
                messages=[{"role": "user", "content": prompt}]
            )

            summary = response.content[0].text.strip()
            logger.info("Executive summary generated successfully")
            return summary

        except Exception as e:
            logger.error(f"Error generating summary: {str(e)}")
            return f"Executive summary could not be generated due to API error: {str(e)}"

    def _prepare_summary_context(self, contents: List[ExtractedContent]) -> str:
        """Prepare condensed content context for summary generation."""
        # Collect key information
        all_certifications = set()
        key_content_snippets = []

        for content in contents:
            all_certifications.update(content.certifications_mentioned)

            # Get relevant excerpts (security, privacy keywords)
            relevance_keywords = ['security', 'privacy', 'data protection', 'compliance', 'audit', 'certification']
            text = content.main_content.lower()

            for keyword in relevance_keywords:
                if keyword in text:
                    # Find sentence containing keyword
                    sentences = content.main_content.split('.')
                    for sentence in sentences:
                        if keyword in sentence.lower() and len(sentence.strip()) > 20:
                            key_content_snippets.append(f"From {content.title}: {sentence.strip()}")
                            break

        context = f"""
CERTIFICATIONS FOUND: {', '.join(sorted(all_certifications)) if all_certifications else 'None specifically mentioned'}

KEY CONTENT EXCERPTS:
""" + '\n'.join(key_content_snippets[:10])  # Limit to 10 most relevant snippets

        return context