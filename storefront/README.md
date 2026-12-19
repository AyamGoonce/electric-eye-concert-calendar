# Electric Eye international Apple recommendations

## Publication and rollout
The existing French payloads and generation remain untouched. `Update Apple Storefront Overlays` runs every 30 minutes at :17 and :47 and on manual dispatch. The international queue is bounded to 80 network requests and 100 completed post/market units per run, sharing caches across the archive. Priority is the six regression posts, then recent/new archive records with periodic refreshes. The target markets are US, UK, Canada, Germany and Australia, plus existing France. Monitor `proof/storefronts/manifest.json` on gh-pages. A local page can exist without playback/purchase entitlement; do not describe page verification as guaranteed streaming availability.

## Blogger
Back up the **current** Blogger theme. Run `python3 storefront/patch_theme.py CURRENT.xml NEW.xml` or use the supplied XML only if its source is your current theme. Upload the resulting full XML in Blogger > Theme > Restore. The patch checks expected sections and refuses to patch twice or alter a structurally different theme. French remains the fallback if a regional overlay is missing, empty, stale or invalid; it is explicitly labelled France. The selector remembers the user's override. No user login required.

## Country detection
Default: estimate country locally from IANA timezone and browser locale. No GPS, IP lookup, or third-party location provider. Device settings can be wrong. The manual override is authoritative. Optional: deploy `country-worker.js` in your own Cloudflare Workers account and copy its HTTPS endpoint. It returns only the network country, not the IP. Disable Worker invocation logging if desired and review privacy notice. In the Blogger theme, before the storefront client runs, set `window.EE_APPLE_COUNTRY_ENDPOINT` to that exact endpoint. Leave it unset until tested. No Cloudflare account or DNS migration is needed for browser estimation.

## Affiliate safety
Music and TV links retain the existing token; music uses global links with the app parameter. The Books pilot remains scoped to the four original articles, using the observed Toolbox format and campaign. Apple requires Toolbox links for Books; programmatic replicas still require attribution confirmation in Partnerize before expansion. Test clicks by country and check reporting. Local TV pages do not guarantee entitlement. Different country IDs for music are discovered using exact verified artist IDs; product-specific links require local verification, not path replacement.
