"""Optional UI replay. Needs Python Playwright and system Chromium."""
import os, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    for width, height in [(1240, 820), (375, 812)]:
        page = browser.new_page(viewport={'width': width, 'height': height})
        errors = []
        page.on('pageerror', lambda ex: errors.append(str(ex)))
        page.goto(Path(__file__).with_name('Tidebird.html').resolve().as_uri())
        if os.getenv('TIDEBIRD_CAPTURE'):
            page.screenshot(path=f'tide{width}.png', full_page=True)
        page.click('#sound')
        assert page.inner_text('#sound') == '♫ Sound on'
        page.click('#sound')
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        page.keyboard.press('ArrowLeft')
        assert page.inner_text('#steps') == '0'
        page.keyboard.press('Space')
        assert page.inner_text('#steps') == '1'
        page.click('#undo')
        assert page.inner_text('#steps') == '0'
        page.click('#map .can')
        page.keyboard.press('r')
        assert page.inner_text('#steps') == '0'
        page.click('#levels button:nth-child(2)')
        page.keyboard.press('h')
        assert 'Wait here' in page.inner_text('#log')
        page.click('#levels button:first-child')
        for i, par in enumerate([11, 11, 17, 20, 23]):
            assert int(page.inner_text('#par')) == par, page.inner_text('#par')
            for j in range(par):
                page.keyboard.press('h')
                assert page.locator('.target.can').count() == 1
                page.click('.target')
                assert int(page.inner_text('#steps')) == j+1
            assert page.is_visible('#next') and 'perfect' in page.inner_text('#note')
            page.click('#next')
        assert page.inner_text('#levels').count('✓') == 5
        assert not errors, errors
        print(width, 'ok')
        page.close()
    browser.close()
