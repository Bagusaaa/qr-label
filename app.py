import os
import io
import tempfile
import subprocess
from datetime import datetime

import pandas as pd
import qrcode
import streamlit as st
from PIL import Image
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader


LABEL_W = 50 * mm
LABEL_H = 50 * mm


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    mapping = {str(c).strip().lower(): c for c in df.columns}
    code_col = None
    ticket_col = None

    for key, original in mapping.items():
        if key in ["code", "qr", "qr code", "ticket code"]:
            code_col = original
        if key in ["ticket type", "ticket_type", "ticket", "nama ticket", "nama tiket"]:
            ticket_col = original

    if code_col is None or ticket_col is None:
        raise ValueError("Kolom wajib: Code dan Ticket Type")

    out = df[[code_col, ticket_col]].copy()
    out.columns = ["Code", "Ticket Type"]
    out["Code"] = out["Code"].astype(str).str.strip()
    out["Ticket Type"] = out["Ticket Type"].astype(str).str.strip()
    out = out[(out["Code"] != "") & (out["Code"].str.lower() != "nan")]
    return out.reset_index(drop=True)


def read_uploaded_file(uploaded_file) -> pd.DataFrame:
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        try:
            return pd.read_csv(uploaded_file)
        except UnicodeDecodeError:
            uploaded_file.seek(0)
            return pd.read_csv(uploaded_file, encoding="latin1")
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(uploaded_file)
    raise ValueError("Format file harus CSV / XLSX / XLS")


def make_qr_image(data: str, box_size: int = 12, border: int = 2) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")


def fit_font_size(text: str, max_width: float, base_size: int, min_size: int = 5) -> int:
    # Simple heuristic for ReportLab Helvetica-Bold/Helvetica.
    if not text:
        return base_size
    size = base_size
    while size > min_size and len(text) * size * 0.52 > max_width:
        size -= 1
    return size


def draw_centered_text(c: canvas.Canvas, text: str, y: float, font: str, size: int, max_width: float):
    if len(text) * size * 0.52 > max_width:
        # truncate conservatively if very long
        max_chars = max(5, int(max_width / (size * 0.52)) - 3)
        text = text[:max_chars] + "..."
    c.setFont(font, size)
    c.drawCentredString(LABEL_W / 2, y, text)


def generate_pdf(df: pd.DataFrame, include_code: bool = True) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(LABEL_W, LABEL_H))

    for _, row in df.iterrows():
        code = str(row["Code"]).strip()
        ticket_type = str(row["Ticket Type"]).strip()

        # Layout for 50x50 mm
        margin = 3 * mm
        qr_size = 35 * mm
        qr_x = (LABEL_W - qr_size) / 2
        qr_y = 13.5 * mm if include_code else 11.5 * mm

        qr_img = make_qr_image(code)
        img_reader = ImageReader(qr_img)
        c.drawImage(img_reader, qr_x, qr_y, width=qr_size, height=qr_size, preserveAspectRatio=True, mask="auto")

        title_size = fit_font_size(ticket_type, LABEL_W - 2 * margin, 7)
        code_size = fit_font_size(code, LABEL_W - 2 * margin, 6)

        draw_centered_text(c, ticket_type, 7.2 * mm, "Helvetica-Bold", title_size, LABEL_W - 2 * margin)
        if include_code:
            draw_centered_text(c, code, 3.5 * mm, "Helvetica", code_size, LABEL_W - 2 * margin)

        c.showPage()

    c.save()
    buffer.seek(0)
    return buffer.read()


def get_printers() -> list[str]:
    try:
        result = subprocess.run(["lpstat", "-e"], capture_output=True, text=True, check=False)
        printers = [p.strip() for p in result.stdout.splitlines() if p.strip()]
        return printers
    except Exception:
        return []


def print_pdf(pdf_bytes: bytes, printer_name: str | None = None, copies: int = 1) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(pdf_bytes)
        tmp_path = tmp.name

    try:
        cmd = ["lp"]
        if printer_name:
            cmd.extend(["-d", printer_name])
        if copies > 1:
            cmd.extend(["-n", str(copies)])
        # Driver dependent. Actual media config should still be set in printer driver as 50x50mm.
        cmd.extend(["-o", "fit-to-page", tmp_path])
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode == 0:
            return True, result.stdout.strip() or "Print job sent."
        return False, result.stderr.strip() or result.stdout.strip()
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


st.set_page_config(page_title="QR Label 50x50 Generator", page_icon="🏷️", layout="centered")
st.title("🏷️ QR Label Generator 50×50 mm")
st.caption("Upload Excel/CSV → generate QR label PDF → print ke thermal printer seperti Clabel.")

with st.expander("Format data yang dibutuhkan", expanded=True):
    st.write("Kolom wajib: `Code` dan `Ticket Type`.")
    st.dataframe(pd.DataFrame({
        "Code": ["RWV-NK5-KHZ", "95Z-DPU-KBT"],
        "Ticket Type": ["[2 Day Pass] Normal Price", "[2 Day Pass] Normal Price"],
    }))

uploaded = st.file_uploader("Upload file Excel/CSV", type=["xlsx", "xls", "csv"])
include_code = st.checkbox("Tampilkan Code kecil di bawah Ticket Type", value=True)

if uploaded:
    try:
        raw_df = read_uploaded_file(uploaded)
        df = normalize_columns(raw_df)
        st.success(f"Data terbaca: {len(df)} label")
        st.dataframe(df.head(50), use_container_width=True)

        pdf_bytes = generate_pdf(df, include_code=include_code)
        filename = f"qr_labels_50x50_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

        st.download_button(
            "⬇️ Download PDF Label 50×50",
            data=pdf_bytes,
            file_name=filename,
            mime="application/pdf",
            use_container_width=True,
        )

        st.divider()
        st.subheader("Print")
        st.info("Untuk Bluetooth Clabel, pairing dulu di macOS/Windows sampai muncul sebagai printer. Setelah itu pilih printer di bawah. Kalau belum muncul, print manual dari PDF.")

        printers = get_printers()
        if printers:
            selected = st.selectbox("Pilih printer", printers)
            copies = st.number_input("Copies", min_value=1, max_value=100, value=1, step=1)
            if st.button("🖨️ Print sekarang", use_container_width=True):
                ok, msg = print_pdf(pdf_bytes, selected, copies)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)
        else:
            st.warning("Printer belum terdeteksi via sistem. Pairing/install driver Clabel dulu, lalu restart Streamlit.")

    except Exception as e:
        st.error(f"Error: {e}")
else:
    st.info("Upload file dulu untuk generate PDF.")
