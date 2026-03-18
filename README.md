# 🛒 Blinkit Scraper

A robust web scraping suite designed to extract product data dynamically from Blinkit. It handles Cloudflare challenges, dynamically scrolls to load hidden products, and parses comprehensive product information into a clean CSV format.

## 🚀 Features

- **Streamlit Web UI (`app.py`)**: An intuitive interface to launch the browser and configure the scraping job for a specific location.
- **Smart Scraping Engine (`main.py`)**: Uses `undetected_chromedriver` to evade bot protections, handles dynamically scrolling React components, and saves the full rendered HTML of product pages.
- **Advanced Data Extraction (`extract_data.py`)**: Parses the saved HTML files to extract detailed attributes like Item Name, MRP, Sales Price, Discount, Unit, and Category. It intelligently prefers JSON-LD structured data and hidden preloaded state schemas, falling back to CSS selectors when necessary.

## 📦 Requirements

Ensure you have Python installed. Install the required dependencies using:

```bash
pip install -r requirements.txt
```

### Key Libraries Used:
- `selenium` & `undetected-chromedriver`: Web automation and Cloudflare bypass.
- `beautifulsoup4`: HTML parsing.
- `streamlit`: User interface frontend.
- `pyzbar`, `opencv-python`: Utilities (if used for barcodes).

## 🛠️ Usage Guide

### 1. Using the Streamlit UI (Recommended)
Run the Streamlit application to use the interactive interface:

```bash
streamlit run app.py
```
- A web UI will open on your local browser.
- Set the location name and the subcategory link.
- Click **"Launch Browser"** and wait for Chrome to open. Switch to Chrome and manually set your location if necessary.
- Return to the UI and click **"Start Scraping"**. The HTML files of individual product pages will be saved progressively.

### 2. Scraping Directly via CLI
If you prefer not to use the UI, you can edit `main.py`:
- Update `SUBCATEGORY_LINKS` with target URLs.
- Update `LOCATION_NAME` if required.
- Run the scraper:
  ```bash
  python main.py
  ```

### 3. Extracting Data to CSV
After scraping, you'll have a folder filled with cached HTML pages (`blinkit_scrape_output`). Extract this raw data into a structured CSV file by running:

```bash
python extract_data.py
```
This will parse all `.html` files in the output directory and generate `products_data.csv`.

## 📁 Output Structure

The scraper will create output directories and cleanly separate your cached page sources and your parsed CSV exports.

- `blinkit_scrape_output/` - Contains subdirectories of all cached `.html` files for products.
- `products_data.csv` - The final parsed data containing the extracted product attributes.

## ⚠️ Notes
- Depending on Blinkit's bot protection updates, you may still occasionally face Cloudflare challenge blocks. 
- Ensure you use an up-to-date version of Google Chrome compatible with `undetected_chromedriver`.
