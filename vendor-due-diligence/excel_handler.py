#!/usr/bin/env python3
"""
Excel handler for vendor due diligence questionnaires.

Loads questionnaire templates and writes structured results to Excel files.
"""

import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.utils.dataframe import dataframe_to_rows
from loguru import logger
from agents.answerer import AnsweredQuestionnaire, ConfidenceLevel
import re


@dataclass
class QuestionnaireQuestion:
    """A single question from the questionnaire template."""
    id: str
    question: str
    category: str = ""


class ExcelHandler:
    """
    Handler for Excel questionnaire templates and results.

    Supports flexible column detection and professional formatting.
    """

    # Column name patterns for auto-detection
    ID_PATTERNS = ['id', 'ref', 'reference', 'number', 'no', '#', 'control id', 'control_id']
    QUESTION_PATTERNS = ['question', 'query', 'requirement', 'control', 'item', 'description']
    CATEGORY_PATTERNS = ['category', 'domain', 'section', 'area', 'topic', 'type']

    def __init__(self, template_path: str):
        """
        Initialize Excel handler with template path.

        Args:
            template_path: Path to Excel questionnaire template
        """
        self.template_path = Path(template_path)
        self.questions: List[QuestionnaireQuestion] = []
        self.column_mapping: Dict[str, str] = {}

        if not self.template_path.exists():
            raise FileNotFoundError(f"Template file not found: {template_path}")

    def load_template(self) -> List[QuestionnaireQuestion]:
        """
        Load questionnaire template from Excel file.

        Returns:
            List of QuestionnaireQuestion objects
        """
        logger.info(f"Loading template from {self.template_path}")

        try:
            # Try to read the Excel file
            df = pd.read_excel(self.template_path)

            # Auto-detect column mapping
            self.column_mapping = self._detect_column_mapping(df.columns)
            logger.info(f"Detected columns: {self.column_mapping}")

            # Extract questions
            self.questions = []

            for index, row in df.iterrows():
                # Extract question ID
                question_id = self._get_cell_value(row, 'id')
                if not question_id:
                    question_id = f"Q{index + 1}"

                # Extract question text
                question_text = self._get_cell_value(row, 'question')
                if not question_text or pd.isna(question_text):
                    continue  # Skip rows without questions

                # Extract category
                category = self._get_cell_value(row, 'category') or "General"

                question = QuestionnaireQuestion(
                    id=str(question_id),
                    question=str(question_text),
                    category=str(category)
                )

                self.questions.append(question)

            logger.info(f"Loaded {len(self.questions)} questions from template")
            return self.questions

        except Exception as e:
            logger.error(f"Error loading template: {str(e)}")
            raise

    def get_questions_as_dicts(self) -> List[Dict[str, Any]]:
        """Get questions as list of dictionaries for processing."""
        return [
            {
                'id': q.id,
                'question': q.question,
                'category': q.category
            }
            for q in self.questions
        ]

    def write_results(
        self,
        results: AnsweredQuestionnaire,
        output_path: str,
        include_summary: bool = True,
        summary_text: str = ""
    ) -> Path:
        """
        Write assessment results to Excel file with professional formatting.

        Args:
            results: AnsweredQuestionnaire with all answers
            output_path: Output Excel file path
            include_summary: Whether to include summary sheet
            summary_text: Executive summary text

        Returns:
            Path to created Excel file
        """
        logger.info(f"Writing results to {output_path}")

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        # Create workbook
        wb = Workbook()

        # Remove default sheet
        if 'Sheet' in wb.sheetnames:
            wb.remove(wb['Sheet'])

        # Create sheets
        if include_summary:
            self._create_summary_sheet(wb, results, summary_text)
            if summary_text:
                self._create_executive_summary_sheet(wb, results, summary_text)

        self._create_answers_sheet(wb, results)
        self._create_sources_sheet(wb, results)

        # Save workbook
        wb.save(output_file)
        logger.info(f"Results written to {output_file}")

        return output_file

    def _detect_column_mapping(self, columns: List[str]) -> Dict[str, str]:
        """Auto-detect which columns contain IDs, questions, and categories."""
        mapping = {}
        columns_lower = [col.lower().strip() for col in columns]

        # Detect ID column
        for i, col in enumerate(columns_lower):
            if any(pattern in col for pattern in self.ID_PATTERNS):
                mapping['id'] = columns[i]
                break

        # Detect question column
        for i, col in enumerate(columns_lower):
            if any(pattern in col for pattern in self.QUESTION_PATTERNS):
                mapping['question'] = columns[i]
                break

        # Detect category column
        for i, col in enumerate(columns_lower):
            if any(pattern in col for pattern in self.CATEGORY_PATTERNS):
                mapping['category'] = columns[i]
                break

        # If no question column found, use the longest text column
        if 'question' not in mapping:
            # Assume first non-ID column is the question
            for col in columns:
                if col != mapping.get('id'):
                    mapping['question'] = col
                    break

        return mapping

    def _get_cell_value(self, row: pd.Series, field: str) -> Optional[str]:
        """Get value from row using column mapping."""
        column_name = self.column_mapping.get(field)
        if column_name and column_name in row:
            value = row[column_name]
            if pd.notna(value):
                return str(value).strip()
        return None

    def _create_summary_sheet(self, wb: Workbook, results: AnsweredQuestionnaire, summary_text: str):
        """Create executive summary sheet."""
        ws = wb.create_sheet("Summary", 0)

        # Title
        ws['A1'] = "Vendor Due Diligence Assessment"
        ws['A1'].font = Font(size=16, bold=True)

        # Vendor information
        row = 3
        info_items = [
            ("Vendor Name:", results.vendor_name),
            ("Vendor URL:", results.vendor_url),
            ("Assessment Date:", pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")),
            ("Questions Total:", results.questions_total),
            ("Questions Answered:", results.questions_answered),
            ("Completion Rate:", f"{(results.questions_answered/results.questions_total*100):.1f}%"),
            ("Processing Time:", f"{results.processing_time:.1f} seconds")
        ]

        for label, value in info_items:
            ws[f'A{row}'] = label
            ws[f'B{row}'] = value
            ws[f'A{row}'].font = Font(bold=True)
            row += 1

        # Confidence breakdown
        row += 2
        ws[f'A{row}'] = "Confidence Breakdown:"
        ws[f'A{row}'].font = Font(bold=True)
        row += 1

        confidence_counts = {}
        for answer in results.answers:
            conf = answer.confidence.value
            confidence_counts[conf] = confidence_counts.get(conf, 0) + 1

        for conf_level, count in confidence_counts.items():
            ws[f'A{row}'] = f"  {conf_level}:"
            ws[f'B{row}'] = count
            row += 1

        # Executive summary
        if summary_text:
            row += 2
            ws[f'A{row}'] = "Executive Summary:"
            ws[f'A{row}'].font = Font(bold=True)
            row += 2

            # Split summary into lines and add to cells
            summary_lines = summary_text.split('\n')
            for line in summary_lines:
                if line.strip():
                    ws[f'A{row}'] = line.strip()
                    ws[f'A{row}'].alignment = Alignment(wrap_text=True)
                    row += 1

        # Format columns
        ws.column_dimensions['A'].width = 25
        ws.column_dimensions['B'].width = 50

    def _create_executive_summary_sheet(self, wb: Workbook, results: AnsweredQuestionnaire, summary_text: str):
        """Create a dedicated executive summary sheet with proper formatting."""
        ws = wb.create_sheet("Executive Summary", 1)

        # Title
        ws['A1'] = "Executive Summary"
        ws['A1'].font = Font(size=18, bold=True, color="FFFFFF")
        ws['A1'].fill = PatternFill(start_color="2E75B6", end_color="2E75B6", fill_type="solid")
        ws['A1'].alignment = Alignment(horizontal="center", vertical="center")

        # Merge title cells
        ws.merge_cells('A1:F1')
        ws.row_dimensions[1].height = 30

        # Vendor info header
        row = 3
        ws[f'A{row}'] = f"Vendor: {results.vendor_name}"
        ws[f'A{row}'].font = Font(size=14, bold=True)
        row += 1

        ws[f'A{row}'] = f"Assessment Date: {pd.Timestamp.now().strftime('%B %d, %Y')}"
        ws[f'A{row}'].font = Font(size=11, italic=True)
        row += 2

        # Summary content
        ws[f'A{row}'] = "Summary"
        ws[f'A{row}'].font = Font(size=12, bold=True, color="FFFFFF")
        ws[f'A{row}'].fill = PatternFill(start_color="70AD47", end_color="70AD47", fill_type="solid")
        ws[f'A{row}'].alignment = Alignment(horizontal="left", vertical="center")
        ws.merge_cells(f'A{row}:F{row}')
        ws.row_dimensions[row].height = 25
        row += 2

        # Split summary into paragraphs and format nicely
        paragraphs = [p.strip() for p in summary_text.split('\n\n') if p.strip()]

        for paragraph in paragraphs:
            # Clean up the paragraph
            paragraph = paragraph.replace('\n', ' ').strip()
            if not paragraph:
                continue

            # Check if it's a header (starts with **text** or similar)
            if paragraph.startswith('**') and '**' in paragraph[2:]:
                # Extract header text
                header_end = paragraph.find('**', 2)
                if header_end > 0:
                    header = paragraph[2:header_end]
                    content = paragraph[header_end+2:].strip()

                    # Add header
                    ws[f'A{row}'] = header
                    ws[f'A{row}'].font = Font(size=11, bold=True, color="2E75B6")
                    row += 1

                    # Add content if there's any
                    if content:
                        ws[f'A{row}'] = content
                        ws[f'A{row}'].alignment = Alignment(wrap_text=True, vertical="top")
                        ws[f'A{row}'].font = Font(size=10)
                        ws.merge_cells(f'A{row}:F{row}')

                        # Calculate row height based on content length
                        line_count = max(1, len(content) // 80)
                        ws.row_dimensions[row].height = max(15, line_count * 15)
                        row += 2
                else:
                    # Just add as regular text
                    ws[f'A{row}'] = paragraph
                    ws[f'A{row}'].alignment = Alignment(wrap_text=True, vertical="top")
                    ws[f'A{row}'].font = Font(size=10)
                    ws.merge_cells(f'A{row}:F{row}')

                    # Calculate row height
                    line_count = max(1, len(paragraph) // 80)
                    ws.row_dimensions[row].height = max(15, line_count * 15)
                    row += 2
            else:
                # Regular paragraph
                ws[f'A{row}'] = paragraph
                ws[f'A{row}'].alignment = Alignment(wrap_text=True, vertical="top")
                ws[f'A{row}'].font = Font(size=10)
                ws.merge_cells(f'A{row}:F{row}')

                # Calculate row height based on content length
                line_count = max(1, len(paragraph) // 80)
                ws.row_dimensions[row].height = max(15, line_count * 15)
                row += 2

        # Key metrics section
        row += 1
        ws[f'A{row}'] = "Assessment Metrics"
        ws[f'A{row}'].font = Font(size=12, bold=True, color="FFFFFF")
        ws[f'A{row}'].fill = PatternFill(start_color="70AD47", end_color="70AD47", fill_type="solid")
        ws[f'A{row}'].alignment = Alignment(horizontal="left", vertical="center")
        ws.merge_cells(f'A{row}:F{row}')
        ws.row_dimensions[row].height = 25
        row += 2

        # Metrics table
        metrics = [
            ("Total Questions", results.questions_total),
            ("Questions Answered", results.questions_answered),
            ("Completion Rate", f"{(results.questions_answered/results.questions_total*100):.1f}%"),
        ]

        # Add confidence breakdown
        confidence_counts = {}
        for answer in results.answers:
            conf = answer.confidence.value
            confidence_counts[conf] = confidence_counts.get(conf, 0) + 1

        for conf_level, count in confidence_counts.items():
            if count > 0:
                metrics.append((f"{conf_level} Confidence", count))

        # Create metrics table
        for metric_name, metric_value in metrics:
            ws[f'A{row}'] = metric_name
            ws[f'B{row}'] = metric_value
            ws[f'A{row}'].font = Font(size=10, bold=True)
            ws[f'B{row}'].font = Font(size=10)

            # Add background color for alternate rows
            if row % 2 == 0:
                ws[f'A{row}'].fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
                ws[f'B{row}'].fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

            row += 1

        # Set column widths
        ws.column_dimensions['A'].width = 20
        ws.column_dimensions['B'].width = 15
        ws.column_dimensions['C'].width = 15
        ws.column_dimensions['D'].width = 15
        ws.column_dimensions['E'].width = 15
        ws.column_dimensions['F'].width = 15

    def _create_answers_sheet(self, wb: Workbook, results: AnsweredQuestionnaire):
        """Create detailed answers sheet."""
        ws = wb.create_sheet("Detailed Answers")

        # Headers
        headers = ['ID', 'Category', 'Question', 'Answer', 'Confidence', 'Sources', 'Evidence']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="D9E2F3", end_color="D9E2F3", fill_type="solid")

        # Data rows
        for row, answer in enumerate(results.answers, 2):
            ws.cell(row=row, column=1, value=answer.question_id)
            ws.cell(row=row, column=2, value=answer.category)
            ws.cell(row=row, column=3, value=answer.question_text)
            ws.cell(row=row, column=4, value=answer.answer)

            # Color-code confidence
            conf_cell = ws.cell(row=row, column=5, value=answer.confidence.value)
            if answer.confidence == ConfidenceLevel.HIGH:
                conf_cell.fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            elif answer.confidence == ConfidenceLevel.MEDIUM:
                conf_cell.fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
            elif answer.confidence == ConfidenceLevel.LOW:
                conf_cell.fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
            else:  # NOT_FOUND
                conf_cell.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

            ws.cell(row=row, column=6, value='; '.join(answer.evidence_sources))
            ws.cell(row=row, column=7, value='; '.join(answer.evidence_quotes))

        # Format columns
        ws.column_dimensions['A'].width = 12
        ws.column_dimensions['B'].width = 15
        ws.column_dimensions['C'].width = 40
        ws.column_dimensions['D'].width = 50
        ws.column_dimensions['E'].width = 12
        ws.column_dimensions['F'].width = 30
        ws.column_dimensions['G'].width = 40

        # Enable text wrapping
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical='top')

    def _create_sources_sheet(self, wb: Workbook, results: AnsweredQuestionnaire):
        """Create sources reference sheet."""
        ws = wb.create_sheet("Sources")

        # Collect all sources and count references
        source_counts = {}
        for answer in results.answers:
            for source in answer.evidence_sources:
                source_counts[source] = source_counts.get(source, 0) + 1

        # Headers
        ws.cell(row=1, column=1, value="Source URL").font = Font(bold=True)
        ws.cell(row=1, column=2, value="References").font = Font(bold=True)

        # Data
        for row, (source, count) in enumerate(sorted(source_counts.items()), 2):
            ws.cell(row=row, column=1, value=source)
            ws.cell(row=row, column=2, value=count)

        # Format columns
        ws.column_dimensions['A'].width = 60
        ws.column_dimensions['B'].width = 12