"""ReportLab PDF ticket renderer with markup escaping and 60-30-10 design."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Protocol
from xml.sax.saxutils import escape

from PIL import Image as PilImage
from PIL import UnidentifiedImageError
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.infrastructure.qr.generator import TicketQrGenerator
from app.modules.tickets.schemas import TicketDocumentData

_BG_SLATE = colors.HexColor("#F1F5F9")
_PRIMARY_TEXT = colors.HexColor("#0F172A")
_SECONDARY_TEXT = colors.HexColor("#475569")
_ACCENT_BLUE = colors.HexColor("#2563EB")
_SUCCESS_GREEN = colors.HexColor("#15803D")
_BORDER_SLATE = colors.HexColor("#E2E8F0")

_UNICODE_FONT_CANDIDATES: tuple[tuple[str, str, str, str], ...] = (
    (
        "EventlySans",
        "EventlySans-Bold",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
    ),
    (
        "EventlyArial",
        "EventlyArial-Bold",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ),
    (
        "EventlyDejaVu",
        "EventlyDejaVu-Bold",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
)


@lru_cache(maxsize=1)
def _resolve_pdf_fonts() -> tuple[str, str]:
    """Register a Unicode TTF font family covering INR glyphs when available."""
    for reg_name, bold_name, reg_path, bold_path in _UNICODE_FONT_CANDIDATES:
        reg_file = Path(reg_path)
        bold_file = Path(bold_path)
        if not (reg_file.is_file() and bold_file.is_file()):
            continue
        try:
            pdfmetrics.registerFont(TTFont(reg_name, str(reg_file)))
            pdfmetrics.registerFont(TTFont(bold_name, str(bold_file)))
            return reg_name, bold_name
        except (OSError, TTFError):
            continue
    return "Helvetica", "Helvetica-Bold"


class TicketPdfRenderer(Protocol):
    """Protocol for rendering an immutable TicketDocumentData DTO to PDF bytes."""

    def render(self, ticket: TicketDocumentData) -> bytes: ...


def _convert_image_for_reportlab(raw_bytes: bytes) -> BytesIO | None:
    """Convert WebP/JPEG/PNG bytes safely into an in-memory PNG for ReportLab."""
    try:
        with PilImage.open(BytesIO(raw_bytes)) as img:
            converted = img.convert("RGB")
            out = BytesIO()
            converted.save(out, format="PNG")
            out.seek(0)
            return out
    except (UnidentifiedImageError, OSError, ValueError):
        return None


class ReportLabTicketRenderer:
    """Renders professional A4 e-ticket PDFs in memory without DB or network access."""

    def __init__(self, *, app_name: str, qr_generator: TicketQrGenerator) -> None:
        self._app_name = app_name
        self._qr_generator = qr_generator

    def render(self, ticket: TicketDocumentData) -> bytes:
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=36,
            rightMargin=36,
            topMargin=36,
            bottomMargin=36,
            title=f"Ticket {ticket.booking_reference}",
        )

        regular_font, bold_font = _resolve_pdf_fonts()
        styles = getSampleStyleSheet()
        brand_style = ParagraphStyle(
            "Brand",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=14,
            textColor=_ACCENT_BLUE,
        )
        title_style = ParagraphStyle(
            "EventTitle",
            parent=styles["Heading1"],
            fontName=bold_font,
            fontSize=20,
            leading=24,
            textColor=_PRIMARY_TEXT,
            spaceAfter=6,
        )
        sub_style = ParagraphStyle(
            "Sub",
            parent=styles["Normal"],
            fontName=regular_font,
            fontSize=10,
            leading=14,
            textColor=_SECONDARY_TEXT,
        )
        label_style = ParagraphStyle(
            "Label",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=8,
            textColor=_SECONDARY_TEXT,
        )
        value_style = ParagraphStyle(
            "Value",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=11,
            leading=15,
            textColor=_PRIMARY_TEXT,
        )
        status_style = ParagraphStyle(
            "Status",
            parent=styles["Normal"],
            fontName=bold_font,
            fontSize=10,
            textColor=_SUCCESS_GREEN,
        )

        story: list[object] = [
            Paragraph(f"{escape(self._app_name.upper())} · E-TICKET", brand_style),
            Spacer(1, 8),
            Paragraph(escape(ticket.event_name), title_style),
            Paragraph(
                f"{escape(ticket.event_category.title())} · {escape(ticket.event_code)}",
                sub_style,
            ),
            Spacer(1, 12),
        ]

        if ticket.event_image_bytes:
            rl_img_stream = _convert_image_for_reportlab(ticket.event_image_bytes)
            if rl_img_stream is not None:
                story.append(
                    RLImage(rl_img_stream, width=165 * mm, height=58 * mm, kind="proportional")
                )
                story.append(Spacer(1, 12))

        event_dt_str = ticket.event_datetime.strftime("%d %B %Y · %I:%M %p UTC")
        booked_str = ticket.booked_at.strftime("%d %B %Y · %I:%M %p UTC")

        details_rows = [
            [
                Paragraph("EVENT DATE & TIME", label_style),
                Paragraph("VENUE", label_style),
            ],
            [
                Paragraph(escape(event_dt_str), value_style),
                Paragraph(escape(ticket.event_venue), value_style),
            ],
            [
                Paragraph("BOOKED BY", label_style),
                Paragraph("BOOKING REFERENCE", label_style),
            ],
            [
                Paragraph(escape(ticket.customer_name), value_style),
                Paragraph(escape(ticket.booking_reference), value_style),
            ],
            [
                Paragraph("TICKETS RESERVED", label_style),
                Paragraph("TOTAL BOOKING VALUE", label_style),
            ],
            [
                Paragraph(f"{ticket.ticket_quantity} ticket(s)", value_style),
                Paragraph(
                    f"{escape(ticket.currency)} {ticket.total_price:,.2f} "
                    f"({escape(ticket.currency)} {ticket.unit_price:,.2f} each)",
                    value_style,
                ),
            ],
        ]

        details_table = Table(details_rows, colWidths=[85 * mm, 85 * mm])
        details_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                    ("BOX", (0, 0), (-1, -1), 1, _BORDER_SLATE),
                    ("LINEBELOW", (0, 1), (-1, 1), 0.5, _BORDER_SLATE),
                    ("LINEBELOW", (0, 3), (-1, 3), 0.5, _BORDER_SLATE),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(details_table)
        story.append(Spacer(1, 14))

        qr_png = self._qr_generator.generate(ticket.qr_payload)
        qr_img = RLImage(BytesIO(qr_png), width=36 * mm, height=36 * mm)

        verification_table = Table(
            [
                [
                    [
                        Paragraph("CONFIRMED RESERVATION", status_style),
                        Spacer(1, 4),
                        Paragraph(
                            f"Booked at: {escape(booked_str)}",
                            sub_style,
                        ),
                        Spacer(1, 4),
                        Paragraph(
                            "Present this QR code at entry. "
                            "Validity is verified live against the booking system.",
                            sub_style,
                        ),
                    ],
                    qr_img,
                ]
            ],
            colWidths=[125 * mm, 45 * mm],
        )
        verification_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), _BG_SLATE),
                    ("BOX", (0, 0), (-1, -1), 1, _BORDER_SLATE),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ]
            )
        )
        story.append(verification_table)
        story.append(Spacer(1, 10))
        story.append(
            Paragraph(
                "Terms: Non-transferable without valid booking status. "
                "Cancelled bookings become invalid immediately.",
                sub_style,
            )
        )

        doc.build(story)
        return buffer.getvalue()
