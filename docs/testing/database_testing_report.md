# Testing Report – Database & Lead Management

| | |
|---|---|
| **Member** | Yeshna (Member 6) |
| **Module** | Database & Lead Management |
| **Branches / PRs** | Module: `feature/database` (PR #4, merged). Round 1 testing: `feature/database-testing` (PR #7, merged). Round 2 hardening: `feature/database-hardening` |
| **Last test run** | 10 December 2026 |
| **Result** | **122 / 122 automated tests passed, 0 failed.** Live check and stress test passed |
| **Test coverage** | **99%** of `lead_management.py` (lines + branches), 97% of the whole database module |
| **Final status** | ✅ **Completed and hardened.** End-to-end integration is pending until the other modules are merged |

## 1. Assigned responsibilities

SQLite database setup · Customers, Leads, Conversations, Messages, Lead Score Factors tables · Assignments and
Notes · relationships · lead create/update functions · conversation history · duplicate matching rules ·
reporting queries. All are implemented and tested.

## 2. What was done in round 2

The coordinator asked for:

1. A detailed database code review.
2. More edge-case testing.
3. Duplicate and invalid input handling.
4. Foreign key and relationship checks.
5. Persistence and restart testing.
6. Better automated test coverage.
7. Updated documentation and this report.

| Task | What was done |
|---|---|
| Code review | Line-by-line review of the database files, plus an independent second review. Each suspected problem was reproduced with a script before fixing. The open PRs (#8, #10, #11) were also checked for how they use the database (section 6). |
| Edge cases | 24 new tests: invalid input on every write function, score limits (0 and 100), Hindi and emoji text, SQL-injection text, an empty database, unused filters |
| Duplicates & invalid input | Duplicate matching made race-safe and chain-free. Every text, number and yes/no value is checked *before* saving. |
| Foreign keys & relationships | Safe `delete_lead`, enforced contact uniqueness on update, foreign keys checked in the real engine |
| Persistence & restart | Restart tests, plus a missing database folder, simultaneous requests and lead ids not reused |
| Coverage | 38 → **122 tests**. Branch coverage of `lead_management.py` **92% → 99%** |
| Docs | `docs/database.md` rewritten: input rules, duplicate rules, delete, deployment, schema changes |

## 3. Test summary

| Test file | Tests | Covers | Result |
|---|---:|---|---|
| `test_database.py` | 23 | Tables, CRUD, duplicates, scoring, chat, notifications, reports | ✅ 23 passed |
| `test_database_integrity.py` | 15 | CRUD, relationships, foreign keys, persistence after restart, round 1 bug fixes | ✅ 15 passed |
| `test_database_edge_cases.py` | 24 | Invalid input, limits, unusual text, untested branches | ✅ 24 passed |
| `test_database_reliability.py` | 60 | Round 2 review findings: rollback, simultaneous requests, delete, duplicates, contact rules, paging, number/text checks | ✅ 60 passed |
| **Total** | **122** | | **122 passed, 0 failed** |

The 41 round 2 tests that target a bug **failed on the old code** and pass now. The rest check normal
behaviour that must keep working.

### Requested test areas

| Area (from the coordinator's list) | Key checks | Result |
|---|---|---|
| Database connection & CRUD | All 9 tables created on startup; create / read / update / delete; bad values and unknown ids rejected | ✅ |
| Data storage & retrieval | Text trimmed, length-limited; filters, search, paging (`page` + `limit`), sorting; JSON output; UTC dates | ✅ |
| Relationships | All links correct; orphan rows blocked; customer with leads can't be deleted; deleting a lead removes its children and keeps chats | ✅ |
| Duplicate handling | Email (any case) / phone (any format) matched; matches across two customers; closed or 30+ day-old leads not duplicates; duplicates always point to the original; 10 simultaneous submissions → 1 customer | ✅ |
| Invalid input | Wrong types, blank text, too-long text, bad consent words, bad scores/factors, bad paging, unknown values → clear `ValueError`, nothing saved | ✅ |
| Persistence & restart | Data saved, app restarted, everything read back; duplicates still detected after restart; database folder created if missing | ✅ |
| Concurrency | 16 workers × create + score + chat; 8 simultaneous first messages to one chat; no errors, no hangs | ✅ |

## 4. Bugs found and fixed

### Round 1 (9 Dec): 6 bugs, all fixed

Consent `"false"` saved as true · `missing_fields` split into letters · incomplete score factor crashed ·
empty chat messages saved · `%` in search matched everything · dates missing timezone.

### Round 2 (10 Dec): 16 issues, all fixed

| # | Severity | Problem found | Fix |
|---|---|---|---|
| 1 | 🔴 High | A failed call left half-saved data (e.g. an orphan customer) that the **next** call saved, and a database error made the session unusable for the rest of the request | Every write function now rolls back on failure; `get_db()` also rolls back; all input is checked before writing |
| 2 | 🔴 High | Two submissions of the same email at the same moment created **two customers**, neither flagged as duplicate | Customer matching + creation now run one at a time |
| 3 | 🔴 High | Two first messages to a new chat at the same moment: one failed and **the message was lost** (22 failures in the stress test) | Same protection, plus a safe fallback to the existing chat |
| 4 | 🔴 High | My first race fix could **hang the server**: requests holding the only database connections waited on each other (stress test stuck for 300 s) | SQLite now opens a connection per request instead of a fixed pool of 15: 480 leads in 2.4 s |
| 5 | 🔴 High | Deleting a lead that other leads were duplicates of **failed** (foreign key error) | New `delete_lead()` re-links duplicates and keeps chats |
| 6 | 🟠 Medium | Duplicates formed chains (C pointed to B, B to A) | Duplicates always point to the original lead |
| 7 | 🟠 Medium | An update could give one email/phone to two customers, after which enquiries attached to the wrong person | Rejected with a clear error |
| 8 | 🟠 Medium | A new email given with a known phone was **silently dropped** | Saved in the lead history as an `alternate_contact` |
| 9 | 🟠 Medium | Duplicate missed when the email matched one customer and the phone another | Both matches are checked |
| 10 | 🟠 Medium | `limit=-1` / `limit=0` returned the **whole table** | Invalid limits rejected; page size capped at 500; `page` added as in the API contract |
| 11 | 🟠 Medium | App crashed on startup if the database folder didn't exist (e.g. a fresh Render disk) | Folder created automatically |
| 12 | 🟡 Low | A deleted lead's id could be given to the next new lead | Ids never reused (new databases) |
| 13 | 🟡 Low | Scores accepted `True` (saved as 1) and `99.9` (cut to 99); a huge `max_points` crashed at save | Whole numbers only; factor points limited to 1–100 |
| 14 | 🟡 Low | Blank text saved as-is; a blank update **wiped out** a saved name; no length limits (100,000-character budget accepted) | Text trimmed, blank ignored, length limits per field |
| 15 | 🟡 Low | Consent `"n"`, `"None"`, `"null"` saved as **true** | Only clear yes/no words accepted; others rejected |
| 16 | 🟡 Low | Overriding only the score left e.g. score 5 with category "Hot" | Score overrides must include the category |

Checked and **not** a problem: concurrent writes (300 leads from 12 threads and 480 from 16 threads, no
"database is locked" errors), SQL-injection text (stored as plain text), Hindi and emoji text.

## 5. Evidence

- `docs/testing/database_test_results.txt`: full `pytest -v` output (122 passed) with the coverage table
- `docs/testing/database_live_check.txt`: real backend started into a missing folder. It shows tables created, invalid input rejected, 10 simultaneous submissions giving 1 customer, a delete re-linking duplicates, data read back after the restart, and a foreign key violation blocked.
- Run it yourself: `pytest -v`

## 6. Findings in other modules' open PRs (for the coordinator, not changed by me)

| PR | Finding | Impact | Suggestion |
|---|---|---|---|
| #11 CRM | Changes my `find_duplicate_lead` to require the **exact same requirement text** | Form + chat enquiries from the same person are no longer caught; 2 existing duplicate tests fail with it | Keep the agreed duplicate rule; discuss with me if a change is needed |
| #10 Scoring | Writes scores directly instead of using `save_lead_score`; `PATCH /leads/{id}` sets any field and rescores | An admin's manual override can be silently overwritten; changes skip the lead history and validation | Call `save_lead_score` / `update_lead_details` |
| #10 Scoring | Reformats my `connection.py` and model files | Certain merge conflicts with this PR | Drop the formatting-only changes to database files |
| #8 Extraction | Own duplicate check compares phone text exactly | `+91 98765 43210` and `9876543210` not matched | Call `lm.find_duplicate_lead` |

## 7. Pending / known limitations

| Item | Notes |
|---|---|
| End-to-end testing | Needs the other modules merged |
| Render persistent disk | Required, or data is lost on each deploy (`DATABASE_URL=sqlite:////var/data/sales_ai_agent.db`) |
| One server process | Duplicate protection for simultaneous submissions works within one process (the default). Multiple workers would need a database-level unique rule |
| Schema changes | `init_db()` doesn't alter existing tables; coordinate model changes |
| "New today" uses the UTC day | Off between 00:00 and 05:30 IST; can switch to IST if the team wants |

## 8. Final status

**✅ Completed and hardened.** 122/122 tests pass, 99% coverage. The live and stress checks pass.
All 22 issues found across both rounds are fixed. Remaining items are integration and deployment tasks, not defects in this module.
