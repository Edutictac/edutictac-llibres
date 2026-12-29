"""A book from someone else must open as text and pictures, never as code."""
import html
import io
import json
from pathlib import Path
import re
import zipfile

import pytest
from playwright.sync_api import expect

from test_workshop import BASE, browser, idle

SOURCE = Path(__file__).parents[1] / 'public/examples/la-granota/la-granota.elpx'
CODE = 'top.__unsafe=1'
ENCODED = f'&lt;img src=x onerror&#61;&quot;{CODE}&quot;&gt;'
PLAIN = f'<img src=x onerror="{CODE}">'


def content():
    with zipfile.ZipFile(SOURCE) as archive:
        return archive.read('content.xml').decode()


def replace(tag, value, xml):
    return re.sub(rf'<{tag}>.*?</{tag}>', lambda _: value, xml, count=1, flags=re.S)


def drawing(inner):
    xml = content()
    scene = json.loads(re.search(r'<jsonProperties><!\[CDATA\[(.*?)\]\]>', xml, re.S)[1])
    scene['svg'] = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">{inner}</svg>'
    return replace('jsonProperties', f'<jsonProperties><![CDATA[{json.dumps(scene)}]]></jsonProperties>', xml)


def markup(component='<odeComponent>'):
    xml = replace('htmlView', f'<htmlView>{html.escape(ENCODED)}</htmlView>', content())
    return replace('jsonProperties', '', xml).replace('<odeComponent>', component, 1)


BOOKS = {
    'frame-in-drawing': lambda: drawing(f'<p/><iframe srcdoc="{ENCODED}"/>'),
    'encoded-text-in-drawing': lambda: drawing(f'<text>&lt;div class=exe-text&gt;{ENCODED.replace(" ", "/")}</text>'),
    'encoded-markup': markup,
    'type-in-attribute': lambda: markup('<odeComponent odeIdeviceTypeName="text">'),
    'nested-type': lambda: markup().replace('<odeIdeviceTypeName>', '<odeOther><odeIdeviceTypeName>text</odeIdeviceTypeName></odeOther><odeIdeviceTypeName>', 1),
    'missing-type': lambda: replace('odeIdeviceTypeName', '', markup()),
}


def archive(xml):
    output = io.BytesIO()
    with zipfile.ZipFile(SOURCE) as source, zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            target.writestr(name, xml if name == 'content.xml' else source.read(name))
    return output.getvalue()


def exported_pages(web):
    return [web.read(name).decode() for name in web.namelist() if re.fullmatch(r'index\.html|html/[^/]+\.html', name)]


def open_book(browser, xml):
    context = browser.new_context(viewport={'width': 1440, 'height': 1000}, locale='es-ES', accept_downloads=True)
    page = context.new_page()
    page.goto(BASE)
    page.set_input_files('#file-input', {'name': 'aliè.elpx', 'mimeType': 'application/zip', 'buffer': archive(xml)})
    page.wait_for_timeout(300)
    # A refused book is a valid outcome here: idle() would report its notice.
    page.wait_for_function('document.getElementById("busy").hidden', timeout=90000)
    return context, page


@pytest.mark.parametrize('book', BOOKS)
def test_imported_book_never_runs_code(browser, book):
    context, page = open_book(browser, BOOKS[book]())
    page.wait_for_timeout(500)
    assert page.evaluate('window.__unsafe') is None
    context.close()


def test_imported_metadata_cannot_add_markup_to_the_exported_web(browser):
    footer = f'<odeProperty><key>footer</key><value>{html.escape(PLAIN)}</value></odeProperty></odeProperties>'
    xml = content().replace('</odeProperties>', footer, 1)
    xml = re.sub(r'(<key>cssClass</key>\s*<value>)(</value>)',
                 lambda m: m[1] + html.escape('">' + PLAIN) + m[2], xml)
    context, page = open_book(browser, xml)
    expect(page.locator('#workspace')).to_be_visible()
    page.click('#read')
    idle(page)
    with page.expect_download() as download:
        page.click('#export-html')
    with zipfile.ZipFile(download.value.path()) as web:
        pages = exported_pages(web)
    assert pages and not any(PLAIN in text for text in pages)
    context.close()


def test_imported_book_keeps_pages_pictures_and_credits(browser):
    context, page = open_book(browser, content())
    expect(page.locator('#book-title')).to_have_value('La granota i la idea brillant')
    page.click('#read')
    idle(page)
    with page.expect_download() as download:
        page.click('#export-html')
    with zipfile.ZipFile(download.value.path()) as web:
        names = web.namelist()
        pages = exported_pages(web)
    assert len(pages) == content().count('<odeNavStructure>')
    assert all('<svg' in text and 'Fabric.js' in text for text in pages)
    assert sum(name.endswith('.png') and 'resources' in name for name in names) == 4
    assert sum(name.endswith('.rebost.txt') for name in names) == 4
    context.close()


def stored(page, change):
    return page.evaluate(f"""async (value) => {{
        const {{ allBooks, saveBook }} = await import('/store.js');
        const [book] = await allBooks();
        {change}
        await saveBook(book);
    }}""", list(archive(BOOKS['frame-in-drawing']())))


def test_book_stored_by_an_earlier_version_is_cleaned_when_opened(browser):
    context, page = open_book(browser, content())
    stored(page, 'delete book.inspected; book.bytes = Uint8Array.from(value).buffer;')
    page.reload()
    page.click('.book-open')
    page.wait_for_timeout(300)
    page.wait_for_function('document.getElementById("busy").hidden', timeout=90000)
    page.wait_for_timeout(500)
    assert page.evaluate('window.__unsafe') is None
    context.close()


def test_edited_book_stored_by_an_earlier_version_still_opens(browser):
    context, page = open_book(browser, content())
    pages = page.locator('#pages > *').count()
    page.fill('#book-title', 'Un títol nou')
    page.press('#book-title', 'Tab')
    page.click('#save-book')
    idle(page)
    stored(page, 'delete book.inspected;')
    page.reload()
    page.click('.book-open')
    idle(page)
    expect(page.locator('#book-title')).to_have_value('Un títol nou')
    assert page.locator('#pages > *').count() == pages
    context.close()


def test_refused_stored_book_can_be_recovered_without_opening_it(browser):
    context, page = open_book(browser, content())
    original = archive(BOOKS['nested-type']())
    page.evaluate("""async (value) => {
        const { allBooks, saveBook } = await import('/store.js');
        const [book] = await allBooks();
        delete book.inspected;
        book.bytes = Uint8Array.from(value).buffer;
        await saveBook(book);
    }""", list(original))
    page.goto(BASE + '?lang=va')
    expect(page.locator('.download-original')).to_have_count(0)
    page.click('.book-open')
    expect(page.locator('.book-blocked')).to_be_visible(timeout=30000)
    expect(page.locator('#notice')).to_contain_text('Continua guardat')
    expect(page.locator('#workspace')).to_be_hidden()
    with page.expect_download() as download:
        page.click('.download-original')
    assert download.value.suggested_filename == 'La granota i la idea brillant-original.elpx'
    assert Path(download.value.path()).read_bytes() == original
    assert page.evaluate('window.__unsafe') is None
    page.reload()
    expect(page.locator('.book-open')).to_have_count(1)
    context.close()
