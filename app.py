import streamlit as st
import time
from typing import List

# Import our scraper functions
# Note: we import main as a module. 
# Ensure main.py is in the same directory or python path.
import main as scraper_module

st.set_page_config(page_title="Blinkit Scraper", layout="wide")

st.title("🛒 Blinkit Scraper UI")

# --- Session State Management ---
if 'driver' not in st.session_state:
    st.session_state.driver = None

if 'logs' not in st.session_state:
    st.session_state.logs = []

def log(message):
    st.session_state.logs.append(message)

# --- Sidebar Inputs ---
with st.sidebar:
    st.header("Configuration")
    location_name = st.text_input("📍 Location Name", value="Mumbai")
    subcategory_link = st.text_input("🔗 Subcategory Link", value="")
    
    st.markdown("---")
    st.markdown("**Instructions:**")
    st.markdown("1. Click **Launch Browser**.")
    st.markdown("2. In the browser, set your location manually.")
    st.markdown("3. Come back and click **Start Scraping**.")

# --- Main Area ---

col1, col2 = st.columns(2)

with col1:
    if st.button("🚀 Launch Browser", use_container_width=True):
        if st.session_state.driver is None:
            try:
                with st.spinner("Launching Chrome..."):
                    st.session_state.driver = scraper_module.init_driver(headless=False)
                st.success("Browser Launched! Please set location now.")
                log("Browser launched.")
            except Exception as e:
                st.error(f"Failed to launch browser: {e}")
        else:
            st.warning("Browser is already open.")

with col2:
    if st.button("🕷️ Start Scraping", use_container_width=True, disabled=(st.session_state.driver is None)):
        if st.session_state.driver:
            if not subcategory_link:
                st.error("Please enter a subcategory link.")
            else:
                try:
                    with st.spinner("Scraping in progress... check terminal for detailed logs..."):
                        log(f"Starting scrape for: {subcategory_link}")
                        
                        # Calculate next output folder (html_1, html_2, ...)
                        # We use the main module's output base if available or assume 'blinkit_scrape_output'
                        from pathlib import Path
                        base = Path("blinkit_scrape_output")
                        idx = 1
                        while True:
                            out_dir = base / f"html_{idx}"
                            if not out_dir.exists():
                                break
                            idx += 1
                        
                        log(f"Saving to: {out_dir}")
                        
                        # Call the scraper function with output_dir
                        scraper_module.scrape_subcategories(
                            [subcategory_link], 
                            driver_instance=st.session_state.driver, 
                            output_dir=out_dir
                        )
                        
                        st.success(f"Scraping Completed! Saved to {out_dir}")
                        log("Scraping completed.")
                except Exception as e:
                    st.error(f"Scraping failed: {e}")
                    log(f"Error: {e}")
        else:
            st.error("Please launch the browser first.")

# --- Logs Display ---
st.subheader("📋 Activity Log")
log_container = st.container()
with log_container:
    for msg in reversed(st.session_state.logs):
        st.text(f"> {msg}")

# --- Cleanup Button ---
if st.button("🛑 Close Browser & Reset"):
    if st.session_state.driver:
        st.session_state.driver.quit()
        st.session_state.driver = None
        st.session_state.logs = []
        st.rerun()
