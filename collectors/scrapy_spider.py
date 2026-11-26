"""
Scrapy Spider for Polite Institutional Faculty Directory Collection (Section 2 & 7).
Can be invoked via `scrapy runspider collectors/scrapy_spider.py -a start_url=...`.
"""
from __future__ import annotations

import scrapy

from collectors.institutional_collectors import parse_html_directory


class InstitutionalDirectorySpider(scrapy.Spider):
    name = "brd_institutional_directory"
    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "CONCURRENT_REQUESTS": 2,
        "DOWNLOAD_DELAY": 2.0,
        "USER_AGENT": "BangladeshResearchDirectory/1.0 (+https://brd.org.bd; mailto:directory-ops@brd.org.bd)",
        "LOG_LEVEL": "WARNING",
    }

    def __init__(self, start_url: str = "", *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.start_urls = [start_url] if start_url else []

    def parse(self, response: scrapy.http.Response):  # type: ignore[override]
        records = parse_html_directory(response.text, base_url=response.url)
        for rec in records:
            yield rec
