from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import settings
from app.schemas.agent_contracts import CustomerRecord, LoanRecord, PaymentRecord


def _build_pdf_into(
    target: str | BinaryIO,
    customer: CustomerRecord,
    loan: LoanRecord,
    payments: list[PaymentRecord],
    health: dict,
) -> None:
    """Render a styled ReportLab PDF Loan Health & Servicing Summary into a path or buffer."""
    doc = SimpleDocTemplate(target, pagesize=letter, title=f"Loan Health Report - {loan.loan_id}")
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("Autonomous Loan Servicing — Periodic Health Report", styles["Title"]))
    elements.append(Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", styles["Normal"]))
    elements.append(Spacer(1, 12))

    elements.append(Paragraph("Customer & Account Summary", styles["Heading2"]))
    summary_rows = [
        ["Customer", f"{customer.full_name} ({customer.customer_id})", "KYC Status", customer.kyc_status],
        ["Loan ID", f"{loan.loan_id} ({loan.loan_type})", "Rate Type", f"{loan.interest_rate}% ({loan.rate_type})"],
        ["Outstanding Balance", f"Rs. {loan.outstanding_balance:,.2f}", "Current EMI", f"Rs. {loan.current_emi:,.2f}"],
        ["Remaining Tenure", f"{loan.remaining_tenure_months} months", "Next Due Date", loan.next_due_date.isoformat()],
        ["Health Score", f"{health['health_score']}/100 ({health['health_rating']})", "Credit Score", str(customer.credit_score)],
    ]
    summary_table = Table(summary_rows, colWidths=[115, 160, 110, 140])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef4f8")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#eef4f8")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 14))

    elements.append(Paragraph("Observations & Recommendations", styles["Heading2"]))
    for obs in health.get("observations", []):
        elements.append(Paragraph(f"• {escape(str(obs))}", styles["Normal"]))
    elements.append(Spacer(1, 14))

    elements.append(Paragraph("Recent Payments", styles["Heading2"]))
    pay_rows = [["Payment ID", "Reference", "Date", "Mode", "Amount", "Status"]]
    for p in payments[:8]:
        pay_rows.append(
            [
                p.payment_id,
                p.transaction_ref,
                p.payment_date.strftime("%Y-%m-%d"),
                p.payment_mode,
                f"Rs. {p.amount:,.2f}",
                p.status,
            ]
        )
    if len(pay_rows) == 1:
        pay_rows.append(["-", "No recent transactions", "-", "-", "-", "-"])

    pay_table = Table(pay_rows, colWidths=[75, 125, 80, 75, 80, 75])
    pay_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#112844")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(pay_table)

    doc.build(elements)


def generate_loan_health_pdf_bytes(
    customer: CustomerRecord,
    loan: LoanRecord,
    payments: list[PaymentRecord],
    health: dict,
) -> tuple[str, bytes]:
    """Generate Loan Health PDF in memory (serverless-safe, zero disk writes)."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"loan_health_{loan.loan_id}_{timestamp}.pdf"
    buffer = io.BytesIO()
    _build_pdf_into(buffer, customer, loan, payments, health)
    return filename, buffer.getvalue()


def generate_loan_health_pdf(
    customer: CustomerRecord,
    loan: LoanRecord,
    payments: list[PaymentRecord],
    health: dict,
) -> Path:
    """Create a styled ReportLab PDF Loan Health & Servicing Summary on disk."""
    out_dir = Path(settings.reports_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    file_path = out_dir / f"loan_health_{loan.loan_id}_{timestamp}.pdf"
    _build_pdf_into(str(file_path), customer, loan, payments, health)
    return file_path
