# Stage 4 cross-system contract — preparation only
Reviewed album main engine/electric_eye.py (847e5da62a42839e4633eef3f40d97aad5174a9e), electric_eye_sync.py (942ace0e6b5dcc7f73c16b3d471a3f8ce73ce99e), genres.py (b46a508d84698e7d29f60642a09edd55e76c0e34), future_genre.py and enrichment.py.
Confirmed static integration gap: snapshot_documents reads genre_mappings.json, artist_identity_overrides.json and proof/artist-index.json only. It does not consume genre_review_decisions.json or published genre membership evidence. Stage 2 rules therefore do not directly propagate via this import. Existing independently supported album facts are not necessarily incorrect.
Album STYLE_MAP intentionally projects detailed labels to broad overlapping families; Latin Jazz and Honky-Tonk already map; Celtic Rock, Neoclassical Metal, Cowpunk, Powerviolence and Jazz Manouche do not. Rap and Hip-Hop share broad hip_hop family, compatible with owner browsing policy if strict labels remain separate.
Proposed contract: publish versioned identity-bound reviewed artist facts with canonical labels, exclusions, evidence scope, provenance, taxonomy revision and content digest; consume only permitted facts, with stable MBID or corroborated existing bridge. Never export provider-restricted tags. Preserve album-specific evidence and manual locks; artist exclusions constrain artist fallback only. Prevent circular evidence: imported album artist facts cannot be re-exported as independent archive facts. Preserve prior validated cache on transport failure; invalidate superseded reviewed facts on valid revision change. Do not equate absence with exclusion. Reuse existing preview/production gates.
Acceptance matrix:
1. Springsteen and GNR reviewed genres reach matching artist fallback; no Axl/E Street transfer.
2. Homonym or mismatched MBID withheld; name-only match cannot publish genre.
3. Prior owner removal cannot return through stale artist cache; independently verified album/event genre remains eligible.
4. New authorized genre aliases map to existing broad calendar families, no new broad filter without approval.
5. Exact album evidence and manual locks retain precedence.
6. Source revision changes invalidate stale reviewed cache; outage retains last validated snapshot; partial publication rejected.
7. No reciprocal-import evidence loop; no restricted provider metadata copied.
8. Index-only refresh leaves calendar unchanged; next full refresh consumes new approved facts.
9. Complete exception ledger and counts, not only capped samples; repeat runs idempotent.
10. Run both repositories' full regression suites and existing publication verification; compare actual retained cohorts before promotion.
No production changes. Runtime behavior and workflow deployment status still require verification. Stage 3 held candidates remain in previous checkpoint; independent verification not completed.