"""
Core scraping functionality for novel websites.
Supports both static (requests) and dynamic (Selenium) content.
"""

import asyncio
import aiohttp
import re
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from contextlib import contextmanager
from typing import List, Dict, Optional, Tuple
import logging
import time
import threading
from dataclasses import dataclass

from config import SiteConfig, config_manager

logger = logging.getLogger(__name__)


@dataclass
class Chapter:
    """Represents a single chapter."""
    number: int
    title: str
    url: str
    content: Optional[str] = None


@dataclass
class NovelData:
    """Represents a complete novel."""
    title: str
    chapters: List[Chapter]
    source_url: str
    domain: str


class RequestScraper:
    """Handles scraping using requests library for static content."""
    
    def __init__(self):
        self.session = self._create_session()
    
    def _create_session(self) -> requests.Session:
        """Create a requests session with retry strategy."""
        session = requests.Session()
        
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"]
        )
        
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        return session
    
    def get_page_content(self, url: str, config: SiteConfig) -> Optional[str]:
        """Fetch page content using requests."""
        try:
            headers = config.get_headers()
            response = self.session.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            
            # Add delay to be respectful
            time.sleep(config.rate_limit_delay)
            
            return response.text
            
        except requests.RequestException as e:
            logger.error(f"Request failed for {url}: {e}")
            return None


class SeleniumScraper:
    """Handles scraping using Selenium for dynamic content."""
    
    def __init__(self):
        self._driver_lock = threading.Lock()
    
    @contextmanager
    def _get_driver(self):
        """Context manager for safe Selenium driver usage."""
        driver = None
        try:
            with self._driver_lock:
                driver = self._create_driver()
                yield driver
        except Exception as e:
            logger.error(f"Selenium driver creation failed: {e}")
            raise
        finally:
            if driver:
                try:
                    driver.quit()
                except Exception as e:
                    logger.warning(f"Error closing driver: {e}")
    
    def _create_driver(self) -> webdriver.Chrome:
        """Create a Chrome driver with optimized options."""
        options = Options()
        options.add_argument('--headless=new')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('--log-level=3')
        options.add_argument('--silent')
        options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')
        # Suppress GPU/WebGL warnings
        options.add_argument('--enable-unsafe-swiftshader')
        options.add_argument('--disable-software-rasterizer')
        options.add_argument('--disable-gpu-sandbox')
        # Suppress logging to stderr for cleaner output
        options.add_experimental_option('excludeSwitches', ['enable-automation', 'enable-logging'])
        options.add_experimental_option('useAutomationExtension', False)
        # Suppress specific error messages
        prefs = {
            'logging': {
                'level': 'OFF'
            }
        }
        options.add_experimental_option('prefs', prefs)
        
        service = ChromeService(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        
        # Hide automation indicators
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        return driver
    
    def get_page_content(self, url: str, config: SiteConfig, wait_selector: str) -> Optional[str]:
        """Fetch page content using Selenium."""
        try:
            with self._get_driver() as driver:
                driver.get(url)
                
                # Wait for the crucial element to load
                WebDriverWait(driver, 20).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, wait_selector))
                )
                
                # Add delay to be respectful
                time.sleep(config.rate_limit_delay)
                
                return driver.page_source
                
        except Exception as e:
            logger.error(f"Selenium failed for {url}: {e}")
            return None
    
    def get_novlove_chapters(self, url: str, config: SiteConfig) -> Optional[str]:
        """Special method for novlove.com to load all chapters via scrolling."""
        try:
            with self._get_driver() as driver:
                driver.get(url)
                
                # Wait for initial content to load
                WebDriverWait(driver, 20).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, config.chapters_selector))
                )
                
                # Scroll down multiple times to trigger loading more chapters
                last_height = driver.execute_script("return document.body.scrollHeight")
                scroll_attempts = 0
                max_scroll_attempts = 10
                
                while scroll_attempts < max_scroll_attempts:
                    # Scroll to bottom
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    
                    # Wait for new content to load
                    time.sleep(2)
                    
                    # Check if new content was loaded
                    new_height = driver.execute_script("return document.body.scrollHeight")
                    if new_height == last_height:
                        # Try clicking "See more" button if it exists
                        try:
                            see_more_button = driver.find_element(By.CSS_SELECTOR, ".showmore a, .btn:contains('See more'), .load-more")
                            if see_more_button.is_displayed():
                                driver.execute_script("arguments[0].click();", see_more_button)
                                time.sleep(2)
                        except:
                            pass
                        
                        # Check again after potential click
                        new_height = driver.execute_script("return document.body.scrollHeight")
                        if new_height == last_height:
                            break  # No more content to load
                    
                    last_height = new_height
                    scroll_attempts += 1
                
                # Count total chapters found
                chapter_links = driver.find_elements(By.CSS_SELECTOR, config.chapters_selector)
                logger.info(f"Found {len(chapter_links)} chapters after scrolling")
                
                # Add delay to be respectful
                time.sleep(config.rate_limit_delay)
                
                return driver.page_source
                
        except Exception as e:
            logger.error(f"Novlove chapter loading failed for {url}: {e}")
            return None


