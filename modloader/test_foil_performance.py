"""Performance Mode (the game's html.performance-mode) stops every foil animation, the Divine Rare's too; without it they move."""
import unittest
from pathlib import Path

CSS = (Path(__file__).with_name('studio-foils.css')).read_text(encoding='utf8')
MARKUP = ('<div class="studio-foil-divine studio-divine-sparks studio-ink-divine studio-ink"><div class="studio-foil-surface">'
          '<div class="studio-foil-circuit"></div></div></div>'
          + ''.join(f'<div class="studio-foil-{f}"><div class="studio-foil-surface"><div class="studio-foil-circuit"></div></div></div>'
                    for f in ('rare', 'super', 'ultra', 'secret', 'ultimate', 'ghost')))
MOVING = """()=>{const out=[];for(const el of document.querySelectorAll('div'))for(const ps of [null,'::before','::after']){
 const a=getComputedStyle(el,ps).animationName;if(a&&a!=='none')out.push(el.className+(ps||'')+': '+a)}return out}"""


class PerformanceMode(unittest.TestCase):
    def test_still_in_performance_mode(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                page = b.new_page()
                page.set_content(f'<html><style>{CSS}</style><body>{MARKUP}</body></html>')
                self.assertTrue(page.evaluate(MOVING), 'foils should move outside Performance Mode')
                page.evaluate("document.documentElement.classList.add('performance-mode')")
                self.assertEqual(page.evaluate(MOVING), [])
            finally:
                b.close()


if __name__ == '__main__':
    unittest.main()
