#!/usr/bin/env python3
"""
Smart Redirect Checker - Traces URL redirects with intelligent logging
"""

import requests
import logging
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, unquote
import json
import hashlib


class RedirectChecker:
    def __init__(self, log_dir="logs"):
        """Initialize the redirect checker with logging configuration."""
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        # Create a unique log file for this session
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = self.log_dir / f"redirect_check_{timestamp}.log"
        
        # Setup logging
        self.setup_logging()
        
    def setup_logging(self):
        """Configure logging with both file and console handlers."""
        # Create formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # File handler
        file_handler = logging.FileHandler(self.log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        
        # Setup logger
        self.logger = logging.getLogger('RedirectChecker')
        self.logger.setLevel(logging.DEBUG)
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)
        
    def extract_url_info(self, url):
        """Extract useful information from a URL."""
        parsed = urlparse(url)
        return {
            'scheme': parsed.scheme,
            'domain': parsed.netloc,
            'path': parsed.path,
            'query_length': len(parsed.query) if parsed.query else 0,
            'has_fragment': bool(parsed.fragment)
        }
    
    def check_redirects(self, url, max_redirects=20, timeout=10):
        """
        Check redirects for a given URL with smart logging.
        
        Args:
            url: The URL to check
            max_redirects: Maximum number of redirects to follow
            timeout: Request timeout in seconds
        
        Returns:
            dict: Redirect chain information
        """
        self.logger.info("="*80)
        self.logger.info(f"Starting redirect check for: {url[:100]}...")
        self.logger.info("="*80)
        
        # Generate URL hash for identification
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        self.logger.info(f"URL Hash: {url_hash}")
        
        redirect_chain = []
        start_time = datetime.now()
        
        try:
            # Use a session to track redirects
            session = requests.Session()
            session.max_redirects = max_redirects
            
            # Disable SSL verification for tracking purposes (optional)
            # session.verify = False
            
            # Custom headers to mimic a real browser
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
            
            # First, get the initial URL info
            url_info = self.extract_url_info(url)
            self.logger.info(f"Initial URL domain: {url_info['domain']}")
            self.logger.info(f"Initial URL path: {url_info['path']}")
            
            # Make request with allow_redirects=False to manually track each redirect
            current_url = url
            redirect_count = 0
            
            while redirect_count < max_redirects:
                self.logger.info(f"\n--- Redirect #{redirect_count} ---")
                self.logger.info(f"Requesting: {current_url[:200]}...")
                
                response = session.get(
                    current_url,
                    headers=headers,
                    allow_redirects=False,
                    timeout=timeout
                )
                
                # Log response details
                self.logger.info(f"Status Code: {response.status_code}")
                self.logger.info(f"Response Headers: {dict(response.headers)}")
                
                # Store redirect info
                redirect_info = {
                    'step': redirect_count,
                    'url': current_url,
                    'status_code': response.status_code,
                    'domain': self.extract_url_info(current_url)['domain'],
                    'headers': dict(response.headers)
                }
                redirect_chain.append(redirect_info)
                
                # Check if this is a redirect
                if response.status_code in [301, 302, 303, 307, 308]:
                    if 'Location' in response.headers:
                        next_url = response.headers['Location']
                        
                        # Handle relative URLs
                        if not next_url.startswith('http'):
                            from urllib.parse import urljoin
                            next_url = urljoin(current_url, next_url)
                        
                        self.logger.info(f"→ Redirecting to: {next_url[:200]}...")
                        
                        # Detect redirect loops
                        if next_url in [r['url'] for r in redirect_chain]:
                            self.logger.warning("⚠️ Redirect loop detected!")
                            break
                        
                        current_url = next_url
                        redirect_count += 1
                    else:
                        self.logger.warning("Redirect status but no Location header")
                        break
                else:
                    # Final destination reached
                    self.logger.info(f"✓ Final destination reached (Status: {response.status_code})")
                    break
            
            # Summary
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            self.logger.info("\n" + "="*80)
            self.logger.info("REDIRECT CHAIN SUMMARY")
            self.logger.info("="*80)
            self.logger.info(f"Total Redirects: {redirect_count}")
            self.logger.info(f"Duration: {duration:.2f} seconds")
            self.logger.info(f"Initial Domain: {redirect_chain[0]['domain'] if redirect_chain else 'N/A'}")
            if len(redirect_chain) > 1:
                self.logger.info(f"Final Domain: {redirect_chain[-1]['domain']}")
            
            # Log unique domains visited
            unique_domains = set([r['domain'] for r in redirect_chain])
            self.logger.info(f"\nUnique Domains Visited ({len(unique_domains)}):")
            for domain in unique_domains:
                self.logger.info(f"  - {domain}")
            
            # Save detailed JSON log
            self.save_json_log(url_hash, redirect_chain, duration)
            
            return {
                'success': True,
                'redirect_count': redirect_count,
                'duration': duration,
                'chain': redirect_chain,
                'log_file': str(self.log_file)
            }
            
        except requests.exceptions.TooManyRedirects:
            self.logger.error(f"Too many redirects (>{max_redirects})")
            return {'success': False, 'error': 'Too many redirects'}
            
        except requests.exceptions.Timeout:
            self.logger.error(f"Request timeout after {timeout} seconds")
            return {'success': False, 'error': 'Timeout'}
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Request error: {str(e)}")
            return {'success': False, 'error': str(e)}
            
        except Exception as e:
            self.logger.error(f"Unexpected error: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def save_json_log(self, url_hash, redirect_chain, duration):
        """Save detailed redirect information as JSON."""
        json_file = self.log_dir / f"redirect_chain_{url_hash}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        json_data = {
            'timestamp': datetime.now().isoformat(),
            'url_hash': url_hash,
            'duration_seconds': duration,
            'redirect_count': len(redirect_chain) - 1,
            'redirect_chain': redirect_chain
        }
        
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, indent=2, ensure_ascii=False)
        
        self.logger.info(f"\n✓ Detailed JSON log saved: {json_file}")


def main():
    """Main entry point for the redirect checker."""
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python redirect_checker.py <URL>")
        print("Example: python redirect_checker.py https://example.com/redirect")
        sys.exit(1)
    
    url = sys.argv[1]
    
    # Create checker and run
    checker = RedirectChecker()
    result = checker.check_redirects(url)
    
    if result['success']:
        print(f"\n✓ Check complete! Found {result['redirect_count']} redirects in {result['duration']:.2f}s")
        print(f"✓ Log saved to: {result['log_file']}")
    else:
        print(f"\n✗ Check failed: {result['error']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