class NovelScraper:
    """Main scraper class that coordinates between different scraping methods."""
    
    def __init__(self):
        self.request_scraper = RequestScraper()
        self.selenium_scraper = SeleniumScraper()
    
    def scrape_novel(self, url: str, chapter_limit: Optional[int] = None) -> Optional[NovelData]:
        """Scrape a complete novel from its table of contents page."""
        try:
            parsed_url = urlparse(url)
            domain = parsed_url.netloc.replace('www.', '')
            
            config = config_manager.get_config(domain)
            if not config:
                logger.error(f"Unsupported domain: {domain}")
                return None
            
            logger.info(f"Scraping novel from {domain}")
            
            # Get table of contents page
            toc_content = self._get_page_content(url, config, config.chapters_selector)
            if not toc_content:
                logger.error(f"Failed to get table of contents from {url}")
                return None
            
            # Parse novel title and chapters
            soup = BeautifulSoup(toc_content, "html.parser")
            title = self._extract_title(soup, config)
            chapters = self._extract_chapters(soup, config, url)
            
            if not chapters:
                logger.error("No chapters found")
                return None
            
            # Apply chapter limit if specified
            if chapter_limit and chapter_limit < len(chapters):
                chapters = chapters[:chapter_limit]
                logger.info(f"Limited to {chapter_limit} chapters")
            
            logger.info(f"Found {len(chapters)} chapters for '{title}'")
            
            return NovelData(
                title=title,
                chapters=chapters,
                source_url=url,
                domain=domain
            )
            
        except Exception as e:
            logger.error(f"Error scraping novel from {url}: {e}")
            return None
    
    def _get_page_content(self, url: str, config: SiteConfig, wait_selector: str) -> Optional[str]:
        """Get page content using the appropriate method."""
        if config.requires_js:
            # Special handling for novlove.com to load all chapters
            if config.domain == 'novlove.com':
                return self.selenium_scraper.get_novlove_chapters(url, config)
            else:
                return self.selenium_scraper.get_page_content(url, config, wait_selector)
        else:
            return self.request_scraper.get_page_content(url, config)
    
    def _extract_title(self, soup: BeautifulSoup, config: SiteConfig) -> str:
        """Extract novel title from the page."""
        title_element = soup.select_one(config.title_selector)
        if title_element:
            return title_element.get_text(strip=True)
        return "Unknown Title"
    
    def _extract_chapter_number(self, title: str) -> Optional[int]:
        """Extract chapter number from title (e.g., 'Chapter 1970: Title' -> 1970)."""
        # Try to find a number in the title
        # Common patterns: "Chapter 1970", "Ch. 1970", "1970", etc.
        patterns = [
            r'chapter\s+(\d+)',  # "Chapter 1970" or "chapter 1970"
            r'ch\.\s*(\d+)',    # "Ch. 1970" or "ch.1970"
            r'^(\d+)',          # Starts with number
            r'(\d+)',           # Any number
        ]
        
        for pattern in patterns:
            match = re.search(pattern, title, re.IGNORECASE)
            if match:
                try:
                    return int(match.group(1))
                except (ValueError, IndexError):
                    continue
        return None
    
    def _extract_chapters(self, soup: BeautifulSoup, config: SiteConfig, base_url: str) -> List[Chapter]:
        """Extract chapter information from the table of contents."""
        links = soup.select(config.chapters_selector)
        chapters = []
        
        # Reverse to get chronological order (oldest first) since most sites list newest first
        for i, element in enumerate(reversed(links)):
            a_tag = element if element.name == 'a' else element.find('a')
            if not a_tag or not a_tag.get('href'):
                continue
            
            chapter_title = a_tag.get_text(strip=True) or element.get_text(strip=True)
            chapter_url = urljoin(base_url, a_tag['href'])
            
            # Try to extract actual chapter number from title, fallback to index+1
            chapter_number = self._extract_chapter_number(chapter_title)
            if chapter_number is None:
                chapter_number = i + 1
            
            chapters.append(Chapter(
                number=chapter_number,
                title=chapter_title,
                url=chapter_url
            ))
        
        return chapters
    
    def download_chapter_content(self, chapter: Chapter, config: SiteConfig) -> Optional[str]:
        """Download content for a single chapter."""
        try:
            content = self._get_page_content(chapter.url, config, config.content_selector)
            if not content:
                logger.warning(f"Failed to get page content for chapter: {chapter.title} ({chapter.url})")
                return None
            
            soup = BeautifulSoup(content, "html.parser")
            content_element = soup.select_one(config.content_selector)
            
            if not content_element:
                logger.warning(f"Content selector '{config.content_selector}' found no element for chapter: {chapter.title}")
                # Try alternative selectors
                alternative_selectors = [
                    'div.chapter-content',
                    'div#chapter-content',
                    'div.content',
                    'article',
                    'div.text',
                    'div.novel-content'
                ]
                for alt_selector in alternative_selectors:
                    content_element = soup.select_one(alt_selector)
                    if content_element:
                        logger.info(f"Found content using alternative selector: {alt_selector}")
                        break
                
                if not content_element:
                    logger.error(f"No content found for chapter: {chapter.title} - tried selector: {config.content_selector}")
                    return None
            
            # Extract paragraphs
            paragraphs = content_element.find_all('p', recursive=False)
            if not paragraphs:
                paragraphs = content_element.find_all('p')
            
            if not paragraphs:
                # Fallback: get all text content
                text_content = content_element.get_text(separator='\n\n', strip=True)
                if text_content and len(text_content.strip()) > 10:  # Ensure we have meaningful content
                    return text_content
                else:
                    logger.warning(f"Content element found but appears empty for chapter: {chapter.title}")
                    return None
            
            extracted_text = '\n\n'.join(p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True))
            if not extracted_text or len(extracted_text.strip()) < 10:
                logger.warning(f"Extracted text is too short for chapter: {chapter.title}")
                return None
            
            return extracted_text
            
        except Exception as e:
            logger.error(f"Error downloading content for chapter {chapter.title}: {e}", exc_info=True)
            return None


