
import os
import json
import csv
import re
from pathlib import Path
from bs4 import BeautifulSoup

# Configuration
INPUT_DIR = Path("blinkit_scrape_output")
OUTPUT_CSV = "products_data.csv"

# Fields to extract
FIELDS = [
    "Item_name", "Unit", "MRP", "Sales_price", "Discount", 
    "Category", "Sub_Category", "Brand", "Tax_percent", "HSN_Code", "Product_URL"
]

def clean_text(text):
    if not text:
        return ""
    return re.sub(r'\s+', ' ', text).strip()

def extract_from_html(file_path):
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        soup = BeautifulSoup(content, "html.parser")

        # --- BLOCK DETECTION ---
        if soup.title and "Just a moment" in soup.title.string:
            print(f"Skipping {file_path.name} (Cloudflare Blocked)")
            return None
        if "challenge-platform" in content or "cf-turnstile" in content:
             print(f"Skipping {file_path.name} (Challenge Page)")
             return None

        data = {f: "" for f in FIELDS}
        data["HSN_Code"] = "missing"
        data["Tax_percent"] = "Inclusive of all taxes" # Default as usually stated



        # Strategy 1: JSON-LD (Best Source)
        json_ld_scripts = soup.find_all("script", type="application/ld+json")
        product_json = None
        breadcrumbs_json = None
        
        for script in json_ld_scripts:
            try:
                js = json.loads(script.string)
                if isinstance(js, dict):
                    if js.get("@type") == "Product":
                        product_json = js
                    if js.get("@type") == "BreadcrumbList":
                        breadcrumbs_json = js
            except:
                pass
        
        # --- Extract from JSON-LD ---
        if product_json:
            data["Item_name"] = product_json.get("name", "")
            data["Product_URL"] = product_json.get("url", "")
            
            # Brand
            brand_val = product_json.get("brand")
            if isinstance(brand_val, dict):
                data["Brand"] = brand_val.get("name", "")
            elif isinstance(brand_val, str):
                data["Brand"] = brand_val
            
            # Price
            offers = product_json.get("offers", {})
            if isinstance(offers, dict):
                price = offers.get("price")
                if price:
                    data["Sales_price"] = str(price)
        
        # Category from Breadcrumbs
        if breadcrumbs_json and "itemListElement" in breadcrumbs_json:
            items = breadcrumbs_json["itemListElement"]
            # Usually the second to last item is the subcategory, or just take the path
            cats = [item.get("item", {}).get("name", "") for item in items if item.get("item", {}).get("name")]
            # Filter out "blinkit.com" or "Home"
            clean_cats = [c for c in cats if "blinkit" not in c.lower() and "home" not in c.lower()]
            
            # Remove product name from tails if it matches
            if clean_cats and data["Item_name"] and clean_cats[-1].lower().strip() == data["Item_name"].lower().strip():
                clean_cats.pop()

            if clean_cats:
                data["Sub_Category"] = " > ".join(clean_cats)
        # We search in the visible text or specific common structures
        if not data["Sub_Category"]:
            # Pattern: Home / <Category> / <Maybe Subcat> / ...
            # We look for a sequence starting with Home / and capture the immediate next part
            text_content = soup.get_text(" ", strip=True)
            # Regex explanation:
            # Home\s*/\s*  -> Matches "Home /" with optional spaces
            # ([^/]+)      -> Captures the Category (everything until next /)
            # \s*/         -> Matches the following slash
            bc_match = re.search(r"Home\s*/\s*([^/]+)\s*/", text_content, re.IGNORECASE)
            if bc_match:
                cat_candidate = bc_match.group(1).strip()
                # Validate candidate (not too long, not empty)
                if cat_candidate and len(cat_candidate) < 50:
                    data["Sub_Category"] = cat_candidate

        # --- Cleanup Soup for HTML Fallback ---
        # DISABLED: Current logic is too aggressive and deletes product details
        # Remove "Similar products", "People also bought" sections to avoid false matches (e.g. MRP)
        # for markers in ["Similar products", "People also bought", "Top products in this category"]:
        #     found = soup.find(string=lambda t: t and markers in t)
        #     if found:
        #         container = found.find_parent("div", style=re.compile(r"grid-column:\s*span 12"))
        #         if container:
        #             parent = container.parent
        #             if parent:
        #                 for sib in parent.find_next_siblings():
        #                     sib.decompose()
        #                 parent.decompose()
        #         else:
        #              try:
        #                  found.parent.parent.parent.decompose()
        #              except:
        #                  pass

        # --- HTML Fallback / Supplement ---
        
        # Name (if missing)
        if not data["Item_name"]:
            # Try specific class
            name_div = soup.find("div", class_=re.compile(r"tw-text-500 tw-font-extrabold"))
            if name_div:
                data["Item_name"] = clean_text(name_div.get_text())
                
        # Category (Fallback from folder structure)
        if not data["Sub_Category"]:
            data["Sub_Category"] = file_path.parent.name.replace("_", " ")

        # Unit
        # Strategy: Look for "Select Unit" header and find the selected option or list
        # Often found in: <div class="tw-text-300 tw-font-semibold">Select Unit</div>
        if not data["Unit"]:
            select_unit_header = soup.find(string="Select Unit")
            if select_unit_header:
                 # The units are usually in siblings or children of the container
                 # We look for the "selected" unit which often has a specific style or just the first one if strictly one
                 # Try finding "150 g" type pattern in proximity
                 container = select_unit_header.find_parent("div").find_parent("div")
                 if container:
                     # Look for text nodes that look like units
                     unit_candidates = container.find_all(string=re.compile(r'\d+\s*(?:g|ml|l|kg|pcs|pack)', re.IGNORECASE))
                     for candid in unit_candidates:
                         c_text = clean_text(candid)
                         if len(c_text) < 20: # Sanity check length
                             data["Unit"] = c_text
                             break
        
        # Fallback Unit: specific class seen in "D'lecta" example
        if not data["Unit"]:
             # <div class="tw-text-200 tw-font-medium tw-text-left" ...>150 g</div>
             # CSS selector for multiple classes
             unit_divs = soup.select("div.tw-text-200.tw-font-medium")
             for ud in unit_divs:
                 txt = clean_text(ud.get_text())
                 if re.match(r'^\d+(\.\d+)?\s*(?:g|ml|l|kg|pcs|pack|pieces|units)$', txt, re.IGNORECASE):
                     data["Unit"] = txt
                     break

        # Old generic fallback
        if not data["Unit"]:
            unit_div = soup.find("div", class_=re.compile(r"tw-text-300 tw-font-semibold"))
            if unit_div:
                 # This selector is a bit generic, might pick up other things, be careful
                 text = clean_text(unit_div.get_text())
                 # Heuristic: Units usually contain digits and (ml, l, g, kg, pcs, etc)
                 if re.search(r'\d', text) and len(text) < 20: 
                     data["Unit"] = text
        
        # Use filename as fallback for ID/URL reconstruction if extraction failed
        if not data["Product_URL"]:
             # file: 12872_Amul_Gold_...
             parts = file_path.stem.split("_")
             if parts[0].isdigit():
                 pid = parts[0]
                 data["Product_URL"] = f"https://blinkit.com/prn/{'-'.join(parts[1:]).lower()}/prid/{pid}"

        # Strategy 2: Hidden JSON State (window.grofers.PRELOADED_STATE)
        # Many products have MRP hidden in this JSON blob even if not displayed as strikethrough
        json_state_match = re.search(r'window\.grofers\.PRELOADED_STATE\s*=\s*({.*})', content)
        if json_state_match:
            try:
                state_json = json.loads(json_state_match.group(1))
                # Path to MRP: ui > pdp > bffPdp > bffData > tracking > le_meta > custom_data > seo > mrp
                try:
                    seo_data = state_json.get("ui", {}).get("pdp", {}).get("bffPdp", {}).get("bffData", {}).get("tracking", {}).get("le_meta", {}).get("custom_data", {}).get("seo", {})
                    json_mrp = seo_data.get("mrp")
                    if json_mrp:
                         data["MRP"] = str(json_mrp)
                except:
                    pass
            except:
                pass

        # Pricing (MRP vs Sales)
        # Sales Price is usually present
        # MRP: Look for strikethrough text (Secondary check if JSON didn't yield result or to confirm)
        if not data["MRP"]:
            # Look for strikethrough text explicitly
            mrp_tags = soup.find_all(class_=re.compile(r"line-through"))
            for mrp_tag in mrp_tags:
                mrp_text = clean_text(mrp_tag.get_text())
                # Must look like a price (digits, maybe decimal)
                if re.search(r'\d', mrp_text):
                     mrp_val = re.sub(r"[^0-9.]", "", mrp_text)
                     if mrp_val:
                         # Sanity check: MRP should usually be >= Sales Price if both exist
                         try:
                             if data["Sales_price"] and float(mrp_val) < float(data["Sales_price"]):
                                 continue # Probably not the MRP if less than sales price
                         except:
                             pass
                         data["MRP"] = mrp_val
                         break
        
        # If MRP missing, we leave it blank as requested
        # if not data["MRP"] and data["Sales_price"]:
        #     data["MRP"] = data["Sales_price"]
        
        # Ensure Sales Price is captured if JSON failed
        if not data["Sales_price"]:
             # Look for bold price text
             price_tag = soup.find(class_=re.compile(r"tw-text-400 tw-font-bold")) # Based on snippet
             if price_tag:
                 sp_text = clean_text(price_tag.get_text())
                 data["Sales_price"] = re.sub(r"[^0-9.]", "", sp_text)

        # Refine Unit if still missing: extract from Name
        if not data["Unit"] and data["Item_name"]:
            # Check for patterns like "500 ml", "1 kg" at end of name
            match = re.search(r'(\d+\s*(?:ml|l|g|kg|pcs|pieces|pack))', data["Item_name"], re.IGNORECASE)
            if match:
                data["Unit"] = match.group(1)

        # Discount
        if data["MRP"] and data["Sales_price"]:
            try:
                m = float(data["MRP"])
                s = float(data["Sales_price"])
                if m > s:
                    diff = m - s
                    perc = (diff / m) * 100
                    data["Discount"] = f"{perc:.1f}% OFF"
                    data["MRP"] = str(m) # Normalize
                    data["Sales_price"] = str(s)
                else:
                    data["Discount"] = "0%"
            except:
                data["Discount"] = "Error"

        # Final Validation
        if not data["Item_name"]:
            # If we couldn't even find a name, this page is likely garbage or fully broken
            # Don't return partial data with just Category
            return None

        return data

    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return None

def main():
    all_data = []
    
    if not INPUT_DIR.exists():
        print(f"Input directory {INPUT_DIR} does not exist.")
        return

    print(f"Scanning {INPUT_DIR}...")
    files = list(INPUT_DIR.rglob("*.html"))
    print(f"Found {len(files)} HTML files.")

    for i, file_path in enumerate(files):
        if i % 50 == 0:
            print(f"Processing {i}/{len(files)}...")
        
        extracted = extract_from_html(file_path)
        if extracted:
            all_data.append(extracted)

    # Write to CSV
    if all_data:
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(all_data)
        print(f"\nSuccessfully wrote {len(all_data)} records to {OUTPUT_CSV}")
    else:
        print("No data extracted.")

if __name__ == "__main__":
    main()
