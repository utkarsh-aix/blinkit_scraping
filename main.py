import time
import re
import warnings
from pathlib import Path
from typing import List, Dict, Any, Optional

import requests
import undetected_chromedriver as uc
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By

warnings.filterwarnings("ignore")

# ----------------------------- EDIT THIS ------------------------------------
# Provide direct subcategory URLs here (only these will be processed)
SUBCATEGORY_LINKS: List[str] = [
    'https://blinkit.com/cn/dairy-breakfast/milk/cid/14/922',
]
# Location Configuration (Leave empty to use default/detected location)
LOCATION_NAME: str = "Mumbai"
# --------------------------------------------------------------------------

# Output config
OUTPUT_DIR = Path("blinkit_scrape_output")
HTML_DIR = "product_htmls"

# Timeouts / wait params
LOCATION_SET_WAIT = 5.0
SCROLL_PAUSE = 1.5
PAGE_LOAD_WAIT = 2.0
MAX_SCROLL_ATTEMPTS = 100

# ----------------------------- helpers -------------------------------------
def init_driver(headless: bool = False) -> uc.Chrome:
    opts = uc.ChromeOptions()
    if headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--no-sandbox")
    
    driver = uc.Chrome(options=opts, version_main=144)
    try:
        driver.maximize_window()
    except Exception:
        pass
    driver.set_page_load_timeout(60)
    return driver

def ensure_cloudflare_passed(driver):
    """
    Checks if Cloudflare challenge is present and waits for it to pass.
    """
    max_wait = 180  # seconds
    start_time = time.time()
    
    while True:
        try:
            title = driver.title.lower()
            body_text = driver.execute_script("return document.body.innerText || ''").lower()
            
            # Common Cloudflare titles and content
            is_blocked = False
            if "just a moment" in title or "security" in title or "challenge" in title or "attention" in title:
                is_blocked = True
            if "verifying you are human" in body_text or "cloudflare" in body_text:
                if "just a moment" in title or "blinkit.com" not in title:  # heuristic
                     is_blocked = True

            if is_blocked:
                print(f"    [Cloudflare] Challenge detected (Title: {driver.title}). Waiting...")
                time.sleep(5)
                
                # Check timeout
                if time.time() - start_time > max_wait:
                    print(f"    [Cloudflare] Timeout waiting for challenge to pass.")
                    break
            else:
                # Challenge passed or not present
                break
        except Exception as e:
            # Driver might be disconnected or other issue
            break

def sanitize_filename(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9\-_ ]", "", (name or "")).strip().replace(" ", "_")

def save_html_file(html: str, product_id: str, product_name: str, subcategory_name: str, output_root: Path = None) -> Path:
    if output_root:
        # Flattened structure for UI runs: blinkit_scrape_output/html_N/file.html
        out_dir = output_root
    else:
        # Default structured output: blinkit_scrape_output/product_htmls/Category/file.html
        out_dir = OUTPUT_DIR / HTML_DIR / sanitize_filename(subcategory_name)
        
    out_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{product_id}_{sanitize_filename(product_name)[:50]}.html"
    path = out_dir / fname
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path

def set_location(driver, location_name: str):
    """
    Sets the delivery location on Blinkit.
    """
    if not location_name:
        return

def set_location(driver, location_name: str):
    """
    Pauses execution to allow the user to manually set the location in the browser.
    """
    print(f"\n" + "="*60)
    print(f"USER ACTION REQUIRED: Set Location to '{location_name or 'Your Choice'}'")
    print("="*60)
    print("1. Go to the open Chrome browser window.")
    print("2. Click 'Select Location' or 'Delivery in...' at the top.")
    print(f"3. Type and select your desired location (e.g., '{location_name}').")
    print("4. Ensure the products page reloads with the new location.")
    print("-" * 60)
    input(f"Press Enter here after you have set the location to '{location_name}'... ")
    print("Resuming scraper...\n")
    time.sleep(2)

# ------------------------ Scrolling & Scraping ------------------------------