class AsyncNovelDownloader:
    """Asynchronous downloader for better performance."""
    
    def __init__(self, scraper: NovelScraper, max_concurrent: int = 3):
        self.scraper = scraper
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
    
    async def download_novel_content(self, novel_data: NovelData, progress_callback=None) -> List[Chapter]:
        """Download all chapter content asynchronously."""
        config = config_manager.get_config(novel_data.domain)
        if not config:
            raise ValueError(f"No config found for domain: {novel_data.domain}")
        
        async def download_single_chapter(session, chapter):
            """Download a single chapter with rate limiting."""
            async with self.semaphore:
                # Add delay to be respectful
                await asyncio.sleep(config.rate_limit_delay)
                
                try:
                    content = await self._fetch_chapter_async(session, chapter, config)
                    chapter.content = content
                    
                    if progress_callback:
                        progress_callback(chapter)
                    
                    return chapter
                    
                except Exception as e:
                    logger.error(f"Failed to download chapter {chapter.number} ({chapter.title}): {e}", exc_info=True)
                    chapter.content = None  # Return None instead of error string
                    return chapter
        
        # Use aiohttp for async requests
        connector = aiohttp.TCPConnector(limit=self.max_concurrent)
        timeout = aiohttp.ClientTimeout(total=30)
        
        async with aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers=config.get_headers()
        ) as session:
            
            tasks = [download_single_chapter(session, chapter) for chapter in novel_data.chapters]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Filter out exceptions and chapters with no content
            successful_chapters = []
            for result in results:
                if isinstance(result, Chapter) and result.content is not None:
                    successful_chapters.append(result)
                elif isinstance(result, Chapter) and result.content is None:
                    logger.warning(f"Skipping chapter {result.number} ({result.title}) - no content downloaded")
                else:
                    logger.error(f"Chapter download failed with exception: {result}")
            
            return successful_chapters
    
    async def _fetch_chapter_async(self, session: aiohttp.ClientSession, chapter: Chapter, config: SiteConfig) -> str:
        """Fetch chapter content using aiohttp."""
        if config.requires_js:
            # For JS-heavy sites, we still need to use Selenium
            # This is a limitation - we can't easily make Selenium async
            return self.scraper.download_chapter_content(chapter, config)
        
        try:
            async with session.get(chapter.url) as response:
                response.raise_for_status()
                html_content = await response.text()
                
                soup = BeautifulSoup(html_content, "html.parser")
                content_element = soup.select_one(config.content_selector)
                
                if not content_element:
                    # Try alternative selectors
                    alternative_selectors = [
                        'div.chapter-content',
                        'div#chapter-content',
                        'div.content',
                        'article',
                        'div.text',
                        'div.novel-content'
                    ]
                    for alt_selector in alternative_selectors:
                        content_element = soup.select_one(alt_selector)
                        if content_element:
                            logger.info(f"Found content using alternative selector: {alt_selector}")
                            break
                    
                    if not content_element:
                        logger.error(f"Content not found for {chapter.url} using selector: {config.content_selector}")
                        return None
                
                paragraphs = content_element.find_all('p', recursive=False)
                if not paragraphs:
                    paragraphs = content_element.find_all('p')
                
                if not paragraphs:
                    # Fallback: get all text content
                    text_content = content_element.get_text(separator='\n\n', strip=True)
                    if text_content and len(text_content.strip()) > 10:
                        return text_content
                    else:
                        logger.warning(f"Content element found but appears empty for {chapter.url}")
                        return None
                
                extracted_text = '\n\n'.join(p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True))
                if not extracted_text or len(extracted_text.strip()) < 10:
                    logger.warning(f"Extracted text is too short for {chapter.url}")
                    return None
                
                return extracted_text
                
        except Exception as e:
            logger.error(f"Async fetch failed for {chapter.url}: {e}")
            return f"[ERROR: {str(e)}]"
