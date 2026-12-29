"""Task 2: Professional PDF Ticket Generator with embedded QR Code using ReportLab."""
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A5, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF


def generate_ticket_pdf_bytes(booking) -> bytes:
    """Return raw PDF bytes containing booking details, payment ref, and verification QR code."""
    buffer = io.BytesIO()
    page_w, page_h = landscape(A5)  # 210mm x 148mm ticket stub format
    c = canvas.Canvas(buffer, pagesize=(page_w, page_h))

    show = booking.show
    movie = show.movie
    screen = show.screen
    theater = screen.theater
    latest_txn = booking.payments.filter(status="success").order_by("-created_at").first()
    payment_ref = latest_txn.gateway_payment_id if latest_txn and latest_txn.gateway_payment_id else "N/A"

    # Background card
    c.setFillColor(colors.HexColor("#0F172A"))
    c.rect(0, 0, page_w, page_h, fill=1, stroke=0)

    # White inner ticket body
    margin = 10 * mm
    c.setFillColor(colors.white)
    c.roundRect(margin, margin, page_w - 2 * margin, page_h - 2 * margin, 4 * mm, fill=1, stroke=0)

    # Crimson header bar (BookMyShow inspired)
    header_h = 24 * mm
    c.setFillColor(colors.HexColor("#E11D48"))
    c.roundRect(
        margin,
        page_h - margin - header_h,
        page_w - 2 * margin,
        header_h,
        4 * mm,
        fill=1,
        stroke=0,
    )
    c.rect(margin, page_h - margin - header_h, page_w - 2 * margin, 6 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(margin + 7 * mm, page_h - margin - 11 * mm, "CINEBOOK E-TICKET")
    c.setFont("Helvetica", 9)
    c.drawString(margin + 7 * mm, page_h - margin - 18 * mm, f"BOOKING ID: {booking.booking_code}")
    c.setFont("Helvetica-Bold", 10)
    c.drawRightString(page_w - margin - 7 * mm, page_h - margin - 14 * mm, f"CONFIRMED • {show.language.name.upper()}")

    # Main movie title
    y = page_h - margin - header_h - 12 * mm
    c.setFillColor(colors.HexColor("#0F172A"))
    c.setFont("Helvetica-Bold", 16)
    c.drawString(margin + 7 * mm, y, movie.title[:40])

    c.setFillColor(colors.HexColor("#475569"))
    c.setFont("Helvetica", 9)
    c.drawString(
        margin + 7 * mm,
        y - 6 * mm,
        f"{movie.get_certification_display()}  |  {movie.duration_display}  |  {screen.screen_format}",
    )

    # Left detail grid
    left_x = margin + 7 * mm
    col2_x = margin + 62 * mm

    def draw_field(x, y_pos, label, value):
        c.setFillColor(colors.HexColor("#64748B"))
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(x, y_pos, label.upper())
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(x, y_pos - 4.8 * mm, str(value))

    draw_field(left_x, y - 18 * mm, "Theater & City", f"{theater.name}, {theater.city.name}"[:34])
    draw_field(left_x, y - 33 * mm, "Date", show.show_date.strftime("%a, %d %b %Y"))
    draw_field(col2_x, y - 33 * mm, "Show Time", show.start_time.strftime("%I:%M %p"))
    draw_field(left_x, y - 48 * mm, "Screen", screen.name)
    draw_field(col2_x, y - 48 * mm, "Seats", booking.seat_labels_snapshot or f"{booking.seat_count} seat(s)")
    draw_field(left_x, y - 63 * mm, "Amount Paid", f"INR {booking.grand_total:.2f}")
    draw_field(col2_x, y - 63 * mm, "Payment Ref", str(payment_ref)[:20])

    # Dashed tear line before QR section
    split_x = page_w - margin - 54 * mm
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.setDash(3, 3)
    c.line(split_x, margin + 4 * mm, split_x, page_h - margin - header_h - 4 * mm)
    c.setDash()

    # QR code for entry verification
    qr_payload = (
        f"CINEBOOK|{booking.booking_code}|{movie.title}|"
        f"{show.show_date}|{show.start_time.strftime('%H:%M')}|"
        f"{booking.seat_labels_snapshot}|{payment_ref}"
    )
    qr_widget = qr.QrCodeWidget(qr_payload)
    bounds = qr_widget.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    qr_size = 36 * mm
    d = Drawing(qr_size, qr_size, transform=[qr_size / w, 0, 0, qr_size / h, 0, 0])
    d.add(qr_widget)
    renderPDF.draw(d, c, split_x + 9 * mm, margin + 26 * mm)

    c.setFillColor(colors.HexColor("#334155"))
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(split_x + 27 * mm, margin + 19 * mm, "SCAN AT ENTRY")
    c.setFont("Helvetica", 7)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawCentredString(split_x + 27 * mm, margin + 14 * mm, booking.booking_code)

    # Footer note
    c.setFont("Helvetica", 7.5)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(
        left_x,
        margin + 6 * mm,
        "Please arrive 15 minutes before showtime. Valid only for the listed show and seats. Booked by "
        + booking.user.get_full_name()
        if booking.user.get_full_name()
        else f"Please arrive 15 minutes before showtime. Booked by {booking.user.username}.",
    )

    c.showPage()
    c.save()
    return buffer.getvalue()
