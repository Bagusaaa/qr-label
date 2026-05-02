# QR Label Streamlit 50x50 mm

## Install
```bash
cd qr_label_streamlit
python -m pip install -r requirements.txt
```

## Run
```bash
streamlit run app.py
```

## Data format
Kolom wajib:
- Code
- Ticket Type

## Printing
Untuk Bluetooth Clabel:
1. Pairing printer dulu di macOS/Windows.
2. Pastikan printer muncul di system printer list.
3. Set ukuran media/label di driver: 50 x 50 mm.
4. Dari Streamlit, pilih printer dan klik Print.

Kalau printer belum muncul, download PDF lalu print manual dari Preview/Adobe dengan scaling Actual Size / 100%.