def find_scrollable_container(driver):
    """
    Finds the best candidate for scrolling. 
    1. Looks for #plpContainer
    2. Looks for element with largest scrollHeight > clientHeight
    """
    # 1. Try specific ID used by Blinkit
    try:
        plp = driver.find_element(By.ID, "plpContainer")
        return plp
    except:
        pass

    # 2. Heuristic search
    best = None
    best_diff = 0
    try:
        # Check potential containers (div/main)
        elems = driver.find_elements(By.CSS_SELECTOR, "div[class*='Container'], div[class*='List'], main, section")
        for el in elems:
            try:
                diff = driver.execute_script("var e=arguments[0]; return (e.scrollHeight||0)-(e.clientHeight||0);", el)
                if diff > 100 and diff > best_diff:
                    best = el
                    best_diff = diff
            except:
                continue
    except:
        pass
    
    return best

def extract_visible_products(driver, seen_ids: set) -> List[Dict[str, str]]:
    """
    Scrapes currently visible products from DOM.
    Supports both <a> tags and clickable <div> cards (Blinkit often uses divs with numeric IDs).
    """
    new_products = []
    
    # 1. Try finding product cards by numeric ID (common in Blinkit PLP)
    try:
        # Find divs with IDs that start with a digit (simple heuristic)
        # We target the plpContainer to be safe
        cards = driver.find_elements(By.CSS_SELECTOR, "#plpContainer div[id]")
        for card in cards:
            try:
                uid = card.get_attribute("id")
                # Check if ID is numeric (product IDs are usually integers)
                if uid and uid.isdigit():
                    pid = uid
                    if pid in seen_ids:
                        continue
                        
                    # Extract Name
                    text = card.text.strip()
                    lines = text.split('\n')
                    # Name is usually one of the first few non-empty lines
                    name = ""
                    for line in lines:
                        if len(line) > 5 and "MINS" not in line and "OFF" not in line and "₹" not in line:
                            name = line
                            break
                    if not name:
                         name = "Unknown Product"
                    
                    # Cleanup Name
                    name = re.sub(r'\s+', ' ', name).strip()
                    clean_name = re.sub(r"[^a-zA-Z0-9\-_]", "", name.lower().replace(" ", "-"))
                    
                    new_products.append({"id": pid, "name": name, "clean_name": clean_name})
                    seen_ids.add(pid)
            except:
                continue
    except:
        pass

    # 2. Fallback: Try anchor tags (for some pages or older layouts)
    try:
        # Patterns: /prn/<name>/prid/<id> or /product/?prid=<id>
        anchors = driver.find_elements(By.CSS_SELECTOR, "a[href*='/prn/'], a[href*='/product/']")
        
        for a in anchors:
            try:
                href = a.get_attribute("href")
                if not href:
                    continue
                    
                # Extract Name
                name = (a.text or "").strip()
                if not name:
                    try:
                        img = a.find_element(By.TAG_NAME, "img")
                        name = img.get_attribute("alt") or img.get_attribute("title") or ""
                    except:
                        pass
                if not name:
                    try:
                        name = driver.execute_script("return arguments[0].innerText||arguments[0].textContent||'';", a).strip()
                    except:
                        pass
                
                name = re.sub(r'\s+', ' ', name).strip()
                if not name:
                    name = "Unknown Product"

                pid = None
                clean_name = ""
                
                if "/prn/" in href:
                    m = re.search(r"/prn/([^/]+)/prid/([^/?#]+)", href)
                    if m:
                        clean_name = m.group(1)
                        pid = m.group(2)
                elif "prid=" in href:
                    m = re.search(r"prid=([^&]+)", href)
                    if m:
                        pid = m.group(1)
                
                if pid and pid not in seen_ids:
                    if not clean_name:
                        clean_name = re.sub(r"[^a-zA-Z0-9\-_]", "", name.lower().replace(" ", "-"))
                    
                    new_products.append({"id": pid, "name": name, "clean_name": clean_name})
                    seen_ids.add(pid)
            except:
                continue
    except:
        pass
    
    return new_products

