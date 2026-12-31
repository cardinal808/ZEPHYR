### The last cost corrections and the cost CSV off the event loop
- Correcting the last 48 hours of the cost log (a gap filled in, a refined quarter, a replaced price) now runs in the executor, like the other re-evaluations; two re-evaluations of the same month never run at the same time.
- The cost log as CSV (*Download cost log*) is made in the executor: a period of months is thousands of rows.
- Tests: the tariff tests no longer depend on the version in the manifest (after a nightly it is a beta, which reads the other channel).
