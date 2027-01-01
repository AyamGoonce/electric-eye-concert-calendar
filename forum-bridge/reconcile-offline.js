/* node reconcile-offline.js INDEX SNAPSHOT PREVIOUS OUTPUT (all local files) */
'use strict';
const fs=require('node:fs');
const {reconcile}=require('./registry');
const [indexPath,snapshotPath,previousPath,outputPath]=process.argv.slice(2);
if (!indexPath||!snapshotPath||!previousPath||!outputPath) throw Error('Provide index, snapshot, previous path (or -), output path');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const result=reconcile(read(indexPath),read(snapshotPath),previousPath==='-'?undefined:read(previousPath));
const tmp=outputPath+'.tmp';
fs.writeFileSync(tmp,JSON.stringify(result,null,2)+'\n');
fs.renameSync(tmp,outputPath);
console.log(JSON.stringify({retained:result.records.length,matched:result.records.filter(x=>x.artistSlugs.length).length,publication:'disabled'}));
