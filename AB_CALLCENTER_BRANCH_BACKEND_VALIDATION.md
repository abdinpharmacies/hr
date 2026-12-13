# Call Center and Branch POS backend validation

**104 cases recorded. 90 passed, 11 failed, and 3 were blocked.** Counts use the latest result for each case. No fixes were applied.

The local source checks used Call Center at `callcenter19` (`da2488c3`) and Branch at `rip_bconnect` (`65130f32`), including the working changes present during the run. Store 187’s live Branch API returned `stock_ready=true`, `native_write_enabled=true`, and `can_post=true`. Call Center’s saved `can_post` was false even though enrollment was ready. The isolated copy of store 187 reported stock unavailable when its saved Central destination differed from the fixture destination.

## Findings to plan

| Cases | Finding | Planning scope |
| --- | --- | --- |
| RE-01, RE-02, RE-03, RE-08 | **Total Return Invoice** set quantities but left physical batches unselected. Posting failed with “Select a verified branch batch for each return line.” Explicit selection let ordinary full returns finish at both stores. A whole return with separate issued and outstanding lines restored only the issued stock. | Call Center Bill Wizard batch selection. |
| RE-14, RE-15 | Branch rejected multiple selections for one original line as “Invalid return draft.” This blocked a full promoted return split across two physical batches and a full return of one line with both issued and outstanding quantities. | Branch native return validation and batch allocation. |
| RE-05 | Submitting one line of a two-line invoice produced a pending return and posted one stock receipt. There was no refund journal entry. | Define and enforce completeness for the whole-return contract. |
| RE-04 | A nonexistent batch ID caused a foreign-key error. The API returned `unknown` with a reconciliation message. The test verified zero return headers, stock changes, and refund entries. An existing batch from another store gave a clear rejection. | Validate the batch before creating return lines. |
| PR-15, PR-19 | The Call Center snapshot lacked `ab_sales_promo`. Its preview showed 50.00 while Branch posted 45.00 after a 5.00 promotion. On a separate Branch posting, stored line nets summed to 27.50 while the posted invoice net was 25.50. | Decide how Call Center gets the same preview as Branch and reconcile Branch line-level discount evidence with the posted total. |
| CE-03 | Simulated Central recovery acknowledged the sale and return documents. The payment and refund journal rows stayed `queued` with unchanged amounts. | Identify and verify the intended journal delivery and acknowledgement path. |

## Verified behavior

- **Bills Search** calls `bill_wizard_search` with `refresh_status=true`. The initial load showed both paid bills as Pending. With one store’s status response malformed, Search showed the healthy store as Saved and kept the other store’s Pending row alongside its availability error. Search showed both as Saved after recovery. Cases AU-09, AU-12, PA-01 and PA-02 passed.
- The two stores completed sale, payment, return and refund with explicit batch selection. Cashier queue entries matched Pending documents. Saved documents had one posted journal entry per payment or refund. Both concurrent settlement tests recorded one successful settlement and a safe retry. The split payment and refund on the five-product invoice both reconciled to 59.50.
- The fixture stores exercised distinct product and unit IDs, repeated products, a half pack, expired stock, shortage handling, two batches on a sale line, four Branch promotion types, and concurrent demand for the last unit. The expected rejections included checks for stock and journal effects.
- Loopback faults covered connection refusal after readiness, timeout while Branch awaited a database lock, lost and malformed responses, and Branch restart. Sale and return retries resolved a single posting. The in-flight timeout tests verified identical retried payloads after status checks. Changing a saved connection blocked retry until the original destination was restored.
- The simulated HTTPS Central receiver returned 503, accepted and dropped a sale acknowledgement, then acknowledged the duplicate and the dependent return. The two documents recovered with unchanged cashier amounts. The receiver did not exercise a real Central instance.

## Coverage blockers

| Case | Blocker |
| --- | --- |
| MP-11 | The Branch sales-line amount calculation produced zero tax. Mixed nonzero and exempt tax handling could not be exercised. |
| ST-10 | A supported later-fulfillment entry point for an already-posted native Call Center invoice with outstanding stock could not be identified. |
| PR-20 | Promotion-specific Call Center previews need the sales-promotion addon in the disposable Call Center database. That installation is a separate schema change. |

The local Odoo registries loaded in the disposable copies, and four existing Arabic catalogs passed `msgfmt --check-format`. Post-fix module upgrades and runtime language checks belong with the planned changes.

The case register, individual attempts, and fixture scripts are in the [validation evidence archive](/tmp/callcenter-pos-validation-evidence.tar.gz). The archive excludes source database contents and credentials.
