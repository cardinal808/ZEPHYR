### CI: the Home Assistant tests in three parts side by side

The Home Assistant tests took 12 minutes in one job. They now run in three jobs side by side (`ZEPHYR_SHARD`, each test by a hash of its id), with the pip download cached; mypy runs in the first part only.
