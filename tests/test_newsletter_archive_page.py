"""Regression tests for the collapsible public newsletter archive."""
import json
import shutil
import subprocess
import unittest

from bs4 import BeautifulSoup
from newsletter.archive_page import render_archive_page


class ArchivePageTests(unittest.TestCase):
    def test_independent_closed_native_sections(self):
        doc = BeautifulSoup(render_archive_page(), "html.parser")
        groups = doc.select("details.edition-group")
        self.assertEqual(len(groups), 3)
        for group, frequency in zip(groups, ("weekly", "monthly", "yearly")):
            self.assertFalse(group.has_attr("open"))
            self.assertFalse(group.has_attr("name"))
            self.assertIn(frequency.title(), group.summary.get_text())
            self.assertIsNotNone(group.summary.find(id=frequency + "-count"))
            self.assertIsNotNone(group.find("ul", id=frequency))

    @unittest.skipUnless(shutil.which("node"), "Node is not available")
    def test_archive_counts_links_empty_and_error(self):
        source = BeautifulSoup(render_archive_page(), "html.parser").script.get_text()
        result = subprocess.run(["node", "-e", r"""
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = JSON.parse(fs.readFileSync(0, 'utf8'));
const frequencies = ['weekly', 'monthly', 'yearly'];
const mk = () => ({children: [], appendChild(x) { this.children.push(x); },
    replaceChildren(...x) { this.children = x; }});
async function simulate(editions, ok=true) {
    const ids = Object.fromEntries(frequencies.flatMap(f => [[f,mk()],[f+'-count',mk()]]));
    const document = {getElementById(id) { return ids[id]; }, createElement: mk};
    await vm.runInNewContext(source, {
        document, URL, location: {href: 'https://newsletter.electriceyerock.com/archives/'},
        fetch: async () => ({ok, json: async () => ({editions})})
    });
    return ids;
}
(async () => {
    const item = (path, label) => ({path,label});
    const weekly = Array.from({length: 52}, (_,i) => {
        const week = String(52-i).padStart(2,'0');
        return item('weekly/2026-W'+week+'.html','Week '+week);
    });
    const data = await simulate({
        weekly: [...weekly, item('https://example.com','Bad link')],
        monthly: [item('monthly/2026-12.html','December')],
        yearly: [item('yearly/2026.html','2026')]
    });
    assert.equal(data['weekly-count'].textContent,'(52)');
    assert.equal(data.weekly.children.length,52);
    assert.equal(data.weekly.children[0].children[0].href.href,
        'https://newsletter.electriceyerock.com/weekly/2026-W52.html');
    assert.equal(data.weekly.children[51].children[0].textContent,'Week 01');
    assert.equal(data['monthly-count'].textContent,'(1)');
    assert.equal(data['yearly-count'].textContent,'(1)');
    assert.equal(data.yearly.children[0].children[0].href.href,
        'https://newsletter.electriceyerock.com/yearly/2026.html');
    const old = await simulate({weekly,monthly:[]});
    assert.equal(old['yearly-count'].textContent,'(0)');
    assert.equal(old.yearly.children[0].textContent,'No editions published yet.');
    const failed = await simulate({},false);
    for(const f of frequencies) {
        assert.equal(failed[f+'-count'].textContent,'(Unavailable)');
        assert.equal(failed[f].children[0].textContent,'The archive is temporarily unavailable.');
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""], input=json.dumps(source), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
