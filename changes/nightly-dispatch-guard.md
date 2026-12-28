### Nightly: an outside cron can start the beta

GitHub drops scheduled runs often. The nightly workflow now takes an input `nightly`: a call from an outside cron service with `nightly=true` counts as a scheduled run (nothing once a beta was made that day); GitHub's own schedule stays as a backup, and a run by hand always runs.
