# Ordexa --- Testing and Evaluation Report

## 1. Purpose

This document records engineering verification and the official
competition evaluation separately. Passing unit or integration tests
does not imply that the official intent benchmark has passed.

## 2. Pre-evaluation verification

The latest readiness report recorded the following results:

  Check                                                        Result
  ------------------------------------------------------ ------------
  Backend tests                                            166 passed
  Frontend unit tests                                       10 passed
  Browser end-to-end tests                                   1 passed
  Production frontend build                                    Passed
  Evaluation DB integrity check                                Passed
  Evaluation DB initial user/profile/cart/order counts              0

The readiness report also recorded successful Python compilation,
PowerShell cleanup-script parsing, and `git diff --check`.

These are the results of the pre-evaluation verification run. Re-run the
relevant commands against the final commit before submission if any code
changes are made.

## 3. Official 40-intent evaluation

**Status: Not yet run / results pending.**

The official dataset contains 40 intent records. The integration run
exercises the Agent, MCP tools, and Commerce API. It uses the dedicated
evaluation database and checkpoint file.

Fill this section from the completed JSON report. Do not estimate or
manually adjust results.

  Metric                  Result
  ----------------------- ------------------------------------
  Total intents           40
  Passed                  Pending
  Failed                  Pending
  Unverified              Pending
  Success rate            Pending
  Constraint violations   Pending
  Average tool calls      Pending
  Latency                 Pending
  Model/API cost          Not surfaced by the current runner

## 4. Evaluation integrity notes

-   Run all 40 official intents unless the competition instructions
    explicitly permit a subset.
-   Keep the Agent and Commerce services running for the entire
    evaluation.
-   Use only the dedicated evaluation database.
-   Preserve the generated report and evaluation data until results have
    been reviewed.
-   Do not describe an unverified result as a pass.
-   Do not claim a cost figure when provider usage data is unavailable.
-   Do not clean up evaluation data until the completed report has been
    safely reviewed and retained.

## 5. Failure analysis template

For each failed or unverified intent, record:

  ---------------------------------------------------------------------------------
  Intent ID  Expected   Observed   Evidence/tool   Root cause Fix        Retest
             behavior   behavior   trace                                 
  ---------- ---------- ---------- --------------- ---------- ---------- ----------
  Pending    Pending    Pending    Pending         Pending    Pending    Pending

  ---------------------------------------------------------------------------------

Classify issues as one of:

-   **Agent reasoning:** incorrect interpretation, missing
    clarification, or misleading response.
-   **MCP integration:** incorrect tool selection, schema,
    authentication, or tool result handling.
-   **Commerce validation:** incorrect acceptance/rejection of an
    operation.
-   **Data limitation:** required information is absent from the
    supplied catalogue.
-   **Infrastructure:** service, network, database, or provider failure.
-   **Unverified:** available evidence is insufficient to grade the
    expected behavior.

## 6. Final assessment

Complete this assessment only after the official run:

-   Overall result: Pending
-   Most reliable capabilities: Pending
-   Main failure categories: Pending
-   Constraint-safety observations: Pending
-   Recommended final changes: Pending
