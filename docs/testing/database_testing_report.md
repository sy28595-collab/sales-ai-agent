# Final Testing Report – Database & Lead Management

| | |
|---|---|
| **Member** | Yeshna (Member 6) |
| **Module** | Database & Lead Management |
| **Branch / PR** | Module: `feature/database` (PR #4). Testing and bug fixes: `feature/database-testing` |
| **Test date** | 9 December 2026 |
| **Result** | **38 / 38 automated tests passed, 0 failed** + live check passed |
| **Final status** | ✅ **Completed** (module level). Integration with other modules is pending until their branches are merged. |

## 1. Assigned responsibilities

- SQLite database setup
- Customers, Leads, Conversations, Messages, Lead Score Factors tables
- Assignments and Notes records
- Database relationships
- Lead creation and update functions
- Conversation history storage
- Duplicate lead matching rules
- Database queries for reporting

All of these are implemented and covered by the tests below.

## 2. How it was tested

- **Automated tests (pytest):** 38 tests in `tests/test_database.py` and `tests/test_database_integrity.py`.
  Most run on a fresh in-memory database. Persistence tests use a real SQLite file and separate processes to simulate a restart.
- **Live check:** started the real backend (`uvicorn backend.main:app`), saved synthetic data,
  then read it back from the database file with the `sqlite3` tool.
- **Edge-case testing:** wrong types, empty values, invalid ids and special characters, to look for bugs the normal tests miss.
- Only synthetic test data was used.

Run it yourself:

```bash
pip install -r requirements.txt
pytest -v
```

## 3. Test cases and results

| # | Area | Test case | Result |
|---|---|---|---|
| **Database connection & setup** ||||
| 1 | Connection | All 9 tables are created | ✅ Pass |
| 2 | Connection | App startup creates the database file; restarting is safe | ✅ Pass |
| **CRUD operations** ||||
| 3 | Create | Lead + customer created, history entry written | ✅ Pass |
| 4 | Create | Unknown source rejected | ✅ Pass |
| 5 | CRUD | Create → read → update → delete a lead | ✅ Pass |
| 6 | Update | Lead and customer detail changes saved and logged | ✅ Pass |
| 7 | Update | Status, pipeline stage, assign / reassign, notes | ✅ Pass |
| 8 | Validation | Invalid status / stage / empty note / unknown lead rejected | ✅ Pass |
| 9 | Read | Unknown lead id gives a clear "not found" error | ✅ Pass |
| **Data storage & retrieval** ||||
| 10 | Storage | Email lower-cased, phone stored as digits | ✅ Pass |
| 11 | Retrieval | Lead list: filters, search, pagination, sorting | ✅ Pass |
| 12 | Retrieval | Lead details / lists convert to valid JSON | ✅ Pass |
| 13 | Scoring | Score + factor reasons saved; rescoring replaces factors | ✅ Pass |
| 14 | Scoring | Score outside 0–100 / unknown category rejected | ✅ Pass |
| 15 | Scoring | Manual override needs a reason and stays after rescoring | ✅ Pass |
| 16 | Chat | Conversation history saved and returned in order; linked to lead | ✅ Pass |
| 17 | Chat | 10 messages come back in the exact order sent | ✅ Pass |
| 18 | Notifications | Create, list unread, mark as read | ✅ Pass |
| 19 | Reports | Counts by category / source, dashboard summary, leads per day | ✅ Pass |
| **Relationships** ||||
| 20 | Relationships | Customer ↔ leads ↔ conversations ↔ messages, notes, assignments, score factors, notifications, history all linked | ✅ Pass |
| 21 | Foreign keys | Lead with non-existent customer / message with non-existent chat rejected | ✅ Pass |
| 22 | Foreign keys | Foreign keys enforced by the app's real database engine too | ✅ Pass |
| 23 | Foreign keys | Customer who has leads cannot be deleted | ✅ Pass |
| 24 | Cascade | Deleting a lead removes its notes and score factors | ✅ Pass |
| 25 | Unique | Two chats cannot share a session id | ✅ Pass |
| **Duplicate handling** ||||
| 26 | Duplicates | Same email (different capital letters) → duplicate | ✅ Pass |
| 27 | Duplicates | Same phone in a different format (`+91 98765-43210` vs `9876543210`) → duplicate | ✅ Pass |
| 28 | Duplicates | Existing customer details are not overwritten; only empty fields filled | ✅ Pass |
| 29 | Duplicates | Previous lead closed → new lead is *not* a duplicate | ✅ Pass |
| 30 | Duplicates | Previous lead older than 30 days → *not* a duplicate | ✅ Pass |
| 31 | Duplicates | Different customers → not duplicates | ✅ Pass |
| **Data persistence** ||||
| 32 | Persistence | Lead, chat, score, note saved → process restarted → all data read back correctly | ✅ Pass |
| 33 | Persistence | Duplicate detected against data saved before the restart | ✅ Pass |
| **Regression tests for bugs found (see section 4)** ||||
| 34 | Bug 1 | Consent `"false"` saved as False | ✅ Pass |
| 35 | Bug 2 | `missing_fields: "budget"` saved as `["budget"]` | ✅ Pass |
| 36 | Bug 3 | Incomplete score factor gives a clear error, nothing half-saved | ✅ Pass |
| 37 | Bug 4 | Empty chat message rejected | ✅ Pass |
| 38 | Bug 5 | `%` / `_` in search match literally | ✅ Pass |
| 39 | Bug 6 | Dates returned with UTC timezone | ✅ Pass |
| **Live check** ||||
| L1 | Live | Backend starts, `GET /` OK, 9 tables created in the file | ✅ Pass |
| L2 | Live | Data saved and read back from the file; duplicate flagged; FK violation blocked | ✅ Pass |

> Rows 1–39 are the 38 pytest tests. Rows 32 and 33 are checked in the same test.
> **Totals: 38 automated tests: 38 passed, 0 failed. Live check: passed.**

## 4. Bugs identified

All 6 bugs were found during this testing round, before integration, and are **fixed**. Each has a test that
failed on the old code and passes now, so it can't come back unnoticed.

| # | Bug | Impact | Status |
|---|---|---|---|
| 1 | Consent sent as the text `"false"` was saved as **True** | A customer who did not consent could be stored as consenting | ✅ Fixed |
| 2 | `missing_fields` sent as one string was split into letters (`"budget"` → `b, u, d, g, e, t`) | Wrong "missing information" shown | ✅ Fixed |
| 3 | A score factor with missing fields crashed with a confusing `KeyError` | Hard-to-debug error for the scoring module | ✅ Fixed: clear error, and points are checked against max points |
| 4 | Empty / blank chat messages were saved | Junk messages in chat history sent to the AI | ✅ Fixed |
| 5 | Searching for `%` or `_` matched every lead | Wrong CRM search results | ✅ Fixed |
| 6 | Dates were returned without a timezone | The dashboard would show times 5h30m off (UTC read as IST) | ✅ Fixed: dates now end in `+00:00` |

## 5. Evidence

- `docs/testing/database_test_results.txt`: full `pytest -v` output (38 passed)
- `docs/testing/database_live_check.txt`: live backend start, tables, saved data, restart read-back, foreign key check
- Screenshots: take them of `pytest -v` in the terminal and of the live check file.

## 6. Pending issues / known limitations

| Item | Owner | Notes |
|---|---|---|
| End-to-end testing with the other modules | Everyone | My functions are ready; routes from the other branches are needed first |
| Persistent storage on Render | Deployment | Render's default disk is wiped on each deploy. Attach a persistent disk and set `DATABASE_URL`, or leads are lost |
| "New today" counts use the UTC day | Low priority | Between 00:00 and 05:30 IST, "today" still counts as the previous day. Can change to IST if the team wants |
| `backend/main.py` merge | Coordinator | My startup hook may conflict with other branches adding routes. Keep both changes |

## 7. Final module status

**✅ Completed.** Every assigned responsibility is implemented and tested: 38/38 tests pass, the live check passes, and all 6 bugs found are fixed.
The remaining items are integration and deployment tasks, not open defects in this module.