def scroll_and_scrape(driver) -> List[Dict[str, str]]:
    """
    Scrolls the container and scrapes products at each step to catch everything.
    """
    container = find_scrollable_container(driver)
    all_products = []
    seen = set()
    
    # Scrape initial view
    all_products.extend(extract_visible_products(driver, seen))
    
    if container:
        print(f"    [Smart Scroll] Scrolling container: {container.tag_name} (ID: {container.get_attribute('id')})")
        
        last_scrollHeight = driver.execute_script("return arguments[0].scrollHeight", container)
        
        for i in range(MAX_SCROLL_ATTEMPTS):
            # Scroll to next chunk
            driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", container)
            time.sleep(SCROLL_PAUSE)
            
            # Scrape new items
            new_items = extract_visible_products(driver, seen)
            if new_items:
                all_products.extend(new_items)
                print(f"    [Smart Scroll] Found {len(new_items)} new products (Total: {len(all_products)})")
            
            new_scrollHeight = driver.execute_script("return arguments[0].scrollHeight", container)
            
            if new_scrollHeight == last_scrollHeight:
                # Wiggle
                driver.execute_script("arguments[0].scrollTop -= 50;", container)
                time.sleep(0.5)
                driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", container)
                time.sleep(1.0)
                new_scrollHeight = driver.execute_script("return arguments[0].scrollHeight", container)
                
                # Scrape again after wiggle
                new_items = extract_visible_products(driver, seen)
                if new_items:
                    all_products.extend(new_items)
                    print(f"    [Smart Scroll] Found {len(new_items)} new products after wiggle (Total: {len(all_products)})")
                
                if new_scrollHeight == last_scrollHeight:
                    print(f"    [Smart Scroll] Reached bottom after {i} steps.")
                    break
            
            last_scrollHeight = new_scrollHeight
            
    else:
        print("    [Smart Scroll] No scrollable container found. Falling back to window scroll.")
        last_height = driver.execute_script("return document.body.scrollHeight")
        for i in range(MAX_SCROLL_ATTEMPTS):
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(SCROLL_PAUSE)
            
            new_items = extract_visible_products(driver, seen)
            if new_items:
                all_products.extend(new_items)
            
            new_height = driver.execute_script("return document.body.scrollHeight")
            if new_height == last_height:
                break
            last_height = new_height

            if new_height == last_height:
                break
            last_height = new_height

    # DEBUG: Save page source to check what's visible
    try:
        with open("debug_category.html", "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        print("    [DEBUG] Saved debug_category.html")
    except:
        pass

    return all_products

# ----------------------------- main flow -----------------------------------
def scrape_subcategories(subcategory_links: List[str], driver_instance=None, output_dir=None):
    if not subcategory_links:
        print("⚠ SUBCATEGORY_LINKS is empty — add urls at the top of the script.")
        return
        
    if driver_instance:
         driver = driver_instance
    else:
         driver = init_driver(headless=False)
         
    try:
        try:
             if not driver_instance:
                  if subcategory_links:
                       driver.get(subcategory_links[0])
                       time.sleep(3)
                       set_location(driver, LOCATION_NAME)
        except Exception as e:
             print(f"Location Setup Error: {e}")

        for sidx, link in enumerate(subcategory_links):
            print("\n" + "=" * 60)
            print(f"[{sidx+1}/{len(subcategory_links)}] Subcategory: {link}")
            print("=" * 60)
            try:
                driver.get(link)
                ensure_cloudflare_passed(driver)
                
                time.sleep(PAGE_LOAD_WAIT)
                subcat_name = link.split("/cn/")[-1].split("/")[0].replace("-", " ").title()
                
                print("    Scrolling and scraping products...")
                products = scroll_and_scrape(driver)
                
                print(f"  Found {len(products)} total unique products")
                if not products:
                    print("  ⚠ No products found — continuing to next subcategory")
                    continue
                for pidx, prod in enumerate(products):
                    print(f"\n  Product [{pidx+1}/{len(products)}] {prod['name'][:80]}")
                    try:
                        prod_url = f"https://blinkit.com/prn/{prod['clean_name']}/prid/{prod['id']}"
                        driver.get(prod_url)
                        ensure_cloudflare_passed(driver)
                        time.sleep(PAGE_LOAD_WAIT)
                        page_html = driver.page_source
                        
                        # Verify we didn't get a block page saved
                        if "Just a moment" in driver.title:
                             print("    ⚠ Still seeing Cloudflare challenge, skipping save.")
                             continue
                             
                        saved_path = save_html_file(page_html, prod["id"], prod["name"], subcat_name, output_root=output_dir)
                        print(f"    ✓ Saved HTML: {saved_path}")
                    except Exception as e:
                        print(f"    ✗ Error processing product: {e}")
                        continue
            except Exception as e:
                print(f"  ✗ Error opening subcategory link: {e}")
                continue
    finally:
        # Only quit if we created the driver
        if not driver_instance:
            try:
                driver.quit()
            except Exception:
                pass

if __name__ == "__main__":
    scrape_subcategories(SUBCATEGORY_LINKS)
