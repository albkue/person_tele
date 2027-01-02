"""JobNet.com.kh IT listing.

List: category page, links matching `a[href^='/job/']` (link text is the job title).
No company or detail parsing yet: the site answered HTTP 522 when this was written.
If it breaks: fix `link_selector` / `url` in config/sources.yaml.
"""
from src.collectors.html_links import HtmlLinksCollector


class JobNetCollector(HtmlLinksCollector):
    type = "jobnet"
