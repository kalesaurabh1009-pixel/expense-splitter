# Expense Splitter and Receipt Scanner

A Python app for students who share a flat, a hostel room or a trip. Add your bills and it shows who owes whom. It can also read a receipt photo and fill in the bill for you.

![Settle up page](screenshots/settle-up.png)

## What it does

- **Splits group bills** equally, by exact amounts, by percentage or by shares
- **Suggests who should pay whom**, with at most one payment fewer than the number of people
- **Reads receipts** (JPG, PNG, WEBP, PDF) and picks out the shop, date, total and category
- **Tracks monthly pocket money** and shows a safe amount to spend per day
- **Exports** bills to CSV

![Receipt scan page](screenshots/receipt-scan.png)

## How it works

1. OpenCV cleans up the receipt image.
2. Tesseract OCR turns the image into text.
3. Regular expressions find the shop, date, amount and payment method.
4. SQLite stores the expenses on your own computer.
5. Streamlit shows the app in the browser.

Money is stored as whole paise instead of decimals, so shares always add up to the exact bill.

## Run it

You need Python and [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) installed.

```bash
git clone https://github.com/kalesaurabh1009-pixel/expense-splitter.git
cd expense-splitter
pip install -r requirements.txt
streamlit run app.py
```

## Tests

```bash
python -m unittest tests/test_splitter.py tests/test_pipeline.py
```

## Files

| File | Purpose |
|---|---|
| `app.py` | Main app and pages |
| `splitter.py` | Split and settlement maths |
| `splitter_db.py`, `splitter_ui.py` | Group storage and the splitter page |
| `ocr_engine.py`, `parser.py` | Receipt reading |
| `database.py` | Expense storage |
| `sample_receipts/` | Made-up receipts for testing |

## Known limits

- Data is saved on one computer. There is no login or sync yet.
- Dark and tilted photos are straightened and brightened before reading. If the total still can't be read clearly, for example under a stain, the app leaves it blank for you to type.
- Blurry, very faded, sideways or handwritten receipts may still be read wrongly, so check the details before saving.

## How this was made

The idea is mine. I built the app with help from AI tools and made my own changes to the code.
