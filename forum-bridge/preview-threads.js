/* Offline preview: node preview-threads.js artist-index.json thread-metadata.json */
'use strict';
const fs = require('node:fs');
const bridge = require('./bridge.js');
const [indexPath, threadPath] = process.argv.slice(2);
if (!indexPath || !threadPath) throw new Error('Pass the published artist index and offline RSS metadata');
const index = JSON.parse(fs.readFileSync(indexPath, 'utf8'));
const items = JSON.parse(fs.readFileSync(threadPath, 'utf8'));
console.log(JSON.stringify(bridge.previewThreads(items, bridge.makeMatcher(index)), null, 2));
