/* Verify full and compact matcher behavior on every actual artist name/alias. */
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {makeMatcher} = require('./bridge');
const [source, compact] = process.argv.slice(2);
const index = JSON.parse(fs.readFileSync(source));
const dictionary = JSON.parse(fs.readFileSync(compact));
const expected = makeMatcher(index), actual = makeMatcher(dictionary);
assert.deepEqual([...actual.slugs].sort(), [...expected.slugs].sort());
let cases = 0;
for (const artist of index.artists) {
  for (const name of [artist.canonicalName, ...(artist.aliases||[]), ...(artist.alternateSpellings||[])]) {
    for (const sample of [name, 'The band '+name, name+' album', name.toLowerCase(), 'X'+name+'Z']) {
      assert.deepEqual(actual.match(sample), expected.match(sample), sample);
      cases++;
    }
  }
}
console.log(JSON.stringify({cases, visible:actual.slugs.length, records:dictionary.records.length}));
