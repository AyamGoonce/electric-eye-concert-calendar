/* Offline-only discovery selection using verified thread metadata and optional
   user-supplied, public, unquoted post text. No HTTP, no publication, no body retention. */
'use strict';
const fs=require('node:fs');
const {makeMatcher}=require('./bridge');
const {normalizedThread}=require('./registry');
const DAY=86400000;
function selectDiscussions(index,snapshots,now=Date.now()) {
  if(!Array.isArray(snapshots)||snapshots.length>50000)throw Error('Invalid offline snapshots');
  const matcher=makeMatcher(index), artists=Object.create(null), seen=new Set();
  const candidates=new Map();
  function add(row,slug,matchType) {
    if(!candidates.has(slug)) candidates.set(slug,new Map());
    const threads=candidates.get(slug), old=threads.get(row.threadId);
    const rank={'title':0,'opening-post':1,'repeated-replies':2};
    if(!old||rank[matchType]<rank[old.matchType])threads.set(row.threadId,{...row,matchType});
  }
  // The thread association must come from the supplied, verified post
  // snapshot. A native ProBoards permalink does not encode the thread ID.
  function postLink(post,threadId) {
    if(!post || post.threadId!==threadId || typeof post.postId!=='string' ||
       !/^[1-9][0-9]{0,15}$/.test(post.postId) ||
       post.postUrl!=='https://electriceye.freeforums.net/post/'+post.postId+'/thread')return null;
    return {postId:post.postId,postUrl:post.postUrl,postThreadId:threadId};
  }
  function matches(text) {
    if(typeof text!=='string'||text.length>100000)return new Set();
    return new Set(matcher.matchPostLines(text.split(/\r\n|\r|\n/u)).flat().map(hit=>hit.slug));
  }
  for(const snapshot of snapshots) {
    const n=normalizedThread(snapshot);
    if(!n||n.threadId!==snapshot.threadId||snapshot.status!=='public-board-verified'||![4,11].includes(snapshot.boardId))continue;
    const age=now-Date.parse(snapshot.verifiedAt);
    if(!Number.isFinite(age)||age<0||age>7*DAY)continue;
    if(seen.has(n.threadId))throw Error('Duplicate verified thread');
    seen.add(n.threadId);
    const activity=typeof snapshot.lastActivityAt==='string'?Date.parse(snapshot.lastActivityAt):NaN;
    const row={...n,boardId:snapshot.boardId,verifiedAt:snapshot.verifiedAt,status:snapshot.status,
      ...(Number.isFinite(activity)&&activity>0&&activity<=Date.parse(snapshot.verifiedAt)?{lastActivityAt:new Date(activity).toISOString()}:{})};
    for(const hit of matcher.matchThreadTitle(n.title))add(row,hit.slug,'title');
    // No implicit body ingestion. Only explicitly marked, caller-provided
    // unquoted text from public posts is eligible for this offline experiment.
    if(snapshot.textScope!=='public-unquoted-post-text')continue;
    const opening=postLink(snapshot.openingPost,n.threadId);
    if(opening)for(const slug of matches(snapshot.openingPost.text))add({...row,...opening},slug,'opening-post');
    if(!Array.isArray(snapshot.replies)||snapshot.replies.length>500)continue;
    const counts=new Map(), replySeen=new Set(), postIds=new Set(opening?[opening.postId]:[]);
    for(const post of snapshot.replies) {
      const link=postLink(post,n.threadId);
      if(!link||postIds.has(link.postId))continue;
      postIds.add(link.postId);
      const text=post.text;
      if(typeof text!=='string'||text.length>100000)continue;
      const key=text.trim().replace(/\s+/gu,' ').toLocaleLowerCase('en-US');
      if(!key||replySeen.has(key))continue;
      replySeen.add(key);
      for(const slug of matches(text)) {
        const hits=counts.get(slug)||[];
        hits.push(link);
        counts.set(slug,hits);
      }
    }
    for(const [slug,hits] of counts)if(hits.length>=2) {
      // Choose the earliest independently matching post by its stable ID.
      hits.sort((a,b)=>a.postId.length-b.postId.length||a.postId.localeCompare(b.postId));
      add({...row,...hits[0]},slug,'repeated-replies');
    }
  }
  const rank={'title':0,'opening-post':1,'repeated-replies':2};
  for(const [slug,threads] of candidates) {
    const rows=[...threads.values()];
    const titles=rows.filter(row=>row.matchType==='title');
    // Priority is per artist across threads, not per thread. Conversation
    // fallback is displayed only in the absence of a title match.
    artists[slug]=(titles.length?titles:rows).sort((a,b)=>rank[a.matchType]-rank[b.matchType]||Number(b.threadId)-Number(a.threadId));
  }
  return {schemaVersion:1,stage:'offline-discovery-preview',publicationEnabled:false,artists};
}
if(require.main===module) {
  const [indexPath,snapshotPath]=process.argv.slice(2);
  if(!indexPath||!snapshotPath)throw Error('Pass the artist index and offline verified snapshots');
  console.log(JSON.stringify(selectDiscussions(JSON.parse(fs.readFileSync(indexPath)),JSON.parse(fs.readFileSync(snapshotPath))),null,2));
}
module.exports={selectDiscussions};
