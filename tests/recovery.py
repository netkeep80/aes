"""Проверка старого адреса на синтетических строках, без реальных данных."""
import json
import base64
import sys
import shutil
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
url = "https://netkeep80.github.io/aes/"
stage = "aes-studio:AES2:work:/aes-studio/"
raw = {
    "aes-studio:AES2:work:/aes/": '  {"title":"учебный"}\n',
    "aes-studio:AES2:demo:wiring-1:/aes/": "",
    "aes-studio:AES2:work:/aes/:recovery": "{broken",
    "aes-studio:v1:/aes/": "not-json\n",
    "aes-studio:AES2:demo:other:/aes/": "\ud800",
}
with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
    d = Path(d)
    browser = pw.chromium.launch(executable_path=shutil.which("google-chrome") or shutil.which("chromium"))
    c = browser.new_context()
    def route(r):
        archive = r.request.url == url+"archive.html"
        r.fulfill(status=200,content_type="text/html; charset=utf-8",
                  headers={"Content-Disposition":"attachment; filename=archive.html"} if archive else {},
                  body=Path("dist/archive.html" if archive else "dist/index.html").read_bytes())
    if "--live" not in sys.argv: c.route(url+"**", route)
    # Получаем действительную учебную модель из проверенного архива.
    off = browser.new_context(offline=True)
    seed = off.new_page()
    seed.goto(Path("dist/archive.html").resolve().as_uri())
    common = seed.evaluate("JSON.stringify(makeDemo())")
    raw["aes-studio:AES2:work:/aes/"] = "  "+common+"\n"
    off.close()
    p = c.new_page()
    p.goto(url)
    expect(p.locator("#status")).to_have_text("Найдено строк: 0")
    expect(p.locator("#all")).to_be_disabled()
    p.evaluate("pairs=>pairs.forEach(([k,v])=>localStorage.setItem(k,v))",list(raw.items())+[(stage,"untouched"),("unrelated","secret")])
    before = p.evaluate("JSON.stringify(localStorage)")
    p.goto(url+"?project=demo")
    expect(p.locator("#status")).to_have_text("Найдено строк: 5")
    expect(p.get_by_role("link",name="Открыть AES Studio",exact=True)).to_have_attribute("href","https://netkeep80.github.io/aes-studio/")
    with p.expect_download() as e: p.locator("#all").click()
    e.value.save_as(d/"all.json")
    assert json.loads((d/"all.json").read_text(encoding="utf-8"))==raw
    for i,k in enumerate(sorted(raw)):
        b=p.locator("#drafts button").nth(i)
        if k.endswith("other:/aes/"):
            expect(b).to_be_disabled()
            continue
        with p.expect_download() as e: b.click()
        e.value.save_as(d/"raw.json")
        assert (d/"raw.json").read_bytes()==raw[k].encode()
    assert p.evaluate("JSON.stringify(localStorage)")==before
    link=p.get_by_role("link",name="Скачать автономную контрольную версию 2.2.0")
    expect(link).to_have_attribute("href","archive.html")
    if "--live" in sys.argv:
        with p.expect_download() as e: link.click()
        e.value.save_as(d/"archive.html")
    else:
        # Перехват ответа Chromium отменяет обычную загрузку; проверяем
        # фактический ответ по адресу ссылки без подмены его содержимого.
        encoded=p.evaluate("""async href=>{const response=await fetch(href);if(!response.ok)throw Error(response.status);const blob=await response.blob();return await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(blob)})}""",link.get_attribute("href"))
        (d/"archive.html").write_bytes(base64.b64decode(encoded))
    assert (d/"archive.html").read_bytes()==Path("dist/archive.html").read_bytes()
    off=browser.new_context(offline=True)
    page=off.new_page()
    page.goto((d/"archive.html").as_uri())
    expect(page.locator("#release")).to_have_text("2.2.0")
    (d/"valid.json").write_text(raw["aes-studio:AES2:work:/aes/"],encoding="utf-8")
    page.locator("#importfile").set_input_files(d/"valid.json")
    page.get_by_role("dialog").get_by_role("button",name="Открыть",exact=True).click()
    assert page.evaluate("JSON.stringify(model)")==common
    assert p.evaluate("JSON.stringify(localStorage)")==before
    browser.close()
    print("PASS raw values, empty/malformed/surrogate, path separation, exact archive download, offline opening")
